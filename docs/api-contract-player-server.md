# Contrato API · Player ↔ Server

Versión 1 del contrato HTTP entre los players (RPi4 en los ascensores) y el server central
(VPS). Diseñado para satisfacer los objetivos de la etapa actual:

- El player arranca solo, se autentica, recibe su playlist del día y los archivos que la
  componen, y empieza a reproducir.
- El player **debe seguir reproduciendo aunque pierda WiFi por horas**: todo lo que
  necesita para operar (playlist + assets + buffer de eventos) se persiste localmente.
- El server tiene visibilidad de qué tiene cargado cada player, qué está reproduciendo y
  cuándo se vio por última vez.
- El equipo de Auramar puede entrar por SSH a cada player desde internet para mantenimiento
  (el túnel SSH es **independiente** de esta API; vive aparte).

Este contrato es referencia para implementar **tanto el firmware del player como el backend
del VPS**. Si algo no está acá, no está en el alcance de la v1.

---

## Arquitectura

```mermaid
sequenceDiagram
    autonumber
    participant P as Player (RPi4)
    participant API as Server VPS
    participant S as Object Storage (S3/R2)

    Note over P,API: Boot
    P->>API: POST /auth/token (provisioning code)
    API-->>P: 201 { api_key, player }

    Note over P,API: Schedule del día
    P->>API: GET /players/{id}/schedule?date=YYYY-MM-DD
    API-->>P: 200 { items: [{ad_order_id, asset_id, weight}] }

    P->>API: GET /players/{id}/asset-distributions
    API-->>P: 200 { items: [{asset_id, file_url, checksum}] }

    Note over P,S: Descarga directa (URL firmada)
    P->>S: GET file_url
    S-->>P: 200 bytes
    P->>API: POST /players/{id}/asset-distributions/{asset_id}/ack
    API-->>P: 204

    Note over P,API: Loop normal
    loop cada 60s
        P->>API: POST /players/{id}/heartbeat
        API-->>P: 200 { commands?: [...] }
    end

    loop cada 30s o por batch
        P->>API: POST /players/{id}/playback-events
        API-->>P: 202 { accepted, duplicates }
    end
```

Tres planos lógicos:

1. **Plano de control (API HTTPS)** — este documento. Catálogos, schedules, eventos.
2. **Plano de archivos (Object Storage)** — el player baja assets vía URLs firmadas. El
   server nunca actúa como proxy del archivo, sólo emite la URL.
3. **Plano de operaciones (Reverse SSH)** — fuera del scope de este doc. El player abre un
   túnel inverso al boot para que el equipo se conecte por SSH.

---

## Convenciones generales

- **Base URL:** `https://api.auramar.cl/v1`
- **Content type:** `application/json; charset=utf-8` en pedidos y respuestas (salvo
  descargas de archivos).
- **Time zone:** todos los timestamps son **ISO 8601 con offset explícito**, p. ej.
  `"2026-05-13T18:42:11-04:00"`. El server normaliza a UTC al persistir.
- **IDs:** UUIDs en su forma canónica con guiones.
- **HTTPS obligatorio**. El player rechaza certs auto-firmados (excepto en `dev`).
- **User-Agent:** el player envía `Auramar-Player/<version> (player=<id>)`.
- **Versionado de la API:** prefijo `/v1`. Cambios incompatibles → `/v2`.
- **Encoding de errores:** ver sección "Modelo de errores".

---

## Autenticación y provisioning

Cada player tiene una identidad única (`player_id` UUID) y una **API key** que se entrega
durante el provisioning físico (al instalar el hardware en el edificio).

**Por qué no OAuth / JWT:** los players son devices físicos a largo plazo, no usuarios.
Un secret estático bien rotable, transportado por TLS y hasheado en reposo en el server,
alcanza para la v1.

### Flujo de provisioning (una sola vez por player)

Antes de instalar físicamente el player, en el panel del VPS se crea el registro del
player y se genera un **provisioning code** de un solo uso (string opaco de ~32 chars).
El técnico graba ese código junto al `player_id` en la SD del Pi.

