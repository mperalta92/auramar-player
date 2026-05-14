# Historias de usuario · v1

Backlog inicial de stories para el MVP de Auramar, organizado por persona / flujo. El
foco está en lo que se necesita para los **objetivos 1 y 2 del proyecto** (prototipo
end-to-end + piloto en 1 edificio), con una pizca del objetivo 3 (reportes para el modelo
de negocio rentable).

## Convenciones

- **Formato:** `Como [rol] quiero [acción] para [beneficio]`, con criterios en Gherkin
  (Dado / Cuando / Entonces). Cada story cita las **tablas tocadas** del
  `data-model-v1.md` y, cuando corresponde, **gaps del modelo** que aparecen al implementarla.
- **IDs estables:** `US-<FLUJO>-NNN`. Una vez asignados no se reusan ni se renumeran (si
  una story se descarta queda con status `dropped`).
- **Tres familias de personas:**
  - **`COMM`** — Comercios anunciantes (restaurantes, gimnasios, retail).
  - **`BLDG`** — Administradores de edificios.
  - **`STAFF`** — Personal interno de Auramar (ventas, técnica, moderación, finance).
- **Prioridades:** P0 (bloquea piloto), P1 (importante para escalar), P2 (deseable).

---

## Flujo 1 · Compra (COMM)

El customer journey del comercio anunciante: cuenta → primer asset → primera campaña →
seguimiento → renovación / cancelación.

### US-COMM-001 · Crear cuenta de comercio · `P0`

Como **encargado de marketing de un comercio**
quiero **crear una cuenta en Auramar con email y contraseña**
para **empezar a publicar campañas publicitarias en los ascensores**.

**Criterios de aceptación:**
- Dado que estoy en la landing y hago click en "Crear cuenta"
  cuando ingreso nombre, email y password válidos
  entonces se crea un `users` (is_staff=false) y se me envía un email de verificación.
- Dado que verifiqué mi email
  cuando ingreso por primera vez
  entonces se me pide completar los datos del comercio (nombre, RUT opcional, categoría,
  contacto, ciudad, billing_address)
  y se crea `commerces` con `region='coquimbo'` (default) + `commerce_memberships`
  ligando ese user con role `owner`.
- Si el email ya existe → respuesta 409 con mensaje claro.

**Datos tocados:** `users`, `commerces`, `commerce_memberships`.

---

### US-COMM-002 · Invitar miembros al equipo del comercio · `P1`

Como **owner de un comercio**
quiero **invitar a otros miembros con un rol específico (`manager` o `viewer`)**
para **delegar la operación publicitaria sin compartir mi cuenta**.

**Criterios de aceptación:**
- Como owner puedo enviar invitaciones por email indicando role.
- El invitado recibe un email con link único que expira en 7 días.
- Al aceptar, se crea el `users` (si no existe) y un `commerce_memberships`.
- Un user puede ser miembro de varios comercios (caso: agencia que opera varias marcas).

**Datos tocados:** `users`, `commerce_memberships`.
**Gap:** falta tabla `invitations(token, kind, target_*, expires_at, accepted_at)`.

---

### US-COMM-003 · Subir una creatividad · `P0`

Como **manager de un comercio**
quiero **subir un asset (imagen, video o GIF) que cumple las especificaciones técnicas**
para **poder usarlo en mis campañas y suscripciones**.

**Criterios de aceptación:**
- El sistema acepta `image/png`, `image/jpeg`, `image/gif`, `video/mp4`.
- Validaciones (cliente y server): tamaño máximo 50 MB, video entre 5 y 30 segundos,
  resolución entre 1080×1920 y 3840×2160. Orientación vertical preferida.
- Al subir, el archivo va al object storage y se crea `assets` con `owner_kind='commerce'`,
  `owner_commerce_id` del comercio activo, `moderation_status='pending'`,
  `created_by_user_id`.
- Para video, `duration_seconds` se calcula automáticamente. Para imagen, se le pide al
  usuario indicar duración deseada (default 10s, rango 5–20s).
- El asset queda con badge "Pendiente de moderación" y no puede usarse en campañas hasta
  pasar a `approved`.

**Datos tocados:** `assets`.

---

### US-COMM-004 · Recibir resultado de moderación · `P0`

