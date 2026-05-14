# auramar-player

Firmware del **player** de Auramar: el software que corre en cada Raspberry Pi 4
instalado en un ascensor, descarga las creativas publicitarias del día, las reproduce en
la pantalla y reporta cada reproducción al servidor central.

Este repo contiene el código que vive **adentro del ascensor**. Todo lo que vive del lado
servidor (API, paneles, landing, gestión comercial) está en el repo hermano:
[`auramar-server`](https://github.com/auramar/auramar-server) *(pendiente de crear)*.

---

## ¿Qué es Auramar?

Auramar vende publicidad en pantallas instaladas en ascensores residenciales. Cada
ascensor lleva un Raspberry Pi 4 conectado por WiFi al servidor central. Los comercios
(restaurantes, gimnasios, retail) contratan campañas puntuales o suscripciones a través
de un sitio web. El piloto inicial corre en la región de Coquimbo, Chile.

Contexto completo del proyecto en [`docs/PROJECT.md`](docs/PROJECT.md).

---

## ¿Qué hace específicamente este firmware?

Una sola cosa, robusta: **mostrar el contenido publicitario correcto en la pantalla del
ascensor, todo el tiempo, incluso si pierde internet por horas**.

Concretamente, el player:

1. **Bootea solo** cuando se enchufa el Pi (auto-arranque vía `systemd`, sin teclado /
   mouse, kiosk mode).
2. **Se autentica** contra el servidor con un `provisioning_code` (primera vez) o con
   su `api_key` ya guardada.
3. **Sincroniza NTP** para que sus timestamps sean correctos.
4. **Baja la playlist del día** desde el server (`GET /v1/players/{id}/schedule`).
5. **Baja los assets faltantes** directamente desde el object storage vía URLs firmadas.
   Verifica el `checksum_sha256` antes de marcarlos como `downloaded`.
6. **Reproduce en loop**, eligiendo aleatoriamente con peso pero garantizando presencia
   mínima de cada asset por ronda (ver decisión **D-001**).
7. **Reporta cada reproducción** efectiva al server con idempotencia (UUID por evento).
   Encola en SQLite si está offline, flushea cuando vuelve la red.
8. **Hace heartbeat cada 60 s** con telemetría (CPU, memoria, disco, temperatura, señal
   WiFi) y recibe comandos del staff (`resync_schedule`, `restart_player`, `wipe_cache`,
   `update_software`, etc.).
9. **Acepta conexiones SSH** vía un túnel inverso al VPS para mantenimiento remoto.

**Lo que NO hace este firmware:**

- Mostrar UI interactiva — el residente del edificio no interactúa con el Pi.
- Decidir el pricing, los contratos, la moderación, ni nada de lógica comercial — eso
  vive 100% en `auramar-server`.
- Procesar pagos.
- Servir contenido a otros players.
- Streaming "en vivo" — los assets se descargan completos antes de reproducirse.

---

## Hardware objetivo

| Componente | Especificación | Notas |
|---|---|---|
| **SBC** | Raspberry Pi 4 Model B (4 GB o 8 GB) | El 8 GB sirve a futuro para assets más pesados o múltiples streams. Para MVP, 4 GB alcanza. |
| **Almacenamiento** | microSD UHS-I 32 GB clase A2 (mínimo) | El A1/A2 importa: lectura aleatoria robusta es lo que más sufre con uso continuo. |
| **OS** | Raspberry Pi OS Lite (Bookworm, 64-bit) | Sin desktop. Más liviano y predecible. |
| **Display** | Monitor o LCD 1080×1920 (portrait) | Vertical preferido; horizontal aceptado. HDMI directo al Pi. |
| **Conectividad** | WiFi 2.4/5 GHz interno | Ethernet opcional si el edificio lo permite. |
| **Alimentación** | Fuente USB-C oficial 5V/3A | Sin baterías — depende del corte de luz del edificio. |
| **Carcasa** | Imprenta 3D o industrial con disipación pasiva | Importante: temperaturas estables. |

**Diseño defensivo del software:** asumimos cortes de WiFi frecuentes, microSD con vida
limitada (escrituras en cache mínimas y batched), temperatura ambiente alta en verano (el
player monitorea `temperature_c` y lo reporta).

---

## Documentación del proyecto

La spec de **qué construir y por qué** vive en `docs/`. Antes de implementar nada:

- [`docs/PROJECT.md`](docs/PROJECT.md) — qué es Auramar y los objetivos de esta etapa.
- [`docs/conventions.md`](docs/conventions.md) — decisiones de producto y scheduler.
  **Especialmente D-001** (rotación del player) que define el algoritmo de reproducción.
- [`docs/api-contract-player-server.md`](docs/api-contract-player-server.md) — **spec
  primaria del player**. Endpoints, payloads, frecuencias, idempotencia, comportamiento
  offline. Toda la lógica de comunicación con el server está definida acá.
- [`docs/data-model-v1.md`](docs/data-model-v1.md) — útil para entender qué pasa con los
  datos del lado server, especialmente los dominios 4 (assets), 5 (ad_orders) y 6
  (asset_distributions, player_schedules, playback_events, player_heartbeats,
  player_commands).

Si la spec y el código discrepan, la **spec gana**. Si la spec parece equivocada, abrir
PR sobre el doc primero.

---

## Stack propuesto

> **Nota:** propuesta inicial. La elección final es del equipo. Si divergen, actualizar
> este README.

| Capa | Tecnología | Por qué |
|---|---|---|
| **Lenguaje** | Python 3.11+ | Stack preferido del equipo + ecosistema fuerte para hardware/Pi. |
| **Cliente HTTP** | [httpx](https://www.python-httpx.org/) (async) | Soporta HTTP/2, timeouts finos, retry plumbing simple. |
| **Reproductor de medios** | [mpv](https://mpv.io/) vía [`python-mpv`](https://github.com/jaseg/python-mpv) | Aceleración hardware del Pi (V4L2), latencia baja, control fino vía IPC. Más robusto que VLC para uso 24/7. |
| **Cache local** | SQLite con WAL | Buffer de eventos + cache de schedule + estado de assets. Escrituras batched para no quemar la microSD. |
| **Storage de assets** | Filesystem (`/var/lib/auramar/assets/`) | Verificado por checksum. Limpieza vía `to_remove` del server. |
| **Scheduling de tareas** | [`apscheduler`](https://github.com/agronholm/apscheduler) o asyncio puro | Cron del cambio de día + reintentos exponenciales. |
| **Logs** | `structlog` + journald | JSON estructurado a journald. Rotación nativa de systemd. |
| **Process supervisor** | `systemd` | Auto-restart, dependencias de servicios (network-online.target), límites de recursos. |
| **Display / kiosk** | [`cage`](https://www.hjdskes.nl/projects/cage/) (Wayland) o `wlr-randr` + mpv fullscreen | Cage es un compositor de una sola app — perfecto para kiosk. |
| **SSH reverso** | `autossh` o **Cloudflare Tunnel** | Cloudflare Tunnel evita abrir puertos en el edificio. Recomendación: empezar con Cloudflare. |
| **OTA / updates** | Sistema propio: descarga + verificación + reinicio de unit | `update_software` command del contrato API lo dispara. |
| **Testing** | [pytest](https://docs.pytest.org/) + [respx](https://lundberg.github.io/respx/) | pytest para todo; respx para mockear el server. |
| **Lint / format** | [ruff](https://docs.astral.sh/ruff/) + ruff-format | Reemplaza black + flake8 + isort. |
| **Type checking** | [mypy](https://mypy-lang.org/) en modo estricto | `pyproject.toml` con `strict = true`. |
| **Empaquetado** | wheel + venv en el Pi | `pip install` desde un release de GitHub. Sin Docker en el Pi (overhead). |

---

## Arquitectura del runtime

El proceso del player corre como una sola unit de `systemd` con varios loops asíncronos
concurrentes:

```mermaid
flowchart TB
    subgraph Boot
        B1[Levantar network]
        B2[Sync NTP]
        B3[Cargar config / api_key]
        B4{¿Hay api_key?}
        B5[Provisioning]
        B6[Arrancar loops]
    end

    subgraph "Loops concurrentes"
        L1[Heartbeat loop<br/>cada 60s]
        L2[Daily schedule fetcher<br/>al cambio de día]
        L3[Asset downloader<br/>cuando hay pending]
        L4[Event uploader<br/>cada 30s]
        L5[Command executor<br/>al recibir]
        L6[Player de medios<br/>continuo]
    end

    B1 --> B2 --> B3 --> B4
    B4 -- "no" --> B5 --> B6
    B4 -- "sí" --> B6
    B6 --> L1
    B6 --> L2
    B6 --> L3
    B6 --> L4
    B6 --> L5
    B6 --> L6
```

**Loops detallados** (ver también `docs/api-contract-player-server.md`):

| Loop | Disparo | Frecuencia | Si falla |
|---|---|---|---|
| Heartbeat | timer | 60 s | retry exponencial, sigue corriendo |
| Daily schedule fetcher | 00:05 hora local + comando `resync_schedule` | 1×/día + ad-hoc | usa cache local |
| Asset downloader | aparición de `pending` en `asset_distributions` | reactivo | backoff exponencial |
| Event uploader | timer o buffer ≥ 20 eventos | cada 30 s aprox | encola, retry |
| Command executor | comando llega en respuesta de heartbeat | reactivo | reporta `failed` con motivo |
| Player de medios | continuo | — | reinicia mpv, sigue rotando |

### El algoritmo de rotación (D-001)

El player **no hace un sorteo independiente cada vez** que toca elegir un asset. La
regla de negocio acordada (ver `docs/conventions.md`) es **rotación aleatoria sin
reemplazo dentro de una ronda**:

1. Al iniciar una ronda, tomar todos los items de la playlist y ordenarlos aleatoriamente
   con probabilidad proporcional al `weight`, **pero garantizando que cada item aparece
   exactamente una vez**.
2. Reproducir esa ronda hasta agotarla.
3. Generar nueva ronda y volver al paso 1.

Esto garantiza presencia mínima de cada asset y facilita la rendición de cuentas al
comercio ("tu anuncio salió N veces hoy = N rondas completas"). La implementación
recomendada usa **weighted shuffle** (Efraimidis–Spirakis o equivalente). Una
implementación de referencia vive en `src/auramar_player/rotator.py`.

---

## Estructura del repo

```
auramar-player/
├── README.md                          # este archivo
├── docs/                              # documentación del proyecto (espejada)
│   ├── PROJECT.md
│   ├── conventions.md
│   ├── data-model-v1.md
│   ├── api-contract-player-server.md
│   └── user-stories-v1.md             # útil para entender qué hace el server
├── pyproject.toml
├── ruff.toml
├── mypy.ini
├── .env.example
├── src/
│   └── auramar_player/
│       ├── __init__.py
│       ├── __main__.py                # entry point: `python -m auramar_player`
│       ├── config.py                  # carga de config + env
│       ├── api_client.py              # cliente HTTP del contrato API
│       ├── provisioning.py            # primer boot: intercambia provisioning_code → api_key
│       ├── storage.py                 # SQLite: buffer de eventos + cache de schedule
│       ├── distributor.py             # descarga y verifica assets desde object storage
│       ├── scheduler.py               # fetcher del schedule diario + cache local
│       ├── rotator.py                 # implementación de D-001
│       ├── player_media.py            # interfaz con mpv (IPC) para reproducir
│       ├── heartbeat.py               # loop de heartbeat + recepción de comandos
│       ├── events.py                  # buffer + uploader de playback_events
│       ├── commands.py                # ejecutor de comandos remotos (kinds del contrato)
│       ├── system_info.py             # CPU, mem, disk, temperature, wifi RSSI
│       ├── update_manager.py          # OTA: descarga + verificación + restart
│       └── utils/
│           ├── clock.py
│           ├── logging.py
│           └── retry.py
├── tests/
│   ├── unit/
│   └── integration/
├── deploy/
│   ├── systemd/
│   │   └── auramar-player.service     # unit file
│   ├── kiosk/
│   │   ├── cage.conf                  # configuración del compositor wayland
│   │   └── 99-auramar-display.rules   # udev rules si hace falta
│   ├── setup-pi.sh                    # script para preparar un Pi nuevo desde Pi OS Lite
│   └── ssh-tunnel/                    # config del túnel reverso (autossh o cloudflared)
├── scripts/
│   ├── flash-sd.sh                    # graba imagen pre-armada en una microSD
│   └── dev-mock-server.py             # servidor mock para desarrollo local sin VPS
└── .github/
    └── workflows/
        ├── ci.yml                     # lint + typecheck + tests en cada PR
        └── release.yml                # build de wheel + GitHub release
```

---

## Setup local (desarrollo en Mac / Linux)

El player se puede desarrollar sin un Pi físico. mpv funciona en macOS y Linux con
ventana flotante en vez de fullscreen.

### Prerequisitos

- Python 3.11+ (recomendado: instalar con [`uv`](https://github.com/astral-sh/uv) o pyenv).
- `mpv` instalado (`brew install mpv` o `apt install mpv`).
- Acceso a una instancia del server (local con `auramar-server`, o un mock con
  `scripts/dev-mock-server.py`).

### Pasos

```bash
# 1) Clonar
git clone git@github.com:<org>/auramar-player.git
cd auramar-player

# 2) Crear venv y dependencias
uv venv
source .venv/bin/activate
uv pip install -e ".[dev]"

# 3) Copiar variables de entorno
cp .env.example .env
# Editar: AURAMAR_API_BASE_URL, AURAMAR_PLAYER_ID, AURAMAR_API_KEY (o provisioning_code)

# 4) Levantar mock server (opcional, si no tenés auramar-server corriendo)
python scripts/dev-mock-server.py

# 5) Correr el player
python -m auramar_player
```

mpv abre una ventana flotante (en dev) o fullscreen (en producción con kiosk). El log va
a stdout en formato JSON; podés filtrar con `jq`:

```bash
python -m auramar_player 2>&1 | jq 'select(.level == "WARNING" or .level == "ERROR")'
```

### Tests

```bash
pytest                       # unit + integration
pytest tests/unit            # sólo unit
pytest -k rotator            # tests del algoritmo D-001
pytest --cov=auramar_player  # coverage
```

---

## Setup en un Pi físico

### Una vez por player nuevo

#### 1. Preparar la imagen

Desde una computadora con `rpi-imager`:

1. Bajar **Raspberry Pi OS Lite (64-bit, Bookworm)**.
2. Configurar:
   - Hostname: `auramar-<elevator_label>-<short_id>` (ej: `auramar-ascensor-a-7a3c`).
   - Usuario: `auramar` con SSH habilitado y password fuerte.
   - WiFi: SSID y password del edificio.
   - Locale + timezone (`America/Santiago`).
3. Grabar la microSD.

> Alternativa: usar `scripts/flash-sd.sh` que parte de una imagen pre-armada del repo con
> el player y `setup-pi.sh` ya incluidos. Reduce tiempo de provisioning de ~30 min a
> ~5 min.

#### 2. Provisionar el player en el server

En el panel staff (`SCR-STAFF-003` de los mockups) crear el player en el edificio
destino. El sistema devuelve:

- Un `player_id` (UUID).
- Un `provisioning_code` (visible **una sola vez**).

Imprimir o anotar ambos.

#### 3. Primer boot del Pi

Booteamos el Pi con la microSD recién grabada. SSH al Pi:

```bash
ssh auramar@auramar-ascensor-a-7a3c.local
```

Correr el script de setup:

```bash
curl -sSL https://github.com/<org>/auramar-player/raw/main/deploy/setup-pi.sh | sudo bash
```

El script:

1. Actualiza paquetes (`apt update && apt upgrade`).
2. Instala mpv, cage, sqlite3, autossh / cloudflared, python3.11.
3. Crea el usuario `auramar-player`, los directorios (`/var/lib/auramar`,
   `/etc/auramar`, `/var/log/auramar`).
4. Pide el `player_id` y `provisioning_code` interactivamente y los escribe en
   `/etc/auramar/config.toml` con permisos `600`.
5. Descarga el wheel del último release y lo instala en un venv aislado en
   `/opt/auramar/`.
6. Habilita y arranca la unit `auramar-player.service`.
7. Configura el túnel SSH inverso (Cloudflare Tunnel o autossh — según `.env.example`).

Tras eso, el player arranca, hace el intercambio de `provisioning_code` → `api_key`, baja
el schedule del día, descarga assets y empieza a reproducir.

### Verificación

```bash
# Estado del servicio
systemctl status auramar-player

# Logs en vivo (journald estructurados)
journalctl -u auramar-player -f -o json | jq .

# Espacio en disco / temperatura
vcgencmd measure_temp
df -h /var/lib/auramar
```

Y del lado server, en el panel staff, el player debería pasar de "Esperando primer boot"
a "Online" en cuestión de segundos.

---

## Configuración

Los valores vienen de dos fuentes en este orden:

1. **`/etc/auramar/config.toml`** — config persistente del Pi (provisioning_code o
   api_key, player_id, base URLs).
2. **Variables de entorno** — override puntual, útil para dev.

Ejemplo de `config.toml`:

```toml
[player]
id = "7a3c9d2e-b1f4-4e8c-9d12-a3b4c5d6e7f8"
# Uno de los siguientes está set (el código de provisioning se borra tras canjearlo)
provisioning_code = ""
api_key = "ak_aBc...XyZ"

[server]
base_url = "https://api.auramar.cl/v1"
heartbeat_interval_seconds = 60
event_upload_interval_seconds = 30

[storage]
assets_dir = "/var/lib/auramar/assets"
sqlite_path = "/var/lib/auramar/state.db"
max_disk_usage_pct = 80

[display]
mode = "fullscreen"          # fullscreen | windowed (dev)
orientation = "portrait"
fallback_asset = "/etc/auramar/fallback.png"

[ssh_tunnel]
enabled = true
provider = "cloudflare"      # cloudflare | autossh
# ... config del provider

[logging]
level = "INFO"
journald = true
```

Variables de entorno equivalentes con prefijo `AURAMAR_` (ej:
`AURAMAR_SERVER_BASE_URL`). La precedencia es: env > config.toml > defaults.

---

## Resiliencia y modos degradados

El player tiene que seguir mostrando publicidad incluso si:

| Falla | Comportamiento esperado |
|---|---|
| **WiFi se cae** | El player sigue rotando la playlist cacheada. Heartbeats fallan (backoff); eventos se encolan en SQLite; cuando vuelve la red flushea todo. |
| **No hay schedule para hoy** (server vacío o no respondió) | Usar el último schedule cacheado. Si no hay ninguno, mostrar `fallback_asset` y reintentar fetch cada 60 s. |
| **Asset corrupto** (checksum no matchea tras descarga) | Borrar archivo, reportar `state=failed`, reintentar 3 veces con backoff. Si sigue fallando, marcar el asset como inválido localmente y no incluirlo en rondas. |
| **mpv crashea** | Supervisor reinicia mpv y resume la rotación. Si crashea > 3 veces en 5 min, reinicia el proceso completo. |
| **Disco lleno** | Borrar agresivamente del cache (LRU sobre assets en `to_remove`). Si sigue lleno, alertar via heartbeat y dejar de descargar nuevos. |
| **Reloj del Pi desincronizado** | NTP sync al boot; si falla, reintentar. Eventos llevan timestamps del cliente — si el reloj está mal, server corrige por `received_at`. |
| **api_key inválida** (rotada en el server sin que el player se entere) | El player ve 401 → entra en modo "auth lost", muestra fallback, alertea via journald. Requiere intervención manual (re-provisioning). |

Todo esto cubierto con tests de integración en `tests/integration/test_offline_modes.py`.

---

## Updates OTA

El staff dispara `update_software` desde el panel (ver `SCR-STAFF-005`). El comando llega
al player en el siguiente heartbeat con un payload `{ version, download_url }`.

Flujo del update:

1. Player verifica que `version > version_actual`.
2. Descarga el wheel desde `download_url`, verifica firma + checksum.
3. Lo instala en un venv nuevo en `/opt/auramar/versions/<version>/`.
4. Smoke test: invoca `python -m auramar_player --selfcheck`.
5. Si pasa, actualiza el symlink `/opt/auramar/current` y `systemctl restart`.
6. Si falla, descarta el venv nuevo y reporta `failed` con detalles.

**Rollback automático** si tras el restart el nuevo player no logra heartbeats por 5 min:
volver al symlink anterior.

---

## Decisiones técnicas a confirmar antes de codear

Las propusimos en la documentación pero conviene cerrarlas con el equipo:

1. **Cloudflare Tunnel vs autossh** para el SSH reverso. Cloudflare es más prolijo (no
   hace falta abrir puertos en el VPS ni en el edificio) pero introduce dependencia de
   Cloudflare en operaciones. Autossh es self-hosted pero requiere mantener un bastión.
2. **mpv (libmpv) vs subprocess de VLC**. Recomendación inicial: mpv vía python-mpv con
   IPC socket. Probar con video real en un Pi físico antes de comprometerse.
3. **Kiosk con Cage (Wayland) vs X11 + Openbox**. Cage es más moderno y menos superficie
   de ataque, pero Wayland en Pi OS Lite no siempre tiene la mejor compatibilidad con
   aceleración de video. Validar empíricamente.
4. **microSD vs SSD USB**. Las microSD se queman con escritura intensiva. SSD USB es más
   robusto pero encarece el BOM. Para el piloto, microSD A2 + minimizar escrituras (WAL
   de SQLite, batched writes); revisar después de 3 meses de uso real.

---

## Testing

| Tipo | Herramienta | Cobertura objetivo |
|---|---|---|
| Unit | pytest | algoritmo de rotación (D-001), parsing de config, retry logic, checksum |
| Integración | pytest + respx | flujos completos contra un mock del server (provisioning, boot, schedule fetch, asset download con failure modes, command execution) |
| Hardware-in-the-loop | pytest + script manual en Pi | smoke tests sobre Pi real con monitor real, una vez por release |

**Política mínima:** cada loop tiene tests que cubren happy path + un caso de error
representativo + comportamiento offline.

---

## Logs y debugging

Logs estructurados via `structlog`, dirigidos a journald en producción:

```bash
# Tail
journalctl -u auramar-player -f -o json | jq .

# Filtrar por nivel
journalctl -u auramar-player -p warning -o json | jq .

# Filtrar por loop específico
journalctl -u auramar-player -o json | jq 'select(.logger == "auramar.scheduler")'
```

Cada log incluye al menos: `timestamp`, `logger`, `level`, `event`, `player_id`,
`request_id` (cuando hay HTTP), y campos contextuales del loop.

**Debug remoto:** vía el SSH túnel reverso, el staff entra al Pi y puede:

```bash
# Tail en vivo
journalctl -u auramar-player -f

# Estado de cache
sqlite3 /var/lib/auramar/state.db "SELECT count(*) FROM playback_events_buffer WHERE uploaded_at IS NULL;"

# Forzar resync (sin pasar por el server)
systemctl restart auramar-player
```

---

## Repos relacionados

- **[`auramar-server`](https://github.com/auramar/auramar-server)** — backend, paneles,
  landing. Lado servidor del contrato API.
- **`auramar-infra`** *(eventual)* — IaC del VPS + R2 + DNS + bastion del túnel SSH.

---

## Roadmap inicial

Bajo la primera milestone del proyecto ("Comercio mock puede crear cuenta, subir asset,
comprar campaña de 1 día en 1 edificio mock, y verla rotando en un player real"), el
player necesita:

1. **Esqueleto del proyecto**: pyproject, ruff, mypy, pytest, CI.
2. **API client** (`api_client.py`) cubriendo los endpoints del contrato.
3. **Provisioning** (`provisioning.py`): primer boot, intercambio `provisioning_code` →
   `api_key`.
4. **Schedule fetcher + asset downloader**: descarga, verifica checksum, gestiona cache
   local.
5. **Rotador** (`rotator.py`): implementación de D-001 con tests de propiedad (cada
   asset aparece exactamente una vez por ronda).
6. **Player de medios** (`player_media.py`): integración con mpv vía IPC, transiciones
   limpias entre assets.
7. **Buffer + uploader de eventos** (`events.py`): SQLite con idempotencia por
   `client_event_id`.
8. **Heartbeat + executor de comandos**: ciclo completo.
9. **Systemd unit + script de setup-pi**: deployable.
10. **Smoke test en Pi físico**: 1 ascensor del piloto, 24 h continuas reproduciendo.

Pasos 1-8 son desarrollables sin Pi (con mpv en ventana flotante y mock server). Pasos
9-10 requieren Pi físico.

---

## Cómo pedir ayuda

- **Issues en GitHub** para bugs y features.
- **Decisiones de arquitectura del player**: PR sobre `docs/conventions.md` antes de
  implementar.
- **Decisiones del contrato API**: PR sobre `docs/api-contract-player-server.md`
  coordinado con `auramar-server`.

---

## Licencia

*(A definir.)* Código privado de Auramar SpA durante el MVP. Eventualmente se evaluará
liberar el cliente bajo licencia open source — puede ser útil para otros operadores de
DOOH local.