Al primer boot del player, intercambia el provisioning code por la API key real:

#### `POST /v1/auth/provision`

Sin auth header. Sólo se acepta una vez por player.

**Request:**
```json
{
  "player_id": "11111111-2222-3333-4444-555555555555",
  "provisioning_code": "px_abc123def456...",
  "device_info": {
    "mac_address": "aa:bb:cc:dd:ee:ff",
    "hardware_version": "rpi4-4gb",
    "software_version": "0.1.0"
  }
}
```

**Response 201:**
```json
{
  "api_key": "ak_aBc...XyZ",
  "player": {
    "id": "11111111-2222-3333-4444-555555555555",
    "building_id": "...",
    "elevator_label": "Ascensor A",
    "timezone": "America/Santiago"
  }
}
```

El player guarda `api_key` cifrada en `/etc/auramar/secrets` (sólo lectura por su usuario)
y la usa para todas las requests siguientes.

**Errors:**
- `404` — `player_id` desconocido.
- `409` — provisioning_code ya consumido. El player no debe reintentar; debe alertar.
- `422` — datos inválidos.

### Autorización de las requests siguientes

Cada request lleva:

```
Authorization: Bearer <api_key>
```

El server valida el bearer contra `players.api_key_hash` (argon2id) y verifica que
`{player_id}` en la URL coincida con el dueño del token. Cualquier mismatch → `403`.

### Rotación

Existe un endpoint para rotar la API key sin tocar el provisioning:

#### `POST /v1/players/{player_id}/rotate-key`

**Auth requerida con la key vieja.** Server devuelve una key nueva; la vieja queda
invalidada **en cuanto el player ackea la rotación** (en su próximo heartbeat) para evitar
quedarse sin acceso si el ack falla.

---

## Operación del player y frecuencias

### Loops del player

| Loop | Disparador | Frecuencia | Comportamiento si offline |
|---|---|---|---|
| **Boot** | Power on | 1 vez | N/A — espera red, reintenta exponencial |
| **Heartbeat** | Timer | 60 s | Saltea silencioso, sigue corriendo |
| **Schedule fetch** | Inicio del día local + on-demand (comando) | 1 vez/día + ad-hoc | Sigue usando el cache local |
| **Asset distributions fetch** | Después de cada schedule fetch + on-demand | 1+/día | Sigue usando archivos locales |
| **Descarga de assets** | Distribution dice "pending" | Cuando aparece | Re-intenta con backoff exponencial |
| **Playback events upload** | Cuando el buffer tiene ≥ 20 eventos o pasaron 30 s | Cada 30 s aprox | Encola en disco, sube cuando vuelve la red |

> **Por qué heartbeat cada 60 s y no más seguido:** balance entre costo de tráfico
> (especialmente si el VPS tiene cuota) y latencia de detección de player caído. 60 s
> da una ventana de detección típica de 90 s en el peor caso. Si se necesita más fino,
> bajar a 30 s no rompe nada.

### Boot flow (detallado)

```mermaid
sequenceDiagram
    autonumber
    participant P as Player
    participant API as Server
    participant S as Storage

    P->>P: levantar red, sync NTP
    P->>API: POST /auth/provision (sólo si no hay api_key local)
    API-->>P: 201 api_key
    P->>API: GET /players/{id}/schedule?date=today
    API-->>P: 200 schedule
    P->>API: GET /players/{id}/asset-distributions
    API-->>P: 200 inventory

    par Para cada asset faltante
        P->>S: GET file_url
        S-->>P: bytes
        P->>P: verificar checksum_sha256
        P->>API: POST .../asset-distributions/{asset_id}/ack {state:"downloaded"}
        API-->>P: 204
    end

    P->>P: iniciar rotación con la playlist + assets locales
    P->>API: POST /players/{id}/heartbeat (status=online)
    API-->>P: 200
```

Si cualquier paso falla **antes** de la rotación, el player:
- Si tiene cache válido del día → sigue con el cache.
- Si no tiene cache → muestra un asset de fallback (logo Auramar) y reintenta cada 60 s.