Como **manager de un comercio**
quiero **ser notificado cuando un asset mío fue aprobado o rechazado, con el motivo**
para **poder usarlo o corregirlo rápido**.

**Criterios de aceptación:**
- Cuando staff cambia `moderation_status='approved'` → email al `created_by_user_id` y
  notificación in-app.
- Cuando staff cambia a `rejected` → mismo email + notificación con `moderation_notes`
  visible.
- Si fue rechazado, puedo subir una versión corregida (nuevo `assets`); el original queda
  en mi historial con badge "Rechazado".

**Datos tocados:** `assets.moderation_status`, `assets.moderation_notes`.

---

### US-COMM-005 · Crear una campaña on-demand de uno o varios días · `P0`

Como **manager de un comercio**
quiero **comprar publicidad para días específicos en uno o más edificios seleccionados**
para **promocionar una oferta puntual con presupuesto controlado**.

**Criterios de aceptación:**
- Wizard de 4 pasos:
  1. **Días:** calendario donde marco fechas (unidad mínima = 1 día calendario, no
     consecutivos permitidos).
  2. **Edificios:** lista filtrable por ciudad / comuna con `audience_estimate_daily`,
     `daily_rate_clp` y precio total calculado.
  3. **Asset(s):** 1 a 5 de mis assets `approved`. Si elijo más de uno, todos rotan con
     weight=1 por default; puedo ajustar weights.
  4. **Confirmación y pago.**
- El precio total se calcula como `Σ días × Σ edificios × buildings.daily_rate_clp`.
- Al confirmar, se crea:
  - Un `ad_orders` con `kind='campaign'`, `commerce_id`, `status='pending_payment'`.
  - Si los días son **contiguos**: `start_date=min(días)`, `end_date=max(días)`,
    `runs_on_days_of_week=NULL`.
  - Si los días son **un único día**: `start_date=end_date=ese día`,
    `runs_on_days_of_week=NULL`.
  - Si los días son **no contiguos**: **un `ad_orders` separado por cada segmento
    contiguo** (recomendación MVP — más simple que codificar listas arbitrarias de fechas).
  - `ad_order_buildings` por cada edificio elegido.
  - `ad_order_assets` por cada asset con su weight.
- El ad_order pasa a `scheduled` cuando se confirma el pago, y automáticamente a `active`
  cuando llega `start_date`.

**Datos tocados:** `ad_orders`, `ad_order_buildings`, `ad_order_assets`, `payments`.

**Gaps del modelo:**
- `buildings.daily_rate_clp numeric(10,2)` — pricing por edificio (no estaba en v1.1).
- Eventualmente `buildings.surge_multipliers jsonb` para descuentos por volumen o
  temporada.

---

### US-COMM-006 · Pagar una campaña · `P0`

Como **comercio**
quiero **pagar mi campaña con tarjeta o transferencia bancaria**
para **dejarla activa y empezar a tener reproducciones**.

**Criterios de aceptación:**
- Métodos: tarjeta (Stripe / MercadoPago / Transbank — proveedor a definir) y
  transferencia bancaria manual.
- Tarjeta: se crea `payments` con `gateway`, `gateway_payment_id`, `status='succeeded'`;
  `ad_orders.status` pasa a `scheduled`.
- Transferencia: `payments` con `status='pending'`; el ad_order queda en
  `pending_payment` hasta que staff verifique (ver US-STAFF-012).
- Recibo factura por email una vez confirmado el pago.

**Datos tocados:** `payments`, `ad_orders.status`.

---

### US-COMM-007 · Crear una suscripción con patrón semanal · `P1`

Como **comercio recurrente**
quiero **contratar un plan mensual que cubra ciertos días de la semana en N edificios**
para **tener presencia continua sin recomprar todos los meses**.

**Criterios de aceptación:**
- Wizard similar al de campaña, con un paso extra para el **patrón semanal**:
  checkboxes Lun/Mar/Mié/Jue/Vie/Sáb/Dom o presets ("Todos los días",
  "Sólo fines de semana", "Días hábiles").
- Elijo un `plans` activo (afecta `max_buildings_targeted`, `max_active_assets`,
  `monthly_impressions_included`).
