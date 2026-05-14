# Modelo de datos v1 — Auramar

Versión inicial del modelo de datos para soportar la operación del prototipo (objetivos
1 y 2 del proyecto) y dejar la base para escalar al modelo de negocio del objetivo 3.

> **Changelog**
> - **v1.0** — primera redacción: 7 dominios, `ad_orders` unificado, `playback_events`
>   particionado.
> - **v1.1** — granularidad diaria (`start_date`/`end_date`), patrón semanal
>   (`runs_on_days_of_week`), `player_schedules` simplificado a "playlist del día".
> - **v1.2** — gaps identificados en `user-stories-v1.md`: pricing por edificio
>   (`buildings.daily_rate_clp`, `capex_clp`, tabla `building_costs`), notificaciones
>   (`users.notification_preferences`), versionado de creativos
>   (`assets.replaces_asset_id`), nuevas tablas `invitations`, `player_commands`,
>   `support_tickets`, `audit_log`. Nuevo dominio 8 "Soporte y auditoría".

Este documento tiene tres lectores en mente:

1. **Vos / el equipo de implementación**, para que sirva de spec para las primeras
   migrations.
2. **Claude en futuras sesiones**, para que cuando le pidas "armame el endpoint que asigna
   una campaña a 3 edificios" sepa qué entidades tocar.
3. **El equipo comercial / financiero**, para que vea de dónde van a salir los reportes
   (OPEX por edificio, facturación por comercio, impresiones por suscripción).

---

## Filosofía del diseño

**Empezar normalizado, denormalizar cuando duela.** Para el prototipo se prioriza claridad
y consistencia (3NF en el grueso del modelo, una sola DB Postgres). Reportes pesados de
analytics arrancan corriendo sobre la misma DB; cuando los `playback_events` superen el
orden de las decenas de millones de filas, se mueve a una réplica o a una DB analítica
separada (TimescaleDB / DuckDB / ClickHouse). El modelo está pensado para que ese corte
sea barato cuando llegue.

**Un solo concepto para "contrato publicitario".** Las campañas on-demand, las
suscripciones recurrentes y los anuncios gratuitos del administrador del edificio comparten
99% de su estructura (set de assets + set de edificios + ventana temporal). Se modelan como
una única tabla `ad_orders` discriminada por `kind`. El motor de scheduling tiene una única
lógica que procesar.

**Building y Player son entidades distintas.** Un edificio puede tener N ascensores y cada
ascensor lleva un player propio. Las ventas y la audiencia se modelan a nivel **edificio**
(es lo que entiende el comercio); el hardware se rastrea a nivel **player**. Si más
adelante querés vender "sólo ascensor del lobby norte", sólo agregás target a nivel player.

**Distribución ≠ reproducción.** El asset llega al player (`asset_distributions`) y el
asset se reproduce efectivamente (`playback_events`). Ambos importan, pero el billing y
el reporting se hacen contra reproducciones, no contra distribuciones.

**IDs por defecto en UUID**, salvo donde el volumen lo justifica (eventos de reproducción,
heartbeats → `bigint identity`). Los UUIDs permiten que el player genere IDs offline al
reportar eventos y no haya colisiones.

**Granularidad de tiempo = día.** La unidad mínima de venta es un día calendario. Las
campañas se compran para uno o varios días específicos; las suscripciones se expresan como
un patrón semanal (todos los días, sólo fines de semana, "lunes / miércoles / viernes",
etc.). Si en el futuro se necesita pautar "sólo de 12 a 14 hs" se agrega una tabla
`ad_order_time_windows` sin tocar lo demás. **Targeting por edificio, no por superficie**:
hoy el edificio tiene pantallas en los ascensores; mañana puede tener pantallas en hall,
sala de máquinas o recepción, y el mismo contrato las cubre.

---

## Diagrama Entidad-Relación

```mermaid
erDiagram
    users ||--o{ commerce_memberships : "miembro de"
    users ||--o{ building_admin_memberships : "miembro de"
    users ||--o{ invitations : "invita"
    users ||--o{ support_tickets : "abre"
    users ||--o{ audit_log : "acciona"
    users ||--o{ player_commands : "emite"

    commerces ||--o{ commerce_memberships : "tiene"
    commerces ||--o{ assets : "es dueño de"
    commerces ||--o{ ad_orders : "contrata"
    commerces ||--o{ subscriptions : "suscribe"
    commerces ||--o{ payments : "paga"
    commerces ||--o{ invitations : "se invita a"

    building_administrations ||--o{ building_admin_memberships : "tiene"
    building_administrations ||--o{ buildings : "administra"
    building_administrations ||--o{ assets : "puede subir"
    building_administrations ||--o{ ad_orders : "publica gratis"
    building_administrations ||--o{ invitations : "se invita a"

    buildings ||--o{ players : "instala"
    buildings ||--o{ ad_order_buildings : "es target de"
    buildings ||--o{ building_costs : "tiene costo mensual"

    players ||--o{ asset_distributions : "tiene cargado"
    players ||--o{ playback_events : "reporta"
    players ||--o{ player_heartbeats : "reporta"
    players ||--o{ player_commands : "recibe"

    assets ||--o{ ad_order_assets : "se usa en"
    assets ||--o{ asset_distributions : "se distribuye"
    assets ||--o{ playback_events : "se reproduce"
    assets ||--o| assets : "reemplaza a"

    ad_orders ||--o{ ad_order_buildings : "cubre"
    ad_orders ||--o{ ad_order_assets : "usa"
    ad_orders ||--o{ playback_events : "atribuye"
    ad_orders ||--o| subscriptions : "es"
    ad_orders ||--o{ payments : "cobra"

    plans ||--o{ subscriptions : "define"
```