---

## Endpoints

A continuación cada endpoint con request/response.

### 1) `GET /v1/players/{player_id}/schedule`

Devuelve la playlist del día.

**Query params:**
- `date` (date, opcional, default = hoy en TZ del player) — formato `YYYY-MM-DD`.

**Response 200:**
```json
{
  "player_id": "11111111-2222-3333-4444-555555555555",
  "date": "2026-05-15",
  "generated_at": "2026-05-14T03:00:00Z",
  "policy": "round_robin_no_replacement",
  "items": [
    {
      "ad_order_id": "aaaa...-001",
      "asset_id": "bbbb...-001",
      "weight": 1.0
    },
    {
      "ad_order_id": "aaaa...-002",
      "asset_id": "bbbb...-002",
      "weight": 2.0
    }
  ]
}
```

- `policy` documenta la regla de reproducción que el player debe respetar (ver `D-001` en
  `conventions.md`). El player chequea que entiende la policy declarada; si no, fallback.
- `items` puede venir vacío — significa "no hay nada que reproducir hoy". El player muestra
  el asset de fallback.

**Errors:**
- `401` token inválido.
- `403` `{player_id}` no es del bearer.
- `404` player no existe.
- `409` schedule todavía no generado para esa fecha (cron no corrió). El player reintenta.

**Idempotencia:** GET. Cacheable por `date` y `generated_at`.

### 2) `GET /v1/players/{player_id}/asset-distributions`

Devuelve el inventario de archivos que el player **debe tener** localmente. Es la fuente
de verdad para qué descargar y qué borrar.

**Response 200:**
```json
{
  "player_id": "11111111-2222-3333-4444-555555555555",
  "as_of": "2026-05-14T03:01:00Z",
  "items": [
    {
      "asset_id": "bbbb...-001",
      "media_type": "video",
      "mime_type": "video/mp4",
      "file_url": "https://r2.auramar.cl/assets/bbbb-001.mp4?sig=...&exp=1747320000",
      "file_url_expires_at": "2026-05-15T03:00:00Z",
      "file_size_bytes": 12345678,
      "checksum_sha256": "5e884898da28047151d0e56f8dc6292773603d0d6aabbdd62a11ef721d1542d8",
      "duration_seconds": 15.0,
      "width_px": 1080,
      "height_px": 1920,
      "expected_state": "downloaded"
    }
  ],
  "to_remove": [
    "cccc...-old-asset-id"
  ]
}
```

- `file_url` es una **URL firmada** del object storage (R2/S3) con expiración corta (24 h).
  El player descarga directamente de ahí — el server **no proxea** el archivo.
- `to_remove` lista assets que el player tiene cacheados pero que ya no aplican (ej:
  campaña terminó). El player puede borrarlos para liberar espacio.

**Errors:** mismos que schedule.

### 3) `POST /v1/players/{player_id}/asset-distributions/{asset_id}/ack`

El player confirma el estado de un asset después de intentar descargarlo. Sirve para que el
server vea distribución en tiempo real.

**Request:**
```json
{
  "state": "downloaded",
  "bytes_local": 12345678,
  "downloaded_at": "2026-05-14T03:05:22-04:00",
  "checksum_verified": true
}
```

`state` ∈ `downloading | downloaded | failed | removed`. Si `failed`, agregar
`error_message`.

**Response 204** (no content). El server actualiza `asset_distributions(player_id,
asset_id)`.

**Idempotencia:** el server hace UPSERT por `(player_id, asset_id)`. Reintentos seguros.

### 4) `POST /v1/players/{player_id}/heartbeat`

El latido del player. Reporta telemetría y trae comandos pendientes.

**Request:**
```json
{
  "reported_at": "2026-05-14T18:42:11-04:00",
  "software_version": "0.1.0",
  "cpu_pct": 23.5,
  "mem_pct": 41.2,
  "disk_pct": 28.0,
  "temperature_c": 52.3,
  "network_quality": "good",
  "last_played_asset_id": "bbbb...-001",
  "current_schedule_date": "2026-05-14",
  "buffered_events_count": 0,
  "payload": {
    "uptime_seconds": 86400,
    "wifi_rssi_dbm": -60
  }
}
```