- Al confirmar, se crea:
  - Un `subscriptions` con `day_pattern` (smallint[] ISO weekday o NULL),
    `started_on`, `current_period_start/end`, `next_renewal_at`, `status='active'`.
  - El primer `ad_orders` con `kind='subscription'`, `subscription_id`,
    `runs_on_days_of_week=day_pattern`, `start_date=current_period_start`,
    `end_date=current_period_end`.
  - `ad_order_buildings` y `ad_order_assets`.
- Mes a mes, el cron de renovación genera un nuevo `ad_orders` para el siguiente período,
  copiando el `day_pattern` actual de la subscription.

**Datos tocados:** `subscriptions`, `ad_orders`, `ad_order_buildings`, `ad_order_assets`,
`plans`, `payments`.

---

### US-COMM-008 · Ver progreso de mis campañas y suscripciones · `P0`

Como **comercio**
quiero **ver cuántas reproducciones tuvo cada campaña/suscripción mía hasta ahora**
para **evaluar el rendimiento de mi inversión**.

**Criterios de aceptación:**
- "Mis campañas" lista con: nombre, estado, fechas, edificios, asset(s),
  reproducciones acumuladas hoy / total, % de avance vs target si lo configuré.
- Al entrar en una campaña veo:
  - Histograma de reproducciones por día desde `start_date`.
  - Top edificios por reproducciones.
  - Comparativa de assets si hay >1.
  - Última reproducción registrada (timestamp).
- Refresh cada 5 min (no necesita ser sub-segundo).

**Datos tocados:** read-only sobre `playback_events`, `ad_orders`,
`ad_order_buildings`, `ad_order_assets`, `buildings`, `assets`.

---

### US-COMM-009 · Pausar o cancelar una campaña activa · `P1`

Como **comercio**
quiero **pausar temporalmente o cancelar una campaña en curso**
para **manejar cambios de último minuto o errores**.

**Criterios de aceptación:**
- Pausar: `ad_orders.status='paused'`. La regeneración nocturna de `player_schedules`
  excluye orders pausados.
- Para reflejar el cambio **inmediatamente**, el server encola comandos
  `resync_schedule` a todos los players afectados; el player baja la nueva playlist en
  su próximo heartbeat.
- Reactivar order pausado → vuelve a `active` y se hace resync.
- Cancelar (requiere confirmación) → `status='cancelled'`, no reactivable.
- Reembolso → ver US-COMM-013.

**Datos tocados:** `ad_orders.status`, cola de comandos al player.

---

### US-COMM-010 · Pausar o cancelar suscripción · `P1`

Como **comercio**
quiero **poder pausar mi suscripción por un período o cancelarla**
para **gestionar gastos según necesidad**.

**Criterios de aceptación:**
- Pausar: `subscriptions.status='paused'`. No se genera el `ad_orders` del próximo
  período; el del período actual sigue activo hasta su `end_date`.
- Cancelar: `subscriptions.status='cancelled'`, `cancelled_at=now()`. Sin proración: el
  período actual completa.
- Reactivar suscripción pausada: nuevo período arranca desde el próximo ciclo.

**Datos tocados:** `subscriptions`.

---

### US-COMM-011 · Ver historial de facturación y descargar comprobantes · `P1`

Como **encargado financiero del comercio**
quiero **acceder a todos los pagos hechos y descargar las facturas**
para **registrar el gasto contablemente**.

**Criterios de aceptación:**
- Sección "Facturación" con tabla: fecha, concepto (campaña / suscripción mes), monto,
  método, estado.
- Cada `payments.status='succeeded'` permite descargar PDF con datos fiscales.
- Filtros: rango de fechas, estado.

**Datos tocados:** `payments`.

---

### US-COMM-012 · Recibir alertas de eventos relevantes · `P2`

Como **comercio**
quiero **recibir notificaciones (email + in-app) cuando algo importante pasa con mis
campañas o suscripciones**
para **no perderme problemas u oportunidades**.

**Criterios de aceptación:**
- Notificar:
  - Mi campaña arrancó (`scheduled` → `active`).
  - Mi campaña terminó (alcanzó `end_date`).
  - Mi suscripción se renovó (nuevo período generado).
  - Cobro de suscripción falló (status `past_due`).
  - Asset rechazado por moderación.