---

## Entidades por dominio

### Dominio 1 — Identidad y acceso

Quién puede entrar al sitio y a qué organización pertenece. Para MVP: email + password +
membership a una organización (comercio o administración de edificio). Sin RBAC granular,
sólo roles simples.

#### `users`

| Columna | Tipo | NULL | Notas |
|---|---|---|---|
| `id` | uuid | no | PK, default `gen_random_uuid()` |
| `email` | citext | no | UNIQUE |
| `name` | text | no | |
| `password_hash` | text | no | argon2 / bcrypt |
| `last_login_at` | timestamptz | sí | |
| `email_verified_at` | timestamptz | sí | NULL hasta verificar |
| `is_staff` | boolean | no | default `false`. Sólo equipo Auramar |
| `notification_preferences` | jsonb | no | default `'{}'::jsonb`. Mapea `event_type → enabled_channels[]`. Ej: `{"asset_rejected": ["email","in_app"], "campaign_started": ["in_app"]}`. Vacío = mandar todo por todos los canales |
| `created_at` | timestamptz | no | default `now()` |
| `updated_at` | timestamptz | no | default `now()` |

Índices: `UNIQUE(email)`.

#### `commerce_memberships`

Un user puede ser miembro de N comercios (caso agencia que maneja varios) y con N roles.

| Columna | Tipo | NULL | Notas |
|---|---|---|---|
| `id` | uuid | no | PK |
| `user_id` | uuid | no | FK → users |
| `commerce_id` | uuid | no | FK → commerces |
| `role` | text | no | enum: `owner`, `manager`, `viewer` |
| `created_at` | timestamptz | no | |

Índices: `UNIQUE(user_id, commerce_id)`.

#### `building_admin_memberships`

Análogo a commerce_memberships pero para administraciones de edificio.

| Columna | Tipo | NULL | Notas |
|---|---|---|---|
| `id` | uuid | no | PK |
| `user_id` | uuid | no | FK → users |
| `building_administration_id` | uuid | no | FK → building_administrations |
| `role` | text | no | enum: `owner`, `manager`, `viewer` |
| `created_at` | timestamptz | no | |

Índices: `UNIQUE(user_id, building_administration_id)`.

#### `invitations`

Onboarding asíncrono. Vale tanto para invitar a un miembro de un comercio como al
administrador inicial de un edificio. Una invitación viaja por email con un token único
embebido en la URL.

| Columna | Tipo | NULL | Notas |
|---|---|---|---|
| `id` | uuid | no | PK |
| `token` | text | no | UNIQUE. Opaco, ~32 chars, lo que va en el URL del email |
| `kind` | text | no | enum: `commerce_member`, `building_admin_member`, `building_admin_owner` |
| `email` | citext | no | a quién va dirigida |
| `role` | text | no | enum: `owner`, `manager`, `viewer` |
| `target_commerce_id` | uuid | sí | FK → commerces. Set si kind = `commerce_member` |
| `target_building_admin_id` | uuid | sí | FK → building_administrations. Set si kind in (`building_admin_member`, `building_admin_owner`) |
| `invited_by_user_id` | uuid | no | FK → users. Staff (para building_admin) u owner (para commerce_member) que la generó |
| `expires_at` | timestamptz | no | default `now() + interval '7 days'` |
| `accepted_at` | timestamptz | sí | NULL hasta aceptar |
| `accepted_user_id` | uuid | sí | FK → users (el que se registró) |
| `created_at` | timestamptz | no | |

CHECK: exactamente uno de `target_commerce_id` / `target_building_admin_id` está seteado,
según `kind`.

Índices: `UNIQUE(token)`, `INDEX(email, accepted_at)`, `INDEX(target_commerce_id)`,
`INDEX(target_building_admin_id)`, `INDEX(expires_at) WHERE accepted_at IS NULL`.

---

### Dominio 2 — Catálogo comercial

Quiénes son los comercios que pagan publicidad.

#### `commerces`

Un "comercio" es un cliente que paga: restaurante, gimnasio, retailer, etc.

| Columna | Tipo | NULL | Notas |
|---|---|---|---|
| `id` | uuid | no | PK |
| `name` | text | no | razón social o nombre fantasía |
| `legal_id` | text | sí | RUT (Chile). Validar formato a nivel app |
| `category` | text | no | `restaurant`, `gym`, `retail`, `health`, `other` |
| `contact_email` | citext | no | |
| `contact_phone` | text | sí | |
| `city` | text | sí | |
| `region` | text | no | default `'coquimbo'` |
| `billing_address` | text | sí | |
| `status` | text | no | enum: `active`, `suspended`. default `active` |
| `created_at` | timestamptz | no | |
| `updated_at` | timestamptz | no | |

Índices: `UNIQUE(legal_id) WHERE legal_id IS NOT NULL`, `INDEX(region, category)`.

#### `plans`

Catálogo cerrado de planes de suscripción. Pocos registros, casi una tabla de configuración.

| Columna | Tipo | NULL | Notas |
|---|---|---|---|
| `id` | uuid | no | PK |
| `code` | text | no | UNIQUE. Ej: `basic`, `pro`, `premium` |
| `name` | text | no | |
| `price_monthly` | numeric(12,2) | no | |
| `currency` | text | no | default `'CLP'` |
| `monthly_impressions_included` | integer | sí | NULL = ilimitado |
| `max_buildings_targeted` | integer | sí | NULL = ilimitado |
| `max_active_assets` | integer | sí | NULL = ilimitado |
| `description` | text | sí | |
| `is_active` | boolean | no | default `true` |
| `created_at` | timestamptz | no | |

---

### Dominio 3 — Inventario físico