Casi todos los campos son opcionales — el server acepta lo que el player pueda enviar.

**Response 200:**
```json
{
  "received_at": "2026-05-14T22:42:12Z",
  "next_heartbeat_in_seconds": 60,
  "commands": [
    {
      "id": "cmd_aaa111",
      "kind": "resync_schedule",
      "issued_at": "2026-05-14T22:30:00Z",
      "payload": {
        "for_date": "2026-05-14"
      }
    }
  ]
}
```

- `next_heartbeat_in_seconds` permite al server pedir más o menos frecuencia (ej:
  `300` para players estables, `15` durante una actualización).
- `commands` es la única vía server → player en este contrato.

**Kinds de comandos soportados v1:**
| `kind` | Efecto en el player | Payload |
|---|---|---|
| `resync_schedule` | Re-fetchear schedule para `for_date` (default hoy) | `{ "for_date": "YYYY-MM-DD" }` |
| `resync_distributions` | Re-fetchear inventory | `{}` |
| `restart_player` | Reiniciar el proceso del player | `{ "reason": "..." }` |
| `wipe_cache` | Borrar todos los assets locales y re-descargar | `{}` |
| `update_software` | Bajar e instalar nueva versión del firmware | `{ "version": "0.2.0", "download_url": "..." }` |

El player **ackea cada comando** (ver siguiente endpoint) para que el server sepa que fue
ejecutado.

### 5) `POST /v1/players/{player_id}/commands/{command_id}/ack`

**Request:**
```json
{
  "executed_at": "2026-05-14T22:42:30-04:00",
  "result": "ok",
  "notes": ""
}
```

`result` ∈ `ok | failed | skipped`. Si `failed`, incluir `error_message`.

**Response 204.**

### 6) `POST /v1/players/{player_id}/playback-events`

El player reporta reproducciones efectivas en **batches**. Es la fuente de verdad para
billing y reporting.

**Request:**
```json
{
  "events": [
    {
      "client_event_id": "0193e7b6-e1bd-7c2a-9b87-7c2e1d0aa001",
      "ad_order_id": "aaaa...-001",
      "asset_id": "bbbb...-001",
      "started_at": "2026-05-14T18:40:00-04:00",
      "ended_at":   "2026-05-14T18:40:15-04:00",
      "duration_played_seconds": 15.0,
      "completed": true,
      "payload": {
        "round_id": "r-2026-05-14-003"
      }
    },
    {
      "client_event_id": "0193e7b6-e1bd-7c2a-9b87-7c2e1d0aa002",
      "ad_order_id": "aaaa...-002",
      "asset_id": "bbbb...-002",
      "started_at": "2026-05-14T18:40:15-04:00",
      "ended_at":   "2026-05-14T18:40:30-04:00",
      "duration_played_seconds": 15.0,
      "completed": true
    }
  ]
}
```

- `client_event_id` es **generado por el player** (UUID v4 o v7). Es la clave de
  idempotencia: el server tiene `UNIQUE(player_id, client_event_id)` y deduplica en silencio.
- `started_at` y `ended_at` vienen del reloj del player en su TZ.
- `payload` es libre; el campo `round_id` ayuda a correlacionar reproducciones de una
  misma "ronda" del algoritmo del player.
- Máximo 500 eventos por request. Si el player tiene más, los manda en múltiples requests.

**Response 202:**
```json
{
  "accepted": 2,
  "duplicates": [],
  "rejected": []
}
```

- `accepted` — cuántos eventos se insertaron.
- `duplicates` — lista de `client_event_id` ya vistos antes (no son errores).
- `rejected` — lista de `{ client_event_id, reason }` con eventos que fallaron validación
  (ej: `asset_id` desconocido, `started_at` en el futuro).