- Configurables: el user puede silenciar tipos específicos en preferencias.

**Datos tocados:** `users`.
**Gap:** `users.notification_preferences jsonb`.

---

### US-COMM-013 · Solicitar reembolso · `P2`

Como **comercio**
quiero **reportar un problema con mi campaña (player offline, contenido errado, etc.)
y solicitar reembolso**
para **recuperar parte o el total del pago si corresponde**.

**Criterios de aceptación:**
- Botón "Reportar problema" en cada campaña → abre formulario describiendo problema.
- Genera un ticket interno; staff revisa, decide y comunica resolución.
- Si aprueba reembolso, `payments.status='refunded'` (total en MVP — sin parcial).
- Comercio recibe email de confirmación.

**Datos tocados:** `payments.status`.
**Gap:** tabla `support_tickets(id, opened_by_user_id, kind, subject, body, status,
target_kind, target_id, ...)`.

---

## Flujo 2 · Administración de edificios (BLDG)

El edificio es la unidad de inventario. El administrador es contraparte y aliado: cuanta
más visibilidad le demos, más fácil mantener la relación y agregar edificios nuevos por
referencia.

### US-BLDG-001 · Aceptar invitación y registrar administración · `P0`

Como **administrador de un edificio en Coquimbo**
quiero **aceptar la invitación de Auramar y registrar los datos de mi administración**
para **acceder al panel de mis edificios**.

**Criterios de aceptación:**
- Recibo email con link de invitación (generado por staff — ver US-STAFF-004).
- Al hacer click, registro `users` (email, password) y completo
  `building_administrations` (nombre, RUT opcional, contacto).
- Al guardar se crea: `users`, `building_administrations`, `building_admin_memberships`
  con role `owner`.

**Datos tocados:** `users`, `building_administrations`, `building_admin_memberships`.

---

### US-BLDG-002 · Ver y editar mis edificios · `P0`

Como **administrador**
quiero **ver la lista de edificios bajo mi administración y editar sus datos básicos**
para **mantenerlos al día**.

**Criterios de aceptación:**
- Lista con: nombre, dirección, ciudad, cantidad de ascensores, status.
- Puedo editar: nombre, dirección, `residential_units`, `audience_estimate_daily`.
- No puedo editar: `status` (lo controla Auramar), `id`, `administration_id`,
  `daily_rate_clp` (no se expone al admin del edificio).

**Datos tocados:** `buildings`.

---

### US-BLDG-003 · Ver estado de las pantallas de mis edificios · `P0`

Como **administrador**
quiero **ver en tiempo real qué pantallas están online y cuándo fue la última actividad**
para **detectar y reportar problemas rápido**.

**Criterios de aceptación:**
- Por cada `buildings` muestro la lista de `players` con: `elevator_label`, `status`
  (online/offline), `last_seen_at`, `temperature_c`, `disk_pct`.
- Considero "online" si `last_seen_at > now() - 5min`.
- Si offline, muestro hace cuánto perdió contacto y botón "Reportar a Auramar"
  (ver US-BLDG-006).
- Refresh cada 30s.

**Datos tocados:** read-only sobre `players`, `player_heartbeats`.

---

### US-BLDG-004 · Subir publicidad gratuita propia · `P1`

Como **administrador**
quiero **subir contenido publicitario gratuito (eventos del edificio, comunicaciones a
copropietarios) para mostrarlo en mis pantallas**
para **comunicarme con los residentes**.

**Criterios de aceptación:**
- Mismo flujo de subida de asset que el comercio (US-COMM-003) pero con
  `owner_kind='building_administration'` y `owner_building_admin_id`.
- También pasa por moderación.
- Una vez aprobado, creo un `ad_orders` con `kind='building_free'`, `building_admin_id`,
  `start_date`, `end_date` (opcional), `runs_on_days_of_week` (opcional).
- Los `ad_order_buildings` se restringen server-side a edificios **bajo mi
  administración** (no puedo apuntar a edificios ajenos).
- Sin pago: `commerce_id=null`, `budget_total=null`.

**Datos tocados:** `assets`, `ad_orders`, `ad_order_buildings`, `ad_order_assets`.

---

### US-BLDG-005 · Ver reporte mensual de mis edificios · `P1`