Edificios, ascensores y los players instalados. Es lo que en un equivalente "real estate
ads" sería el inventario.

#### `building_administrations`

| Columna | Tipo | NULL | Notas |
|---|---|---|---|
| `id` | uuid | no | PK |
| `name` | text | no | "Administración Edificio Las Camelias" |
| `legal_id` | text | sí | RUT de la administración (si aplica) |
| `contact_email` | citext | no | |
| `contact_phone` | text | sí | |
| `notes` | text | sí | |
| `created_at` | timestamptz | no | |
| `updated_at` | timestamptz | no | |

#### `buildings`

Un building puede tener N players (uno por ascensor).

| Columna | Tipo | NULL | Notas |
|---|---|---|---|
| `id` | uuid | no | PK |
| `administration_id` | uuid | no | FK → building_administrations |
| `name` | text | no | "Edificio Las Camelias" |
| `address` | text | no | |
| `city` | text | no | |
| `region` | text | no | default `'coquimbo'` |
| `latitude` | numeric(9,6) | sí | para mapas / segmentación |
| `longitude` | numeric(9,6) | sí | |
| `elevator_count` | smallint | no | informativo |
| `residential_units` | smallint | sí | nº de departamentos (proxy de audiencia) |
| `audience_estimate_daily` | integer | sí | personas que usan el ascensor por día. Manual al onboardear |
| `daily_rate_clp` | numeric(10,2) | no | default `0`. Precio diario que se cobra al comercio por aparecer en este edificio. Insumo central del checkout |
| `capex_clp` | numeric(12,2) | sí | hardware + instalación total. Se amortiza en N meses para el cálculo de rentabilidad |
| `status` | text | no | enum: `prospect`, `contracted`, `installing`, `live`, `paused`, `decommissioned` |
| `contract_signed_at` | timestamptz | sí | |
| `installation_date` | date | sí | |
| `created_at` | timestamptz | no | |
| `updated_at` | timestamptz | no | |

Índices: `INDEX(administration_id)`, `INDEX(region, city)`, `INDEX(status)`.

> **Decisión:** `audience_estimate_daily` es manual y opcional. Es el insumo principal del
> pricing por edificio del objetivo 3. Empezar con un número estimado por el
> administrador del edificio, ajustar con datos reales una vez que haya `playback_events`.

#### `building_costs`

OPEX mensual de cada edificio (internet, mantenimiento, electricidad si aplica). Combinado
con `buildings.capex_clp / N meses`, permite calcular margen y rentabilidad — el insumo
del **objetivo 3** del proyecto.

| Columna | Tipo | NULL | Notas |
|---|---|---|---|
| `id` | uuid | no | PK |
| `building_id` | uuid | no | FK → buildings |
| `month` | date | no | primer día del mes calendario (`'2026-05-01'`) |
| `opex_clp` | numeric(12,2) | no | costo operativo del mes |
| `notes` | text | sí | desglose libre si hace falta |
| `recorded_by_user_id` | uuid | no | FK → users (staff) |
| `created_at` | timestamptz | no | |
| `updated_at` | timestamptz | no | |

Índices: `UNIQUE(building_id, month)`, `INDEX(month)`.

#### `players`

Un player = un ascensor = un RPi4. Identifica únicamente al hardware.

| Columna | Tipo | NULL | Notas |
|---|---|---|---|
| `id` | uuid | no | PK |
| `building_id` | uuid | no | FK → buildings |
| `elevator_label` | text | no | "Ascensor A", "Norte", etc. |
| `device_serial` | text | sí | número de serie del Pi, si aplica |
| `mac_address` | macaddr | sí | UNIQUE cuando no es NULL |
| `hardware_version` | text | sí | ej "rpi4-4gb" |
| `software_version` | text | sí | versión del runtime del player |
| `screen_orientation` | text | sí | `portrait` o `landscape` |
| `screen_resolution` | text | sí | ej `1920x1080` |
| `timezone` | text | no | default `'America/Santiago'` |
| `ssh_host` | text | sí | endpoint de tunneling reverso para SSH |
| `ssh_port` | integer | sí | |
| `last_seen_at` | timestamptz | sí | última vez que el player saludó al server |
| `status` | text | no | enum: `provisioned`, `online`, `offline`, `decommissioned` |
| `created_at` | timestamptz | no | |
| `updated_at` | timestamptz | no | |

Índices: `INDEX(building_id)`, `INDEX(status)`, `UNIQUE(mac_address) WHERE mac_address IS NOT NULL`.