**Errors:**
- `400` request malformado.
- `413` payload demasiado grande (más de 500 eventos o más de 1 MB).

**Idempotencia:** total. El player puede reenviar todo lo que tiene en buffer sin riesgo;
los duplicates se cuentan sin re-insertarse.

### 7) `POST /v1/players/{player_id}/rotate-key`

Ya descrito arriba. Devuelve nueva `api_key`. El player la guarda y en su próximo
heartbeat la marca como activa.

---

## Flujos completos

### A) Día normal sin novedades

```mermaid
sequenceDiagram
    autonumber
    participant P as Player
    participant API as Server
    Note over P: 00:05 hora local (cron interno player)
    P->>API: GET /schedule?date=today
    API-->>P: 200 { items, generated_at }
    P->>API: GET /asset-distributions
    API-->>P: 200 { items: [] sin cambios, to_remove: [] }
    P->>P: arrancar nueva ronda con la playlist
    loop cada 60s
        P->>API: POST /heartbeat
        API-->>P: 200 { commands: [] }
    end
    loop cada 30s (si hay eventos)
        P->>API: POST /playback-events { events }
        API-->>P: 202 { accepted: N }
    end
```

### B) Aparece una campaña nueva mientras el player está corriendo

```mermaid
sequenceDiagram
    autonumber
    participant Admin as Admin (panel)
    participant API as Server
    participant P as Player
    Admin->>API: crea ad_order que cubre el building del player
    API->>API: regenera player_schedules para hoy y mañana
    API->>API: encola comando resync_schedule + resync_distributions
    P->>API: POST /heartbeat
    API-->>P: 200 { commands: [resync_schedule, resync_distributions] }
    P->>API: GET /schedule?date=today
    API-->>P: 200 con la playlist actualizada
    P->>API: GET /asset-distributions
    API-->>P: 200 con el nuevo asset
    P->>S3: descarga nuevo asset
    P->>API: POST /asset-distributions/{new_asset}/ack { state: downloaded }
    P->>API: POST /commands/{id}/ack { result: ok } (x2)
    P->>P: continúa rotación incorporando el nuevo asset en la próxima ronda
```

### C) Player pierde WiFi por 2 horas

1. Loop heartbeat falla → backoff: `60s, 60s, 120s, 240s, 480s` (cap 600).
2. Loop playback-events falla → eventos se encolan en SQLite local.
3. Player **sigue reproduciendo** con la playlist del cache.
4. Cuando vuelve la red:
   - Próximo heartbeat sale con `buffered_events_count: 247`.
   - El upload loop flushea el buffer en batches de 500.
   - Server dedupea por `client_event_id` (no debería haber dupes en este caso pero el
     mecanismo protege ante reintentos parciales).

---

## Modelo de errores

Todas las respuestas de error siguen este formato:

```json
{
  "error": {
    "code": "invalid_provisioning_code",
    "message": "El provisioning_code ya fue consumido por este player_id.",
    "details": {
      "player_id": "11111111-2222-3333-4444-555555555555"
    }
  },
  "request_id": "req_01J..."
}
```

`code` es estable (el player puede ramificar por él); `message` es human-readable y puede
cambiar. `request_id` es para correlacionar contra logs del server.

**Códigos HTTP usados:**
| Código | Significado | Reintentar |
|---|---|---|
| `200 OK` | éxito con cuerpo | — |
| `201 Created` | recurso creado (provision, etc.) | — |
| `202 Accepted` | aceptado pero procesado async (eventos) | — |
| `204 No Content` | éxito sin cuerpo (acks) | — |
| `400 Bad Request` | request malformado | No (es bug del cliente) |
| `401 Unauthorized` | token inválido o expirado | Sí, después de re-auth |
| `403 Forbidden` | token no autorizado para ese recurso | No |
| `404 Not Found` | recurso inexistente | No |
| `409 Conflict` | estado inconsistente (provision ya usado, schedule no listo) | Depende del code |
| `422 Unprocessable Entity` | validación de campos | No |
| `429 Too Many Requests` | rate limit. Header `Retry-After` | Sí, según header |
| `500 Internal Server Error` | bug del server | Sí, backoff exponencial |
| `503 Service Unavailable` | server en mantenimiento | Sí, según `Retry-After` |