Como **administrador**
quiero **ver un reporte mensual de qué se reprodujo en mis edificios (mío + comercial)**
para **transparencia con los copropietarios**.

**Criterios de aceptación:**
- Por edificio y mes: total de reproducciones, top 5 anunciantes (por nombre de
  comercio, sin montos), % de tiempo entre publicidad comercial vs propia.
- Exportable a PDF.
- **No** se exponen al admin: precios, datos de contacto del comercio ni montos
  facturados.

**Datos tocados:** read-only sobre `playback_events`, `assets`, `ad_orders`,
`commerces.name`, `buildings`.

---

### US-BLDG-006 · Reportar un problema a Auramar · `P1`

Como **administrador**
quiero **reportar un problema (pantalla apagada, contenido inadecuado, vandalismo, etc.)
desde el panel**
para **que Auramar lo resuelva sin tener que llamar**.

**Criterios de aceptación:**
- Botón "Reportar problema" en vistas de player o building.
- Categorías: pantalla apagada, contenido inadecuado, vandalismo, conectividad, otro.
- Crea un `support_tickets` con `target_kind` (player o building) y `target_id`
  precargados.
- Staff recibe notificación.

**Datos tocados:** `support_tickets` (gap del modelo, ver US-COMM-013).

---

## Flujo 3 · Personal de Auramar (STAFF)

Cuatro sub-personas dentro del staff. En el equipo chico del piloto, una misma persona
puede usar todas, pero los permisos se pueden granularizar después.

- **Sales / Account management** — onboarding y atención de comercios y edificios.
- **Operaciones técnicas** — provisioning, monitoreo, comandos remotos, decommission.
- **Moderación de contenido** — aprobar / rechazar assets.
- **Finance / Ops** — verificar pagos, gestionar planes, reporting global.

### Sales / Account management

#### US-STAFF-001 · Dashboard global de Auramar · `P0`

Como **staff**
quiero **ver un dashboard único con los KPIs operativos del negocio**
para **monitorear salud y rendimiento de un vistazo**.

**Criterios de aceptación:**
- KPIs:
  - `players online vs total` (gauge).
  - Reproducciones del día (counter).
  - Edificios `live` vs total.
  - MRR (suma de `plans.price_monthly` de suscripciones activas).
  - Campañas activas del día.
  - Tickets abiertos.
  - Assets pending moderation.
- Filtros por ciudad / región.
- Refresh automático cada 30s.

**Datos tocados:** queries agregadas casi sobre todo el modelo.

---

#### US-STAFF-002 · Buscar y atender un comercio específico · `P0`

Como **soporte de ventas**
quiero **buscar a un comercio por nombre, email o RUT y ver toda su actividad**
para **resolver dudas o problemas durante una llamada**.

**Criterios de aceptación:**
- Búsqueda global desde el header.
- Vista detalle del comercio: datos, miembros, campañas (activas / históricas),
  suscripción actual, pagos, assets (por status), tickets.
- Función "Actuar como" (impersonate) para ver el panel desde sus ojos.
- Toda impersonación queda registrada en `audit_log`.

**Datos tocados:** read-only sobre entidades del comercio + `audit_log` (gap).

---

#### US-STAFF-003 · Dar de alta un edificio nuevo · `P0`

Como **soporte / ops**
quiero **registrar un edificio nuevo cuando se firma el contrato con su administración**
para **dejarlo listo para recibir players**.

**Criterios de aceptación:**
- Formulario con: administración (selector con búsqueda o "crear nueva" inline), nombre,
  dirección, ciudad, región, cantidad de ascensores, `audience_estimate_daily`,
  `daily_rate_clp`, `contract_signed_at`.
- Status inicial = `prospect`. Cambia a `contracted` al cargar `contract_signed_at`,
  a `installing` cuando hay primer player provisionado, a `live` cuando el primer player
  reporta online.
- No aparece en el catálogo público hasta `live`.

**Datos tocados:** `buildings`, opcionalmente `building_administrations`.
**Gap:** `buildings.daily_rate_clp`.

---

#### US-STAFF-004 · Generar invitación para administrador de edificio · `P0`

Como **soporte**
quiero **crear una invitación con link único para que el administrador de un edificio
se registre**
para **darle acceso al panel sin pasos manuales**.