> **Decisión:** `ssh_host/ssh_port` modelan el endpoint público al que vos te conectás
> para hacer mantenimiento (probablemente via reverse SSH tunnel). El player abre el túnel
> al boot. Esto es importante para el objetivo 1 ("debe recibir conexiones via SSH desde
> internet").

---

### Dominio 4 — Creatividades

Los assets que se muestran en pantalla. Se desacoplan del "contrato" (la campaña, la
suscripción, el anuncio gratuito) para que un mismo asset pueda usarse en varios contratos.

#### `assets`

| Columna | Tipo | NULL | Notas |
|---|---|---|---|
| `id` | uuid | no | PK |
| `owner_kind` | text | no | enum: `commerce`, `building_administration` |
| `owner_commerce_id` | uuid | sí | FK → commerces. NULL salvo si owner_kind=commerce |
| `owner_building_admin_id` | uuid | sí | FK → building_administrations. NULL salvo si owner_kind=building_administration |
| `name` | text | no | "Promo Verano 2026 - 15s" |
| `media_type` | text | no | enum: `image`, `video`, `gif` |
| `file_url` | text | no | S3 / R2 / Spaces |
| `file_size_bytes` | bigint | no | |
| `checksum_sha256` | text | no | usado para verificar integridad en el player |
| `duration_seconds` | numeric(6,2) | no | para video = real, para imagen = duración deseada en pantalla |
| `width_px` | integer | sí | |
| `height_px` | integer | sí | |
| `mime_type` | text | no | ej `video/mp4`, `image/png` |
| `moderation_status` | text | no | enum: `pending`, `approved`, `rejected`. default `pending` |
| `moderation_notes` | text | sí | razón del rechazo si aplica |
| `moderated_by_user_id` | uuid | sí | FK → users (staff) |
| `moderated_at` | timestamptz | sí | |
| `replaces_asset_id` | uuid | sí | FK → assets (self-ref). Set cuando este asset es una versión corregida de uno rechazado. Útil para que la moderación tenga contexto |
| `created_by_user_id` | uuid | no | FK → users |
| `created_at` | timestamptz | no | |
| `updated_at` | timestamptz | no | |

CHECK constraint: `(owner_kind = 'commerce' AND owner_commerce_id IS NOT NULL AND owner_building_admin_id IS NULL) OR (owner_kind = 'building_administration' AND owner_building_admin_id IS NOT NULL AND owner_commerce_id IS NULL)`.

Índices: `INDEX(owner_commerce_id)`, `INDEX(owner_building_admin_id)`, `INDEX(moderation_status)`.

> **Decisión:** moderación desde día uno. El paso de `pending` → `approved` es un gate
> antes de que el asset se distribuya. Evita que algo inadecuado llegue a un ascensor.

---

### Dominio 5 — Contratos publicitarios (el corazón del modelo)

Aquí vive la lógica de "qué anuncia quién, dónde y cuándo". Las tres formas de "demanda"
sobre los players (campaña on-demand, suscripción, anuncio gratuito del edificio) se
unifican en `ad_orders` y se diferencian por `kind`.

#### `ad_orders`

| Columna | Tipo | NULL | Notas |
|---|---|---|---|
| `id` | uuid | no | PK |
| `kind` | text | no | enum: `campaign`, `subscription`, `building_free` |
| `commerce_id` | uuid | sí | FK → commerces. Requerido si kind in (campaign, subscription) |
| `building_admin_id` | uuid | sí | FK → building_administrations. Requerido si kind=building_free |
| `subscription_id` | uuid | sí | FK → subscriptions. Sólo si kind=subscription |
| `name` | text | no | "Promo Verano - Restaurantes Coquimbo" |
| `status` | text | no | enum: `draft`, `pending_payment`, `pending_review`, `scheduled`, `active`, `paused`, `ended`, `cancelled` |
| `priority` | smallint | no | default `100`. Mayor número = más prioridad |
| `weight` | numeric(6,2) | no | default `1.0`. Peso relativo al competir por slots |
| `start_date` | date | no | día desde el cual aplica, inclusive (en TZ del player) |
| `end_date` | date | sí | día hasta el cual aplica, inclusive. NULL = sin cierre (suscripción rolling) |
| `runs_on_days_of_week` | smallint[] | sí | ISO weekday (1=Lun…7=Dom). NULL = corre todos los días en la ventana `[start_date, end_date]` |
| `daily_impression_target` | integer | sí | objetivo diario; opcional |
| `total_impression_target` | integer | sí | objetivo total; opcional |
| `budget_total` | numeric(12,2) | sí | sólo aplica a campañas |
| `currency` | text | no | default `'CLP'` |
| `created_by_user_id` | uuid | no | FK → users |
| `created_at` | timestamptz | no | |
| `updated_at` | timestamptz | no | |

CHECK constraints:
- `(kind = 'campaign' AND commerce_id IS NOT NULL AND building_admin_id IS NULL)`
- `(kind = 'subscription' AND commerce_id IS NOT NULL AND subscription_id IS NOT NULL AND building_admin_id IS NULL)`
- `(kind = 'building_free' AND building_admin_id IS NOT NULL AND commerce_id IS NULL AND budget_total IS NULL)`

Índices: `INDEX(status, start_date, end_date)`, `INDEX(commerce_id)`, `INDEX(kind, status)`. Si las queries de scheduling se vuelven pesadas, agregar un GIN sobre `runs_on_days_of_week`.

> **Decisión 1 (período):** un `ad_order` por suscripción puede regenerarse mes a mes (un
> order por período de facturación) o ser persistente con cambio de status. Se recomienda
> lo primero: cada mes se crea un nuevo `ad_order` ligado a la misma `subscription`. Eso
> simplifica reporting por período y el historial queda inmutable.
>
> **Decisión 2 (patrón semanal):** `runs_on_days_of_week` se interpreta así:
> - `NULL` o `[1,2,3,4,5,6,7]` → corre todos los días dentro de `[start_date, end_date]`.
> - `[6,7]` → sólo fines de semana.
> - `[1,3,5]` → lunes, miércoles, viernes.
>
> Esta misma columna sirve para los tres `kind`. Para campañas one-off ("este viernes
> específico"), basta con `start_date = end_date = '2026-05-15'` y `runs_on_days_of_week
> = NULL`. Para suscripciones, el patrón se hereda desde `subscriptions.day_pattern`
> cuando se genera el ad_order de cada mes.

#### `ad_order_buildings` (M:N)

A qué edificios apunta este order.

| Columna | Tipo | NULL | Notas |
|---|---|---|---|
| `ad_order_id` | uuid | no | FK → ad_orders. PK compuesta |
| `building_id` | uuid | no | FK → buildings. PK compuesta |
| `weight` | numeric(6,2) | no | default `1.0`. Para distribuir desigualmente entre edificios |
| `created_at` | timestamptz | no | |

PK: `(ad_order_id, building_id)`. Índices: `INDEX(building_id, ad_order_id)`.

> **Decisión:** la granularidad de targeting es a nivel **building**, no player. Si el
> edificio tiene 3 ascensores, el contrato cubre los 3. Simplifica pricing y reporting.

#### `ad_order_assets` (M:N)

Qué assets puede usar este order, con peso relativo.

| Columna | Tipo | NULL | Notas |
|---|---|---|---|
| `ad_order_id` | uuid | no | FK → ad_orders. PK compuesta |
| `asset_id` | uuid | no | FK → assets. PK compuesta |
| `weight` | numeric(6,2) | no | default `1.0`. Para rotación |
| `created_at` | timestamptz | no | |

PK: `(ad_order_id, asset_id)`.

#### `subscriptions`

El "contrato madre" recurrente que genera `ad_orders` mes a mes.

| Columna | Tipo | NULL | Notas |
|---|---|---|---|
| `id` | uuid | no | PK |
| `commerce_id` | uuid | no | FK → commerces |
| `plan_id` | uuid | no | FK → plans |
| `status` | text | no | enum: `active`, `paused`, `cancelled`, `past_due` |
| `day_pattern` | smallint[] | sí | ISO weekday (1=Lun…7=Dom). NULL = todos los días. Se hereda a los `ad_orders` mensuales |
| `started_on` | date | no | primer día cubierto |
| `current_period_start` | date | no | inicio del período de facturación vigente |
| `current_period_end` | date | no | fin del período (inclusive) |
| `next_renewal_at` | timestamptz | sí | momento del próximo cobro. NULL si cancelada |
| `cancelled_at` | timestamptz | sí | |
| `cancellation_reason` | text | sí | |
| `created_at` | timestamptz | no | |
| `updated_at` | timestamptz | no | |

Índices: `INDEX(commerce_id, status)`, `INDEX(next_renewal_at) WHERE status = 'active'`.

> **Cómo se hereda el patrón a los `ad_orders`:** cuando llega el job mensual de
> generación, se crea un `ad_order` con `kind='subscription'`, `subscription_id` apuntando
> acá, y `runs_on_days_of_week = subscriptions.day_pattern`. `start_date`/`end_date` del
> ad_order toman el rango del período. Cambiar el patrón en `subscriptions` afecta sólo
> a los ad_orders **futuros**, no a los ya generados — ese es el sentido de la
> regeneración mensual.

---

### Dominio 6 — Operación de players

Lo que pasa "en el ascensor". Distribución, scheduling, telemetría y reproducciones
efectivas. **Acá vive el grueso del volumen.**

#### `asset_distributions`

Estado de cada asset en cada player. Le permite al server saber si tiene que mandar el
archivo o no, y al player saber qué tiene cargado.

| Columna | Tipo | NULL | Notas |
|---|---|---|---|
| `player_id` | uuid | no | FK → players. PK compuesta |
| `asset_id` | uuid | no | FK → assets. PK compuesta |
| `state` | text | no | enum: `pending`, `downloading`, `downloaded`, `failed`, `removed` |
| `downloaded_at` | timestamptz | sí | |
| `last_verified_at` | timestamptz | sí | última vez que el player confirmó que tiene el archivo |
| `bytes_local` | bigint | sí | tamaño del archivo en disco del player |
| `error_message` | text | sí | si state = failed |
| `updated_at` | timestamptz | no | |

PK: `(player_id, asset_id)`. Índices: `INDEX(asset_id, state)`, `INDEX(player_id, state)`.

#### `player_schedules`

La **playlist del día** para cada player. Es la lista de assets que pueden reproducirse en
ese player en esa fecha, con un peso para la rotación. **El player elige aleatoriamente
con peso** durante el día — no hay slots ni horarios pre-asignados.

Se materializa por un cron nocturno que combina, para cada player:
- el building del player,
- los `ad_orders` con `status='active'` cuya ventana `[start_date, end_date]` contiene el
  día objetivo,
- y cuyo `runs_on_days_of_week` incluye el día de la semana (o es NULL).

| Columna | Tipo | NULL | Notas |
|---|---|---|---|
| `player_id` | uuid | no | FK → players. Parte de la PK |
| `for_date` | date | no | día en TZ del player. Parte de la PK |
| `ad_order_id` | uuid | no | FK → ad_orders. Atribución. Parte de la PK |
| `asset_id` | uuid | no | FK → assets. Parte de la PK |
| `weight` | numeric(8,4) | no | peso efectivo = `ad_orders.priority × ad_orders.weight × ad_order_assets.weight`. El player sortea con probabilidad proporcional a este peso |
| `generated_at` | timestamptz | no | cuándo se materializó este registro |

PK: `(player_id, for_date, ad_order_id, asset_id)`.
Índices: `INDEX(for_date, player_id)`, `INDEX(ad_order_id, for_date)`.

> **Cómo lo consume el player:** al comenzar el día (o cuando levanta su buffer), pide al
> server `GET /api/players/<id>/schedule?date=YYYY-MM-DD`. El server devuelve la lista de
> assets con sus pesos. El player ya tiene los archivos descargados (vía
> `asset_distributions`) y los va rotando en bucle eligiendo aleatoriamente con peso. Si
> pierde WiFi, sigue usando la lista del día localmente.
>
> **Por qué no hay slots ni horarios:** porque la regla de negocio acordada es que la
> rotación es aleatoria dentro del día — no hace falta un orden fijo. Si en el futuro
> aparece un requerimiento de "ese asset siempre a las 18 hs" se agrega una tabla
> `player_schedule_slots` sin tocar esta.
>
> **Regeneración:** el cron nocturno regenera la tabla para "mañana". También se puede
> disparar regeneración on-demand cuando se crea / cancela un `ad_order` que afecta a un
> player (delete + insert para `(player_id, for_date)` >= hoy).

#### `player_commands`

Cola de comandos `server → player`. La API contract los viaja piggyback en la respuesta
de `POST /v1/players/{id}/heartbeat`. El player ackea cada comando con
`POST /v1/players/{id}/commands/{command_id}/ack`.

| Columna | Tipo | NULL | Notas |
|---|---|---|---|
| `id` | uuid | no | PK |
| `player_id` | uuid | no | FK → players |
| `kind` | text | no | enum: `resync_schedule`, `resync_distributions`, `restart_player`, `wipe_cache`, `update_software` |
| `payload` | jsonb | sí | parámetros del comando (ej: `{"for_date":"2026-05-15"}`, `{"version":"0.2.0","download_url":"..."}`) |
| `status` | text | no | enum: `pending`, `sent`, `acked_ok`, `acked_failed`, `acked_skipped`, `expired` |
| `issued_by_user_id` | uuid | sí | FK → users (staff). NULL si lo emitió un job automático |
| `issued_at` | timestamptz | no | default `now()` |
| `sent_at` | timestamptz | sí | cuando viajó al player en una respuesta de heartbeat |
| `acked_at` | timestamptz | sí | cuando el player ackeó |
| `ack_result` | text | sí | `ok`, `failed`, `skipped` (espejo del POST /ack) |
| `ack_notes` | text | sí | mensaje del player si falló |
| `expires_at` | timestamptz | no | default `now() + interval '24 hours'`. Job nocturno marca expired si no se ackeó |

Índices: `INDEX(player_id, status, issued_at)`, `INDEX(status, expires_at)`.

> **Decisión:** retención largo plazo. Cada player puede acumular muchos comandos a lo
> largo del tiempo (resyncs, restarts, etc.). Conviene mover los registros `acked_*` o
> `expired` con más de 90 días al cold storage o eliminarlos — el valor histórico
> después de 90 días es bajo.

#### `playback_events`

El registro de oro: cada vez que un player reproduce un asset, emite un evento. Es la
fuente de verdad para billing, reporting y "reproducción efectiva".

| Columna | Tipo | NULL | Notas |
|---|---|---|---|
| `id` | bigint | no | identity, PK |
| `player_id` | uuid | no | FK → players |
| `asset_id` | uuid | no | FK → assets |
| `ad_order_id` | uuid | sí | FK → ad_orders. NULL si el player reproduce algo no atribuible (fallback) |
| `started_at` | timestamptz | no | hora local convertida a UTC |
| `ended_at` | timestamptz | sí | NULL si todavía no terminó cuando se reportó |
| `duration_played_seconds` | numeric(6,2) | sí | tiempo real reproducido (puede ser < duration del asset si hubo interrupción) |
| `completed` | boolean | no | true si reprodujo entero |
| `client_event_id` | uuid | no | UNIQUE por player. ID generado por el player para idempotencia |
| `received_at` | timestamptz | no | cuándo lo recibió el server |
| `payload` | jsonb | sí | metadata libre del player (versión, último error, etc.) |

Índices: `INDEX(asset_id, started_at)`, `INDEX(ad_order_id, started_at)`, `INDEX(player_id, started_at)`, `UNIQUE(player_id, client_event_id)`.

**Particionamiento sugerido:** `RANGE` por mes en `started_at` desde día 1. Las queries de
reporting casi siempre son "último mes / última semana / hoy" y los partitions barren
trivialmente. Cuando barras un mes entero podés moverlo a almacenamiento frío.

#### `player_heartbeats`

Telemetría liviana, periódica. No se usa para billing.

| Columna | Tipo | NULL | Notas |
|---|---|---|---|
| `id` | bigint | no | identity, PK |
| `player_id` | uuid | no | FK → players |
| `reported_at` | timestamptz | no | |
| `cpu_pct` | numeric(5,2) | sí | |
| `mem_pct` | numeric(5,2) | sí | |
| `disk_pct` | numeric(5,2) | sí | |
| `temperature_c` | numeric(5,2) | sí | sensor del Pi |
| `network_quality` | text | sí | ej "good", "poor", "offline" |
| `last_played_asset_id` | uuid | sí | FK → assets |
| `software_version` | text | sí | |
| `payload` | jsonb | sí | |

Índices: `INDEX(player_id, reported_at DESC)`.

**Particionamiento:** misma idea que `playback_events` — por mes. Estos datos pierden valor
rápido; podés retener 90 días y archivar el resto.

---

### Dominio 7 — Cobros

Para el prototipo, modelo simple: cada `ad_order` puede tener cero o más `payments`. Las
campañas tienen un pago al confirmar la orden. Las suscripciones tienen un pago por
período de facturación.

#### `payments`

| Columna | Tipo | NULL | Notas |
|---|---|---|---|
| `id` | uuid | no | PK |
| `ad_order_id` | uuid | no | FK → ad_orders |
| `commerce_id` | uuid | no | FK → commerces. Denormalizado para reporting rápido |
| `amount` | numeric(12,2) | no | |
| `currency` | text | no | default `'CLP'` |
| `gateway` | text | no | enum: `stripe`, `mercadopago`, `transbank`, `bank_transfer`, `manual` |
| `gateway_payment_id` | text | sí | id del lado del gateway |
| `status` | text | no | enum: `pending`, `succeeded`, `failed`, `refunded` |
| `paid_at` | timestamptz | sí | |
| `failure_reason` | text | sí | |
| `metadata` | jsonb | sí | response del gateway |
| `created_at` | timestamptz | no | |
| `updated_at` | timestamptz | no | |

Índices: `INDEX(ad_order_id)`, `INDEX(commerce_id, status)`, `INDEX(gateway, gateway_payment_id)`.

---

### Dominio 8 — Soporte y auditoría

Cross-cutting: ni inventario ni contrato ni operación de players, pero crítico para
operar el negocio con higiene.

#### `support_tickets`

Reportes de problemas y solicitudes. Pueden venir desde el panel del comercio, del admin
de edificio, o desde staff atendiendo un caso. Un ticket puede apuntar a cualquier
entidad del sistema vía `target_kind` / `target_id`.

| Columna | Tipo | NULL | Notas |
|---|---|---|---|
| `id` | uuid | no | PK |
| `opened_by_user_id` | uuid | no | FK → users |
| `opened_by_kind` | text | no | enum: `commerce`, `building_administration`, `staff` (espejo del rol contextual) |
| `kind` | text | no | enum: `screen_off`, `inadequate_content`, `vandalism`, `connectivity`, `billing_dispute`, `refund_request`, `other` |
| `subject` | text | no | título corto |
| `body` | text | no | descripción del usuario |
| `status` | text | no | enum: `open`, `in_progress`, `waiting_user`, `resolved`, `closed` |
| `target_kind` | text | sí | ej `player`, `building`, `commerce`, `ad_order` |
| `target_id` | uuid | sí | ID polimórfico (no FK físico) |
| `assigned_to_user_id` | uuid | sí | FK → users (staff) |
| `resolution` | text | sí | notas internas del cierre |
| `resolved_at` | timestamptz | sí | |
| `created_at` | timestamptz | no | |
| `updated_at` | timestamptz | no | |

Índices: `INDEX(status, created_at)`, `INDEX(opened_by_user_id)`,
`INDEX(assigned_to_user_id, status)`, `INDEX(target_kind, target_id)`.

> **Notas:** `target_kind/target_id` es polimórfico a propósito — un ticket puede apuntar
> a casi cualquier cosa y agregar FKs reales sería un dolor. La aplicación valida la
> existencia del target cuando se crea el ticket. Si más adelante se justifica, se puede
> partir en tablas `ticket_player_refs`, `ticket_payment_refs`, etc.

#### `audit_log`

Registro inmutable de acciones sensibles. La aplicación inserta acá cada vez que un
staff (o un job) hace algo cuya trazabilidad importa: decommission de un player,
verificación manual de pago, aprobación de asset, impersonation, comandos remotos,
edición de planes, cierre manual de período.

| Columna | Tipo | NULL | Notas |
|---|---|---|---|
| `id` | bigint | no | identity, PK |
| `user_id` | uuid | sí | FK → users. NULL si fue un job de sistema |
| `action` | text | no | string estable, dot.notation. Ej: `player.decommission`, `payment.verify_manual`, `asset.approve`, `subscription.close_period`, `user.impersonate.start` |
| `target_kind` | text | no | ej `player`, `payment`, `asset`, `commerce` |
| `target_id` | uuid | sí | |
| `payload` | jsonb | sí | snapshot del cambio (ej: `{"from_status":"pending","to_status":"succeeded"}`) |
| `ip_address` | inet | sí | IP de la request |
| `user_agent` | text | sí | UA de la request |
| `created_at` | timestamptz | no | default `now()` |

Índices: `INDEX(user_id, created_at DESC)`,
`INDEX(target_kind, target_id, created_at DESC)`,
`INDEX(action, created_at DESC)`.

**Particionamiento:** RANGE por mes en `created_at`, igual que `playback_events`. La
retención sugerida es 24 meses online + archivo después.

> **Decisión:** `audit_log` es **append-only** desde la aplicación. No tiene `UPDATE` ni
> `DELETE` en su lógica de negocio. Si llegara a hacer falta corregir un registro, se
> hace con una entrada nueva (`action: 'audit_log.correction'`) referenciando el original.

---

## Queries comunes (para que el modelo se entienda mejor)

### A) Dado un player y una fecha, ¿qué assets pueden reproducirse?

Esta es la query que corre el **cron nocturno** para materializar `player_schedules`:

```sql
WITH params AS (
    SELECT $1::uuid AS player_id, $2::date AS for_date
)
SELECT
    p.id AS player_id,
    params.for_date,
    ao.id AS ad_order_id,
    a.id  AS asset_id,
    (ao.priority * ao.weight * aoa.weight)::numeric(8,4) AS weight
FROM params
JOIN players p              ON p.id = params.player_id
JOIN ad_order_buildings aob ON aob.building_id = p.building_id
JOIN ad_orders ao           ON ao.id = aob.ad_order_id
                            AND ao.status = 'active'
                            AND ao.start_date <= params.for_date
                            AND (ao.end_date IS NULL OR ao.end_date >= params.for_date)
                            AND (ao.runs_on_days_of_week IS NULL
                                 OR EXTRACT(ISODOW FROM params.for_date)::smallint
                                    = ANY(ao.runs_on_days_of_week))
JOIN ad_order_assets aoa    ON aoa.ad_order_id = ao.id
JOIN assets a               ON a.id = aoa.asset_id
                            AND a.moderation_status = 'approved'
JOIN asset_distributions ad ON ad.player_id = p.id
                            AND ad.asset_id = a.id
                            AND ad.state = 'downloaded';
```

El resultado se inserta tal cual en `player_schedules`. El player lo consume al iniciar el
día y rota aleatoriamente con probabilidad proporcional a `weight`.

> **Atención al `EXTRACT(ISODOW ...)`**: Postgres devuelve 1=Lun…7=Dom, que coincide con
> nuestra convención de `runs_on_days_of_week`. **No** usar `DOW` (domingo=0).

### B) Impresiones reproducidas por una campaña en el período

```sql
SELECT count(*) AS impresiones,
       count(*) FILTER (WHERE completed) AS impresiones_completas
FROM playback_events
WHERE ad_order_id = $1
  AND started_at >= $2
  AND started_at <  $3;
```

### C) Top edificios por facturación del mes

```sql
SELECT b.id, b.name,
       sum(pay.amount) AS facturado
FROM playback_events pe
JOIN ad_orders ao         ON ao.id = pe.ad_order_id
JOIN ad_order_buildings ab ON ab.ad_order_id = ao.id
JOIN buildings b           ON b.id = ab.building_id
JOIN payments pay          ON pay.ad_order_id = ao.id
                          AND pay.status = 'succeeded'
WHERE pe.started_at >= date_trunc('month', now())
GROUP BY b.id, b.name
ORDER BY facturado DESC
LIMIT 20;
```

### D) Players inalcanzables (no reportan hace > 30 min)

```sql
SELECT p.id, p.elevator_label, b.name AS edificio, p.last_seen_at
FROM players p
JOIN buildings b ON b.id = p.building_id
WHERE p.status != 'decommissioned'
  AND (p.last_seen_at IS NULL OR p.last_seen_at < now() - interval '30 minutes');
```

---

## Decisiones clave (resumen)

1. **`ad_orders` unifica campaña + suscripción + free-ad.** Una sola tabla, un solo
   scheduler, un solo reporting.
2. **Targeting a nivel building, no player.** El comercio piensa "quiero salir en este
   edificio", no "en ese ascensor".
3. **Assets desacoplados del contrato.** Un mismo creative puede usarse en varias
   campañas / suscripciones simultáneamente.
4. **`playback_events` particionado por mes desde día uno.** Es la tabla que va a
   crecer; tenerla particionada de entrada evita migración dolorosa después.
5. **`player_schedules` es la playlist del día.** Se materializa cada noche por cron. El
   player la baja una vez al día, rota aleatoriamente con peso, y puede seguir corriendo
   offline horas. Sin slots ni horarios — la rotación aleatoria es la regla de negocio.
6. **Granularidad de tiempo = día.** Mínima ventana vendible. Las suscripciones expresan
   patrón semanal vía `day_pattern smallint[]` (ISO weekday). Cualquier necesidad horaria
   futura se agrega como tabla nueva sin romper este modelo.
7. **Moderación de assets desde el principio.** Un solo campo (`moderation_status`)
   evita el dolor de agregarlo cuando ya tenés assets en producción.
8. **Polimorfismo controlado con CHECK constraints.** `assets.owner_kind` y `ad_orders.kind`
   tienen FKs nullables con constraints — más limpio que tabla polimórfica con `target_id`.
9. **UUIDs por defecto, bigint sólo en tablas de alto volumen** (eventos y heartbeats).
10. **Postgres único para todo en el MVP.** Cuando los `playback_events` lleguen a decenas
    de millones, mover a réplica analytics. El modelo está preparado para ese corte sin
    cambios.

---

## Lo que dejé afuera del MVP (y por qué)

| Feature | Por qué se posterga |
|---|---|
| **RBAC granular** (matriz de permisos) | Rol enum simple alcanza para 5 personas en cada org. Agregar después es barato si hay `role` en memberships. |
| **Targeting horario** (mostrar restaurantes sólo de 12 a 14 hs) | Día de la semana SÍ está en el MVP (`runs_on_days_of_week`). La granularidad horaria adentro de un día se modela con `ad_order_time_windows(ad_order_id, hour_from, hour_to)` cuando aparezca la necesidad. |
| **Subasta / bidding en tiempo real** | Pricing fijo en MVP. Suficiente con `priority` + `weight` para distribuir. |
| **A/B testing de creatividades** | Se puede simular agregando varios assets a un mismo `ad_order` con diferente `weight`. |
| **Multi-currency** | Sólo CLP. Default en columna, cambiar cuando salgan de Coquimbo. |
| **Wallet / pre-pago de créditos** | Pago directo por orden alcanza. Si el negocio pide créditos prepagos, agregar `commerce_credit_balance` y `credit_movements`. |
| **Geofencing / segmentación por demografía del edificio** | Se modela como atributos adicionales en `buildings` cuando llegue el momento. |
| **Aprobación del administrador del edificio sobre creatividades comerciales** | Para piloto, modera Auramar. Si el administrador quiere veto, se puede agregar una tabla `building_asset_blocklist`. |
| **Multi-tenant data isolation a nivel DB (RLS)** | Aplicación-level scoping es suficiente para prototipo. RLS cuando haya escala y stakes regulatorios. |

---

## Próximos pasos sugeridos

1. **Confirmar las decisiones discutibles** (especialmente: targeting a nivel building,
   suscripción genera ad_order mes a mes vs persistente, schedule materializado).
2. **Crear el repo de backend** (`/custom-project add-repo git@github.com:.../auramar-api.git`).
3. **Setup de Postgres en el VPS** y registrarlo (`/custom-project add-db
   "postgresql://..."`). Con `add-db` y `introspect_db.py`, una vez que corras las
   primeras migrations, vas a tener `docs/db-schema-auramar-dev.md` autogenerado y vivo.
4. **Migrations en orden de dependencia:** dominios 1-2 → dominio 3 → dominio 4 → dominio 5
   → dominio 6 → dominio 7.
5. **Seed data mínima** para el piloto: 1 administración, 1 edificio, 1 player provisionado,
   1 comercio de prueba, 1 plan, 1 asset aprobado.