**Política de reintento por defecto del player:** backoff exponencial con jitter
(`base 1s, factor 2, max 600s`), con un cap total de 24 h antes de marcarse como
"requiere intervención" en su log local.

---

## Rate limiting

- **Por player:** 120 req/min globalmente. Heartbeat y events cuentan al mismo cupo.
- **Por endpoint sensible (`/auth/provision`, `/rotate-key`):** 5 req/hora por IP.

Header `X-RateLimit-Remaining` y `Retry-After` en respuestas relevantes.

---

## Seguridad

- **HTTPS obligatorio**, TLS 1.2+.
- **API keys** se hashean con argon2id en `players.api_key_hash`. Sólo el hash queda en
  DB; el valor en plaintext sólo se devuelve una vez en `/auth/provision` y `/rotate-key`.
- **URLs firmadas** del object storage expiran en 24 h. El player las refresca pidiendo
  asset-distributions de nuevo.
- **Audit trail mínimo:** todos los endpoints autenticados generan un log con
  `request_id`, `player_id`, `endpoint`, `status_code`, `latency_ms`. Retención: 30 días.
- **PII en payloads:** ninguna. No se envían datos de residentes ni de comercios sensibles
  por esta API.

---

## Versionado y deprecación

- Cambios **aditivos** (campos nuevos opcionales en responses, endpoints nuevos) no
  rompen v1.
- Cambios **destructivos** (campos removidos, semántica distinta) → `/v2` y se mantienen
  ambos por al menos 90 días.
- El player envía `User-Agent: Auramar-Player/<version>`; el server puede responder
  `Warning: 299 - "deprecated, upgrade to v2 by 2026-12-01"` para alertar.

---

## Lo que NO está en v1

| Feature | Por qué |
|---|---|
| **WebSockets / SSE** | El polling de 60 s alcanza para el piloto. Si querés comandos urgentes, los heartbeats son baratos. |
| **OTA streaming** de assets | Los assets se descargan completos antes de reproducirse. Streaming agrega complejidad sin ganar nada para imágenes/videos cortos. |
| **Métricas detalladas de audiencia** (ej: cámaras) | Ningún sensor además del Pi en el MVP. |
| **Player ↔ Player** | Toda comunicación pasa por el server. |
| **Bulk operations admin** | Endpoints de admin viven en otra API (`/admin/v1`), no documentada acá. |
| **GraphQL** | REST es suficiente y más fácil de cachear con los volúmenes esperados. |

---

## Open questions (a confirmar antes de codear)

1. **Object storage provider.** ¿R2 (Cloudflare), Spaces (DigitalOcean), Backblaze B2,
   S3? Cualquiera con URLs firmadas sirve. Recomendación: **R2** por costos de egress = 0
   (los players bajan los archivos miles de veces).
2. **Reverse SSH tunneling.** ¿Vamos con un FRP server propio, Cloudflare Tunnel, Tailscale
   o `autossh + un puerto por player`? Decisión de infra, no de este contrato.
3. **NTP.** ¿El player puede usar `pool.ntp.org` directamente o hace falta un NTP propio?
   Para el piloto, `pool.ntp.org` alcanza.
4. **Política de fallback visual.** Cuando no hay schedule o no hay assets reproducibles,
   ¿qué se muestra? Recomendación: logo Auramar estático o un "horario" del edificio que
   sirva al residente y haga branding pasivo.

---

## Próximos pasos

1. Crear el repo del player (Python) y del server (Node/TS o Python). Registrarlos con
   `/custom-project add-repo`.
2. Stub del API en el server con esta especificación → primera ronda de tests de contrato.
3. Stub del player que mockea el server localmente → test del loop completo en seco.
4. Cuando el VPS tenga Postgres → `/custom-project add-db` para tener el schema vivo
   referenciado en el proyecto.