**Criterios de aceptación:**
- Selecciono o creo `building_administrations`, ingreso nombre y email del invitado.
- Genero token (UUID + expiración 7 días) y URL de aceptación.
- Puedo reenviar el link.
- Al aceptar, notificación a staff.

**Datos tocados:** tabla `invitations` (gap del modelo — ver US-COMM-002).

---

### Operaciones técnicas

#### US-STAFF-005 · Provisionar un player antes de instalación · `P0`

Como **técnico**
quiero **crear el registro de un player y generar su `provisioning_code` antes de
llevar el RPi4 al edificio**
para **que arranque y se autentique solo en su primer boot**.

**Criterios de aceptación:**
- Selecciono el `buildings` destino y completo: `elevator_label`, `hardware_version`,
  `screen_orientation`, `screen_resolution`, `timezone` (default `America/Santiago`).
- El sistema crea `players` con `status='provisioned'` y genera un `provisioning_code`
  que se muestra **una sola vez** (con botón de copy y opción de imprimir QR).
- Lo grabo junto al `player_id` en la SD del Pi físicamente.
- En el panel veo el player en estado "Esperando primer boot".

**Datos tocados:** `players` + el endpoint `POST /v1/auth/provision` del contrato API.

---

#### US-STAFF-006 · Monitorear salud de los players · `P0`

Como **técnico**
quiero **ver todos los players ordenados por riesgo de falla**
para **intervenir antes de que se caigan**.

**Criterios de aceptación:**
- Lista con filtros: `status`, ciudad, building, `software_version`.
- Indicadores de alerta:
  - Sin heartbeat hace > 5 min → **rojo**.
  - `temperature_c > 75` → amarillo.
  - `disk_pct > 90` → amarillo.
  - `software_version` desactualizada (lag > 2 versiones) → amarillo.
- Click en un player → detalle con últimos 100 heartbeats, schedule actual, asset
  distributions, comandos pendientes.

**Datos tocados:** read-only sobre `players`, `player_heartbeats`,
`asset_distributions`, `player_schedules`.

---

#### US-STAFF-007 · Enviar comandos remotos a un player · `P0`

Como **técnico**
quiero **disparar `resync_schedule`, `resync_distributions`, `restart_player`,
`wipe_cache` o `update_software` sobre un player específico**
para **resolver problemas sin desplazarme físicamente**.

**Criterios de aceptación:**
- Desde la vista de un player, botón por cada `kind` de comando del contrato API.
- Al confirmar, se encola en `player_commands`; viaja en el próximo heartbeat.
- Veo el historial de comandos enviados con su `result` (`ok`/`failed`/`skipped`) y
  latencia hasta ack.
- `update_software` me pide elegir versión disponible.

**Datos tocados:** tabla `player_commands` (gap — la API contrato ya la menciona pero no
fue agregada al data-model-v1 todavía).

---

#### US-STAFF-008 · Diagnosticar un player por SSH desde el panel · `P1`

Como **técnico**
quiero **abrir una sesión SSH al player desde el panel (via reverse tunnel)**
para **debug en vivo**.

**Criterios de aceptación:**
- En la vista del player, si `ssh_host` y `ssh_port` están seteados, hay botón
  "Abrir SSH".
- Opción A: terminal in-browser; opción B: copy del comando `ssh user@host -p port`.
- Sólo accesible para staff con role apropiado.
- Cada apertura genera entrada en `audit_log`.

**Datos tocados:** read-only sobre `players`, `audit_log` (gap).

---

#### US-STAFF-009 · Decommissionar un player · `P1`

Como **técnico**
quiero **dar de baja un player cuando se retira del edificio**
para **que no aparezca en monitoreo ni reciba schedule**.

**Criterios de aceptación:**
- Botón "Decommission" en la vista del player con confirmación.
- Cambia `players.status='decommissioned'`.
- A partir del próximo cron nocturno, este player se ignora al regenerar
  `player_schedules`.
- Aparece bajo "Inactivos" en el listado.

**Datos tocados:** `players.status`.

---

### Moderación

#### US-STAFF-010 · Revisar cola de assets pendientes · `P0`

Como **moderador**
quiero **ver los assets `pending` en orden de antigüedad y aprobar o rechazar cada uno**
para **mantener el SLA de moderación**.

**Criterios de aceptación:**
- Vista "Moderación" con cola ascendente por `created_at`.
- Click en un asset → preview del archivo (player inline) + datos: dueño (comercio o
  admin), media_type, duración, resolución, historial de uploads del dueño.
- Aprobar (un click) → `moderation_status='approved'`, registra `moderated_by_user_id`,
  `moderated_at=now()`.
- Rechazar requiere `moderation_notes` (texto libre o pick-list común: contenido
  inadecuado, baja calidad, especificaciones técnicas, propiedad intelectual).
- SLA visible: "Pendiente hace 2h 15m". Alerta si > 24h.

**Datos tocados:** `assets`.

---

#### US-STAFF-011 · Re-revisar versión corregida de un asset rechazado · `P2`

Como **moderador**
quiero **ver qué assets nuevos son re-uploads de versiones rechazadas previamente**
para **revisar con contexto y consistencia**.

**Criterios de aceptación:**
- Al subir un asset, el dueño puede marcar "Es una nueva versión de [asset rechazado]".
- En la vista de moderación veo esa relación + la nota del rechazo original.

**Datos tocados:** opcionalmente `assets.replaces_asset_id uuid` (gap).

---

### Finance / Ops

#### US-STAFF-012 · Verificar transferencias bancarias manuales · `P0`

Como **contabilidad**
quiero **ver los `payments` con `gateway='bank_transfer'` y `status='pending'` para
conciliar contra mi extracto bancario**
para **marcar las efectivamente recibidas**.

**Criterios de aceptación:**
- Lista filtrada por estado pendiente.
- Cada fila: comercio, monto, ad_order asociado, fecha de creación, días pendientes.
- Botón "Marcar como pagado" → `status='succeeded'`, `paid_at=now()`. Un job dispara el
  cambio del ad_order asociado a `scheduled`.
- Botón "Marcar como fallido" → `status='failed'`, `failure_reason`. El ad_order queda
  en `pending_payment`; staff puede contactar al comercio.

**Datos tocados:** `payments`, `ad_orders.status`.

---

#### US-STAFF-013 · Gestionar planes de suscripción · `P1`

Como **admin de plataforma**
quiero **crear, editar y desactivar planes (`plans`)**
para **adaptar la oferta comercial**.

**Criterios de aceptación:**
- ABM de `plans`: `code`, `name`, `price_monthly`, `currency`, `monthly_impressions_included`,
  `max_buildings_targeted`, `max_active_assets`, `description`, `is_active`.
- Al desactivar un plan, las suscripciones existentes con ese plan no se afectan; sólo
  se ocultan al ofrecerlos a nuevos comercios.

**Datos tocados:** `plans`.

---

#### US-STAFF-014 · Cerrar manualmente un período de suscripción · `P2`

Como **finance**
quiero **forzar la generación de la factura del período en curso de una suscripción**
para **manejar casos especiales (cliente que pidió cerrar antes, downgrade prorateado)**.

**Criterios de aceptación:**
- Vista de la suscripción → botón "Cerrar período ahora".
- Recalcula proración del período en curso.
- Genera el `payments` correspondiente.
- Avanza la suscripción al próximo período.

**Datos tocados:** `subscriptions`, `payments`.

**Notas:** Requiere lógica de proración no especificada en MVP. Si no se necesita para el
piloto, **diferir a v2**.

---

#### US-STAFF-015 · Reporte de rentabilidad por edificio · `P1`

Como **dirección / finance**
quiero **ver, por edificio, los ingresos vs costos (CAPEX amortizado + OPEX) y el margen**
para **evaluar rentabilidad unitaria y decidir expansión**.

**Criterios de aceptación:**
- Tabla por edificio: ingresos del mes (suma de `payments.amount` atribuibles a ese
  building vía `ad_order_buildings`), costo mensual (CAPEX/24 + OPEX cargado), margen
  bruto y % margen.
- ABM de costos por edificio: CAPEX una vez al instalar, OPEX mensual (red, mantenimiento,
  electricidad si aplica).
- Exportable a CSV.

**Datos tocados:** read-only sobre `payments`, `ad_orders`, `ad_order_buildings`.
**Gaps del modelo:** `buildings.capex_clp numeric(12,2)` y nueva tabla
`building_costs(building_id, month date, opex_clp numeric(12,2))`.

**Notas:** Es la story que **sustenta el objetivo 3** del proyecto. No es bloqueante para
piloto, pero conviene tenerla lista cuando se quiera dimensionar el parque de 10
edificios.

---

### Cross-cutting

#### US-STAFF-016 · Audit log de acciones sensibles · `P1`

Como **admin de plataforma**
quiero **un log de auditoría con timestamp y usuario de cada acción sensible**
para **investigar incidentes y cumplir compliance básico**.

**Criterios de aceptación:**
- Tabla `audit_log(id, user_id, action, target_kind, target_id, payload jsonb, created_at)`.
- Eventos registrados (lista inicial):
  - Impersonation (US-STAFF-002).
  - Cambio de `players.status` o decommission (US-STAFF-009).
  - Comandos remotos (US-STAFF-007).
  - Apertura de SSH (US-STAFF-008).
  - Aprobación / rechazo de assets (US-STAFF-010).
  - Verificación manual de pagos (US-STAFF-012).
  - Edición de planes (US-STAFF-013).
  - Cierre manual de período de suscripción (US-STAFF-014).
- Filtrable por user / action / target en el panel de admin.

**Datos tocados:** `audit_log` (gap del modelo).

---

## Resumen: gaps del modelo identificados

Estas son las modificaciones al `data-model-v1.md` que aparecieron al recorrer las
historias. **Conviene incorporarlas antes de empezar migrations** para evitar tener que
modificar tablas con datos.

| Gap | Origen | Severidad |
|---|---|---|
| `buildings.daily_rate_clp numeric(10,2)` | US-COMM-005, US-STAFF-003 | **Bloquea piloto** — sin pricing no hay compra. |
| `buildings.capex_clp numeric(12,2)` + `building_costs(building_id, month, opex_clp)` | US-STAFF-015 | Importante para objetivo 3, no bloquea piloto. |
| Tabla `invitations(token, kind, target_*, expires_at, accepted_at)` | US-COMM-002, US-STAFF-004 | Sí, **bloquea piloto** (se necesita para onboardear admins de edificio). |
| Tabla `support_tickets(...)` | US-COMM-013, US-BLDG-006 | Conveniente; puede empezar con un campo libre y un email. |
| Tabla `player_commands(...)` | US-STAFF-007 + API contract | **Bloquea ejecución de comandos**. |
| Tabla `audit_log(...)` | US-STAFF-016 + transversal | Recomendado desde el día 1. |
| `users.notification_preferences jsonb` | US-COMM-012 | Diferible; sin esto se manda todo o nada. |
| `assets.replaces_asset_id uuid` | US-STAFF-011 | Diferible; opcional. |

## Priorización sugerida para el piloto (objetivo 2)

**Imprescindibles para llevar a 1 edificio:** US-COMM-001, 003, 004, 005, 006, 008; US-BLDG-001, 002, 003, 004; US-STAFF-001, 003, 004, 005, 006, 007, 010, 012, 016.

**Pueden esperar:** suscripciones (US-COMM-007/010), reportes formales (US-COMM-011,
US-BLDG-005), reembolsos (US-COMM-013), notificaciones (US-COMM-012), gestión de planes
(US-STAFF-013).

**Diferibles a v2:** US-COMM-013 (reembolso parcial), US-STAFF-011, US-STAFF-014
(proración manual).

## Próximos pasos

1. **Decidir los gaps del modelo y actualizar `data-model-v1.md`** (especialmente
   `buildings.daily_rate_clp` e `invitations`, que son bloqueantes).
2. Bajar las stories `P0` a tickets concretos en el tracker que terminemos usando
   (Linear, Asana, GitHub Projects).
3. Para cada story, definir wireframes mínimos antes de codear (no hace falta diseño
   pulido para el piloto — bocetos alcanzan).
4. Primera milestone: "Comercio mock puede crear cuenta, subir asset, comprar campaña de
   1 día en 1 edificio mock, y verla rotando en un player real" → cierra US-COMM-001/003/004/005/006/008
   + el contrato API entero.
