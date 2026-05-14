# Mockups de pantallas · v1

Wireframes ASCII de las pantallas necesarias para implementar el MVP del proyecto Auramar.
El objetivo de este documento es que **un implementador pueda traducir cada mockup
directamente a Figma o a código** sin tener que volver a discutir layout o componentes con
producto.

Cubre las pantallas que cierran las **stories P0** de `user-stories-v1.md`. Pantallas P1 y
P2 se marcan al final como "fuera del scope de este doc".

## Convenciones

- **Notación ASCII**: cada pantalla está dentro de un bloque ` ``` ` para preservar
  espacios. Cajas con `┌─┐│└─┘├┤┬┴┼`, separadores con `│` y `─`.
- **Elementos UI**:
  - `[ Texto ]` → botón.
  - `[ Texto ]*` → botón primario (call to action).
  - `( ◯ )` / `( ● )` → radio button (off/on).
  - `[ ]` / `[✓]` → checkbox.
  - `▼` → dropdown.
  - `🔔 3` → badge / contador.
  - `▌` → ítem seleccionado en sidebar/tab.
  - `…` → contenido truncado o continuación.
  - `<placeholder>` → texto explicativo, no es contenido real.
- **Anchos**: pantallas de desktop diseñadas a ~80-100 columnas. Mobile no se muestra
  aparte pero al final hay notas de responsive.
- **Cada pantalla incluye**: ID estable, story que la origina, mockup, anotaciones de
  componentes, datos / endpoints que consume.
- **Estados**: cada pantalla tiene comportamiento default. Los estados loading / empty /
  error se documentan al final del doc en una sección compartida.

---

## App Comercio

Aplicación que usan los comercios (restaurantes, gimnasios, retail) para subir
creatividades, comprar campañas y ver reportes.

### Estructura general de navegación

```
┌──────────────────────────────────────────────────────────────────────────────────┐
│ ◯ Auramar                                                  🔔 3   ricardo@x ▼   │
├──────────────────┬───────────────────────────────────────────────────────────────┤
│  ▌ Campañas     │                                                                │
│    Creatividades │                  MAIN CONTENT                                 │
│    Suscripción  │                                                                │
│    Facturación   │                                                                │
│    Equipo        │                                                                │
│    Configuración │                                                                │
│                  │                                                                │
└──────────────────┴───────────────────────────────────────────────────────────────┘
```

Top bar: logo + búsqueda contextual (oculta en MVP) + notificaciones + menú usuario.
Sidebar izquierda: navegación principal con 6 items.

---

### SCR-COMM-001 · Login

**Story:** `US-COMM-001`. **Endpoints:** `POST /api/auth/login`.

```
                ┌──────────────────────────────────────────┐
                │                                          │
                │              ◯ Auramar                   │
                │                                          │
                │           Ingresar a tu cuenta           │
                │                                          │
                │  Email                                   │
                │  ┌────────────────────────────────────┐  │
                │  │                                    │  │
                │  └────────────────────────────────────┘  │
                │                                          │
                │  Contraseña                              │
                │  ┌────────────────────────────────────┐  │
                │  │                              ◯     │  │
                │  └────────────────────────────────────┘  │
                │                                          │
                │  [ ] Recordarme        ¿Olvidé mi pwd?   │
                │                                          │
                │  [        Ingresar                    ]* │
                │                                          │
                │  ────────────────────────────────────    │
                │                                          │
                │  ¿No tenés cuenta? [ Crear una ahora ]   │
                │                                          │
                └──────────────────────────────────────────┘
```

**Notas:**
- Validación cliente: email con formato válido y password no vacía.
- Errores 401 muestran "Email o contraseña incorrectos" sin distinguir cuál falló (anti
  enumeración).
- "¿Olvidé mi pwd?" → SCR-COMM-002 (no incluido en este doc — flujo standard).
- Acceso por keyboard: Enter en password = submit.

---

### SCR-COMM-003 · Signup

**Story:** `US-COMM-001`. **Endpoints:** `POST /api/auth/signup`, después `POST /api/email-verifications/send`.

```
                ┌──────────────────────────────────────────┐
                │              ◯ Auramar                   │
                │                                          │
                │           Crear tu cuenta                │
                │                                          │
                │  Nombre y apellido                       │
                │  ┌────────────────────────────────────┐  │
                │  │                                    │  │
                │  └────────────────────────────────────┘  │
                │                                          │
                │  Email                                   │
                │  ┌────────────────────────────────────┐  │
                │  │                                    │  │
                │  └────────────────────────────────────┘  │
                │                                          │
                │  Contraseña (mínimo 10 caracteres)       │
                │  ┌────────────────────────────────────┐  │
                │  │                              ◯     │  │
                │  └────────────────────────────────────┘  │
                │  ▒▒▒▒▒▒▒░░░░░ Fortaleza: media           │
                │                                          │
                │  [ ] Acepto los términos y condiciones   │
                │                                          │
                │  [       Crear cuenta                 ]* │
                │                                          │
                │  ¿Ya tenés cuenta? [ Ingresar ]          │
                └──────────────────────────────────────────┘
```

**Notas:**
- Validación de fortaleza de password en cliente con indicador visual.
- Email único — el server responde 409 si ya existe; el cliente muestra "Este email ya
  está registrado, [Iniciar sesión]".
- Al crear, redirige a un placeholder "Te enviamos un email a verificar..." con botón
  "Reenviar".

---

### SCR-COMM-004 · Completar perfil del comercio (onboarding)

**Story:** `US-COMM-001` (segunda parte). Se muestra una sola vez tras verificar email.
**Endpoints:** `POST /api/commerces` + `POST /api/commerce-memberships`.

```
┌──────────────────────────────────────────────────────────────────────────────────┐
│  Casi listo                                          Paso 1 de 1                 │
│                                                                                  │
│  Contanos de tu comercio                                                         │
│  Lo usamos para personalizar tu cuenta y procesar pagos.                         │
│                                                                                  │
│  Nombre del comercio (o razón social) *                                          │
│  ┌────────────────────────────────────────────────────────────────────────────┐  │
│  │ Ej: Pizzería Don Pepe                                                      │  │
│  └────────────────────────────────────────────────────────────────────────────┘  │
│                                                                                  │
│  Categoría *                       RUT (opcional)                                │
│  ┌──────────────────────────────┐  ┌──────────────────────────────────────────┐  │
│  │ Restaurante           ▼      │  │ 12.345.678-9                             │  │
│  └──────────────────────────────┘  └──────────────────────────────────────────┘  │
│                                                                                  │
│  Email de contacto *                Teléfono                                     │
│  ┌──────────────────────────────┐  ┌──────────────────────────────────────────┐  │
│  │ contacto@                    │  │ +56 9                                    │  │
│  └──────────────────────────────┘  └──────────────────────────────────────────┘  │
│                                                                                  │
│  Ciudad *                          Dirección de facturación                      │
│  ┌──────────────────────────────┐  ┌──────────────────────────────────────────┐  │
│  │ Coquimbo              ▼      │  │                                          │  │
│  └──────────────────────────────┘  └──────────────────────────────────────────┘  │
│                                                                                  │
│                                              [ Cancelar ]  [ Finalizar ]*       │
└──────────────────────────────────────────────────────────────────────────────────┘
```

**Notas:**
- Categorías en dropdown: Restaurante, Gimnasio, Retail, Salud, Otro.
- Ciudad: por ahora sólo "Coquimbo" disponible (default). El field queda preparado para
  expansión.
- Al finalizar: redirige a SCR-COMM-005 (dashboard) con un toast "Bienvenido, <nombre del
  comercio>!".

---

### SCR-COMM-005 · Dashboard / Mis campañas

**Story:** `US-COMM-008`. **Endpoints:** `GET /api/commerces/{id}/ad-orders?status=...`.

```
┌──────────────────┬───────────────────────────────────────────────────────────────┐
│ ▌ Campañas      │  Campañas                                  [ + Nueva campaña ]*│
│   Creatividades  │                                                                │
│   Suscripción    │  Activas (2)  ·  Programadas (1)  ·  Históricas  ·  Borradores │
│   Facturación    │  ────────────────────────────────────────────────────────────  │
│   Equipo         │                                                                │
│   Configuración  │  ┌──────────────────────────────────────────────────────────┐  │
│                  │  │ ● Promo Verano 2026                              ACTIVA  │  │
│                  │  │   3 edificios · 1 asset · 15 → 22 May                    │  │
│                  │  │   Reproducciones hoy: 142   ·   Total: 1.205             │  │
│                  │  │                                            [ Ver detalle ]│  │
│                  │  └──────────────────────────────────────────────────────────┘  │
│                  │                                                                │
│                  │  ┌──────────────────────────────────────────────────────────┐  │
│                  │  │ ● Día de la Madre                                ACTIVA  │  │
│                  │  │   5 edificios · 2 assets · 11 May (sólo hoy)             │  │
│                  │  │   Reproducciones hoy: 87                                 │  │
│                  │  │                                            [ Ver detalle ]│  │
│                  │  └──────────────────────────────────────────────────────────┘  │
│                  │                                                                │
│                  │  ┌──────────────────────────────────────────────────────────┐  │
│                  │  │ ○ Día del Padre                              PROGRAMADA │  │
│                  │  │   3 edificios · 1 asset · 15 Jun                         │  │
│                  │  │                                            [ Ver detalle ]│  │
│                  │  └──────────────────────────────────────────────────────────┘  │
└──────────────────┴───────────────────────────────────────────────────────────────┘
```

**Notas:**
- Tabs filtran por status de `ad_orders` (active / scheduled / ended,cancelled,paused /
  draft).
- Indicador `●` verde si activa, `○` gris si programada.
- Card es clickeable entero o por su botón "Ver detalle" → SCR-COMM-013.
- Empty state si no hay ninguna campaña: ilustración + "Todavía no creaste ninguna campaña" + CTA.

---

### SCR-COMM-006 · Mis creatividades

**Story:** `US-COMM-003`, `US-COMM-004`. **Endpoints:** `GET /api/commerces/{id}/assets`.

```
┌──────────────────┬───────────────────────────────────────────────────────────────┐
│   Campañas       │  Creatividades                            [ + Subir creativa ]*│
│ ▌ Creatividades │                                                                │
│   …              │  Aprobadas (5)  ·  Pendientes (1)  ·  Rechazadas (1)  ·  Todas│
│                  │  ────────────────────────────────────────────────────────────  │
│                  │                                                                │
│                  │  ┌────────────┐ ┌────────────┐ ┌────────────┐ ┌────────────┐  │
│                  │  │            │ │            │ │            │ │            │  │
│                  │  │  [ video ] │ │  [ image ] │ │  [ image ] │ │  [ video ] │  │
│                  │  │   15s      │ │   10s      │ │   10s      │ │   30s      │  │
│                  │  │            │ │            │ │            │ │            │  │
│                  │  │ Promo Vera │ │ Día Madre  │ │ 2x1 sushi  │ │ Brand v2   │  │
│                  │  │ ✓ Aprobada │ │ ✓ Aprobada │ │ ⏳ Pendien.│ │ ✗ Rechazada│  │
│                  │  └────────────┘ └────────────┘ └────────────┘ └────────────┘  │
│                  │                                                                │
│                  │  ┌────────────┐ ┌────────────┐ ┌────────────┐                  │
│                  │  │ [ image ]  │ │ [ image ]  │ │ [ video ]  │                  │
│                  │  │   …        │ │   …        │ │   …        │                  │
│                  │  └────────────┘ └────────────┘ └────────────┘                  │
└──────────────────┴───────────────────────────────────────────────────────────────┘
```

**Notas:**
- Grid de cards con thumbnail (primer frame del video o la imagen).
- Badges: `✓ Aprobada` verde, `⏳ Pendiente` amarillo, `✗ Rechazada` rojo.
- Click en card → drawer lateral con preview en grande + datos (resolución, duración,
  tamaño, campañas que la usan).
- Para rechazada, drawer muestra `moderation_notes` y CTA "Subir versión corregida".

---

### SCR-COMM-007 · Subir creativa

**Story:** `US-COMM-003`. **Endpoints:** `POST /api/assets` (multipart).

```
┌──────────────────────────────────────────────────────────────────────────────────┐
│  Subir creativa                                                       [Cerrar]   │
│                                                                                  │
│  ┌──────────────────────────────────────────────────────────────────────────┐    │
│  │                                                                          │    │
│  │                        📁                                                │    │
│  │                                                                          │    │
│  │            Arrastrá un archivo o hacé click para elegirlo                │    │
│  │                                                                          │    │
│  │            MP4, PNG, JPG o GIF · máximo 50 MB                            │    │
│  │            Resolución: 1080×1920 a 3840×2160 · Vertical preferida        │    │
│  │            Duración: 5 a 30 segundos                                     │    │
│  │                                                                          │    │
│  └──────────────────────────────────────────────────────────────────────────┘    │
│                                                                                  │
│  Nombre de la creativa *                                                         │
│  ┌────────────────────────────────────────────────────────────────────────────┐  │
│  │ Ej: Promo Verano - video 15s                                               │  │
│  └────────────────────────────────────────────────────────────────────────────┘  │
│                                                                                  │
│  ┌─ Si es imagen: ──────────────────────────────────────────────────────────┐    │
│  │ Duración en pantalla *  ┌──────┐                                         │    │
│  │                         │ 10 s │                                         │    │
│  │                         └──────┘                                         │    │
│  └──────────────────────────────────────────────────────────────────────────┘    │
│                                                                                  │
│  ⓘ Tu creativa será revisada por nuestro equipo. Te avisamos cuando esté         │
│     aprobada (habitualmente en menos de 24 horas).                               │
│                                                                                  │
│                                              [ Cancelar ]  [ Subir creativa ]*  │
└──────────────────────────────────────────────────────────────────────────────────┘
```

**Notas:**
- Validación cliente al elegir archivo: tipo, tamaño, dimensiones, duración (para video se
  lee con `<video>` o ffprobe-wasm).
- Si validación falla, muestra error inline en el dropzone con sugerencia concreta.
- Sub-form "Duración en pantalla" sólo aparece si el archivo es imagen.
- Al subir, progress bar y al completar redirige a SCR-COMM-006 con toast "Creativa
  enviada a moderación".

---

### SCR-COMM-008 · Nueva campaña · Paso 1: Días

**Story:** `US-COMM-005`. Wizard de 4 pasos.

```
┌──────────────────────────────────────────────────────────────────────────────────┐
│  Nueva campaña                                                        [Cerrar]   │
├──────────────────────────────────────────────────────────────────────────────────┤
│  ●━━━━━○─────○─────○                                                             │
│  Días   Edif. Asset Pago                                                         │
├──────────────────────────────────────────────────────────────────────────────────┤
│                                                                                  │
│  ¿Cuándo querés que se muestre?                                                  │
│  Hacé click en los días del calendario. Mínimo 1 día.                            │
│                                                                                  │
│         Mayo 2026               Junio 2026                                       │
│   L  M  M  J  V  S  D     L  M  M  J  V  S  D                                   │
│            1  2  3  4     1  2  3  4  5  6  7                                   │
│   5  6  7  8  9 10 11     8  9 10 11 12 13 14                                   │
│  12 13 14 [15][16][17]   15 16 17 18 19 20 21                                   │
│  18 19 20 21 [22] 23 24  22 23 24 25 26 27 28                                   │
│  25 26 27 28 29 30 31    29 30                                                  │
│                                                                                  │
│  ────────────────────────────────────────────────────────────────                │
│                                                                                  │
│  Días seleccionados: 4                                                           │
│  · Viernes 15 mayo · Sábado 16 mayo · Domingo 17 mayo · Viernes 22 mayo          │
│                                                                                  │
│  ⓘ Detectamos que tus días no son consecutivos. Vamos a crear 2 campañas:        │
│     (1) 15–17 mayo y (2) 22 mayo. Te cobramos un único total al final.           │
│                                                                                  │
│                                              [ Cancelar ]  [ Siguiente → ]*     │
└──────────────────────────────────────────────────────────────────────────────────┘
```

**Notas:**
- Días pasados deshabilitados (gris).
- Días seleccionados marcados con `[ ]` (en UI real: fondo de color de marca).
- El cliente detecta si los días son no contiguos y muestra advertencia inline sobre el
  split en múltiples `ad_orders` (la implementación recomendada del modelo de datos).
- Botón "Siguiente" deshabilitado hasta tener ≥1 día.

---

### SCR-COMM-009 · Nueva campaña · Paso 2: Edificios

**Story:** `US-COMM-005`. **Endpoints:** `GET /api/buildings?city=...&status=live`.

```
┌──────────────────────────────────────────────────────────────────────────────────┐
│  Nueva campaña                                                        [Cerrar]   │
├──────────────────────────────────────────────────────────────────────────────────┤
│  ●━━━━━●━━━━━○─────○                                                             │
│  Días   Edif. Asset Pago                                                         │
├──────────────────────────────────────────────────────────────────────────────────┤
│                                                                                  │
│  ¿Dónde querés que se muestre?                                                   │
│  Elegí los edificios. Los días los pagás por edificio.                           │
│                                                                                  │
│  Buscar:                            Filtros: [ Coquimbo ▼ ] [ Cualquier zona ▼ ] │
│  ┌────────────────────────────────────┐                                          │
│  │ 🔍                                 │                                          │
│  └────────────────────────────────────┘                                          │
│                                                                                  │
│  ┌──────────────────────────────────────────────────────────────────────────┐    │
│  │ [✓] Edificio Las Camelias           Coquimbo · 80 deptos · ~400 pers/día │    │
│  │     2 ascensores · $1.200 CLP/día                                        │    │
│  ├──────────────────────────────────────────────────────────────────────────┤    │
│  │ [✓] Edificio Mirador del Sol        Coquimbo · 120 deptos · ~520 pers/día│    │
│  │     3 ascensores · $1.500 CLP/día                                        │    │
│  ├──────────────────────────────────────────────────────────────────────────┤    │
│  │ [ ] Torre Las Brisas                La Serena · 60 deptos · ~280 pers/día│    │
│  │     1 ascensor · $900 CLP/día                                            │    │
│  ├──────────────────────────────────────────────────────────────────────────┤    │
│  │ [ ] Edificio Vista Mar              Coquimbo · 90 deptos · ~360 pers/día │    │
│  │     2 ascensores · $1.300 CLP/día                                        │    │
│  └──────────────────────────────────────────────────────────────────────────┘    │
│                                                                                  │
│  ────────────────────────────────────────────────────────────────                │
│  Resumen:  4 días × 2 edificios = $10.800 CLP (subtotal)                         │
│                                                                                  │
│                                          [ ← Volver ]   [ Siguiente → ]*        │
└──────────────────────────────────────────────────────────────────────────────────┘
```

**Notas:**
- Cada edificio muestra: ciudad, unidades residenciales, `audience_estimate_daily`,
  número de ascensores (informativo) y `daily_rate_clp`.
- Subtotal en footer se actualiza en vivo según selección × días del paso 1.
- Botón "Siguiente" deshabilitado hasta seleccionar ≥1 edificio.

---

### SCR-COMM-010 · Nueva campaña · Paso 3: Creativas

**Story:** `US-COMM-005`. **Endpoints:** `GET /api/commerces/{id}/assets?status=approved`.

```
┌──────────────────────────────────────────────────────────────────────────────────┐
│  Nueva campaña                                                        [Cerrar]   │
├──────────────────────────────────────────────────────────────────────────────────┤
│  ●━━━━━●━━━━━●━━━━━○                                                             │
│  Días   Edif. Asset Pago                                                         │
├──────────────────────────────────────────────────────────────────────────────────┤
│                                                                                  │
│  ¿Qué querés mostrar?                                                            │
│  Podés elegir entre 1 y 5 creativas aprobadas. Si elegís varias, rotan.          │
│                                                                                  │
│  ┌───────────────┐ ┌───────────────┐ ┌───────────────┐ ┌───────────────┐         │
│  │ [✓]           │ │ [✓]           │ │ [ ]           │ │ [ ]           │         │
│  │ [thumbnail]   │ │ [thumbnail]   │ │ [thumbnail]   │ │ [thumbnail]   │         │
│  │ Promo Verano  │ │ 2x1 sushi     │ │ Logo brand    │ │ Servicio del…│         │
│  │ video · 15s   │ │ image · 10s   │ │ video · 30s   │ │ image · 10s   │         │
│  │ Peso: [1.0]   │ │ Peso: [2.0]   │ │               │ │               │         │
│  └───────────────┘ └───────────────┘ └───────────────┘ └───────────────┘         │
│                                                                                  │
│  ⓘ ¿Cómo funciona el peso? Una creativa con peso 2 aparece el doble de seguido   │
│     que una con peso 1. Si dejás todos en 1, rotan parejo.                       │
│                                                                                  │
│  [ + Subir nueva creativa ]                                                      │
│                                                                                  │
│                                          [ ← Volver ]   [ Siguiente → ]*        │
└──────────────────────────────────────────────────────────────────────────────────┘
```

**Notas:**
- Sólo se muestran assets con `moderation_status='approved'`. Si no hay assets aprobados:
  empty state con CTA grande "Subí tu primera creativa" → modal de SCR-COMM-007 inline.
- Peso default 1.0; el input es numérico chico que aparece cuando el checkbox está marcado.
- Botón "Siguiente" requiere ≥1 asset.

---

### SCR-COMM-011 · Nueva campaña · Paso 4: Confirmación y pago

**Story:** `US-COMM-005`, `US-COMM-006`. **Endpoints:** `POST /api/ad-orders`, `POST /api/payments`.

```
┌──────────────────────────────────────────────────────────────────────────────────┐
│  Nueva campaña                                                        [Cerrar]   │
├──────────────────────────────────────────────────────────────────────────────────┤
│  ●━━━━━●━━━━━●━━━━━●                                                             │
│  Días   Edif. Asset Pago                                                         │
├──────────────────────────────────────────────────────────────────────────────────┤
│                                                                                  │
│  Confirmá los detalles                                                           │
│                                                                                  │
│  Nombre de la campaña (interno, lo ves vos):                                     │
│  ┌────────────────────────────────────────────────────────────────────────────┐  │
│  │ Promo Verano - mayo                                                        │  │
│  └────────────────────────────────────────────────────────────────────────────┘  │
│                                                                                  │
│  Resumen:                                                                        │
│  · 4 días  (vie 15 · sáb 16 · dom 17 · vie 22 mayo)                              │
│  · 2 edificios  (Las Camelias · Mirador del Sol)                                 │
│  · 2 creativas  (Promo Verano video · 2x1 sushi imagen)                          │
│                                                                                  │
│  Cálculo:                                                                        │
│  Las Camelias    4 días × $1.200 CLP   =  $4.800                                 │
│  Mirador del Sol 4 días × $1.500 CLP   =  $6.000                                 │
│                                          ─────────                               │
│  Total a pagar                            $10.800 CLP                            │
│                                                                                  │
│  ────────────────────────────────────────────────────────────────────────────    │
│  Método de pago                                                                  │
│                                                                                  │
│  ( ● ) Tarjeta de crédito / débito                                               │
│  ( ◯ ) Transferencia bancaria                                                    │
│        Recibís los datos por email. Tu campaña queda pendiente hasta confirmar.  │
│                                                                                  │
│  ┌──────────────────────────────── (formulario Stripe/Transbank embebido) ────┐  │
│  │ Tarjeta:  ┌──────────────────────────────────────────────────────────────┐ │  │
│  │           │ 1234 5678 ...                                                │ │  │
│  │           └──────────────────────────────────────────────────────────────┘ │  │
│  │ Vence: [MM/YY]    CVC: [   ]    Titular: [____________________________]   │  │
│  └────────────────────────────────────────────────────────────────────────────┘  │
│                                                                                  │
│                                       [ ← Volver ]   [ Pagar y publicar ]*     │
└──────────────────────────────────────────────────────────────────────────────────┘
```

**Notas:**
- Cálculo desglosado por edificio.
- Si la campaña arranca en el futuro, agrega línea "Tu campaña se activa el viernes 15 a
  las 00:00 hora local de cada edificio."
- Botón "Pagar y publicar" deshabilitado hasta tener método de pago válido.
- Al confirmar: redirect a SCR-COMM-013 (detalle) con toast "Campaña creada".
- Si el comercio elige transferencia, redirect al detalle con badge "Pendiente de pago"
  y datos de la cuenta bancaria.

---

### SCR-COMM-013 · Detalle de campaña

**Story:** `US-COMM-008`, `US-COMM-009`. **Endpoints:** `GET /api/ad-orders/{id}`, `GET /api/ad-orders/{id}/playback-stats`.

```
┌──────────────────────────────────────────────────────────────────────────────────┐
│  ← Campañas /  Promo Verano - mayo                                               │
│                                                                                  │
│  ● ACTIVA   ·   Del 15 al 17 may + 22 may   ·   2 edificios   [ Pausar ] [ ⋮ ]   │
│                                                                                  │
│  ─────────────────────────────────────────────────────────────────────────────   │
│                                                                                  │
│  Reproducciones por día                                                          │
│  ┌──────────────────────────────────────────────────────────────────────────┐    │
│  │ 200 │           ▒                                                        │    │
│  │ 150 │      ▒    ▒    ▒                                                   │    │
│  │ 100 │      ▒    ▒    ▒                                                   │    │
│  │  50 │      ▒    ▒    ▒    ░                                              │    │
│  │   0 └──────────────────────────────────────────────────────────────────  │    │
│  │       Vie  Sáb  Dom  Vie                                                 │    │
│  │       15   16   17   22                                                  │    │
│  └──────────────────────────────────────────────────────────────────────────┘    │
│                                                                                  │
│  Resumen                                                                         │
│  Reproducciones totales:        1.205                                            │
│  Días activos:                  3 de 4                                           │
│  Última reproducción:           hace 4 min  (Las Camelias)                       │
│                                                                                  │
│  ──────────────────────────────────────────────────────────────────────────────  │
│  Top edificios                          Por creativa                             │
│                                                                                  │
│  Las Camelias       720 (60%)           Promo Verano video    810 (67%)          │
│  Mirador del Sol    485 (40%)           2x1 sushi imagen      395 (33%)          │
│                                                                                  │
│  ──────────────────────────────────────────────────────────────────────────────  │
│  Detalles                                                                        │
│  Pago:        $10.800 CLP · Tarjeta · Stripe · Pagada el 14 may                  │
│  Creada por:  ricardo@pizzapepe.cl                                               │
│  ID:          ord_01J7…                              [ Ver factura ]             │
└──────────────────────────────────────────────────────────────────────────────────┘
```

**Notas:**
- Botón "Pausar" cambia el status y dispara `resync_schedule` a los players afectados.
  Confirm dialog antes de pausar.
- Menú `⋮`: Duplicar, Cancelar, Reportar problema.
- "Última reproducción" se refresca cada 30 s.
- Vista de gráfico simplificada: barras por día.

---

## App Edificio

Aplicación que usan los administradores de edificios para ver el estado de las pantallas,
subir publicidad gratuita propia y reportar problemas.

### SCR-BLDG-001 · Aceptar invitación

**Story:** `US-BLDG-001`. **Endpoints:** `GET /api/invitations/{token}`, `POST /api/invitations/{token}/accept`.

```
                ┌──────────────────────────────────────────┐
                │              ◯ Auramar                   │
                │                                          │
                │   Te invitaron como administrador        │
                │                                          │
                │   👤 Carlos Soto, equipo de Auramar      │
                │      te invitó a administrar:            │
                │                                          │
                │   ┌────────────────────────────────────┐ │
                │   │ Administración Edificios Camelias  │ │
                │   │ (3 edificios bajo gestión)         │ │
                │   └────────────────────────────────────┘ │
                │                                          │
                │   Esta invitación vence en 6 días.       │
                │                                          │
                │   Para empezar, creá tu cuenta:          │
                │                                          │
                │   Nombre y apellido                      │
                │   ┌──────────────────────────────────┐   │
                │   │                                  │   │
                │   └──────────────────────────────────┘   │
                │                                          │
                │   Email (no editable)                    │
                │   ┌──────────────────────────────────┐   │
                │   │ admin@camelias.cl     🔒         │   │
                │   └──────────────────────────────────┘   │
                │                                          │
                │   Contraseña                             │
                │   ┌──────────────────────────────────┐   │
                │   │                              ◯   │   │
                │   └──────────────────────────────────┘   │
                │                                          │
                │   [ ] Acepto términos y condiciones      │
                │                                          │
                │   [   Aceptar invitación              ]* │
                │                                          │
                └──────────────────────────────────────────┘
```

**Notas:**
- El email viene precargado del `invitations.email` y no se puede editar — protege contra
  ataques de phishing.
- Si el token ya fue usado o expiró, muestra mensaje claro y un CTA "Solicitar nueva
  invitación" que abre un mailto a soporte.

---

### SCR-BLDG-002 · Dashboard del administrador

**Story:** `US-BLDG-002`, `US-BLDG-003`. **Endpoints:** `GET /api/building-administrations/{id}/buildings`.

```
┌──────────────────┬───────────────────────────────────────────────────────────────┐
│ ▌ Edificios     │  Mis edificios                                                 │
│   Mi contenido   │                                                                │
│   Reportes       │  ┌──────────────────────────────────────────────────────────┐  │
│   Tickets        │  │ Edificio Las Camelias              Coquimbo · 80 deptos  │  │
│                  │  │                                                          │  │
│                  │  │  Pantallas (2)                                           │  │
│                  │  │  ●  Ascensor A      Online       Última señal hace 12s   │  │
│                  │  │  ●  Ascensor B      Online       Última señal hace 18s   │  │
│                  │  │                                                          │  │
│                  │  │                                          [ Ver detalle ] │  │
│                  │  └──────────────────────────────────────────────────────────┘  │
│                  │                                                                │
│                  │  ┌──────────────────────────────────────────────────────────┐  │
│                  │  │ Edificio Mirador del Sol           Coquimbo · 120 deptos │  │
│                  │  │                                                          │  │
│                  │  │  Pantallas (3)                                           │  │
│                  │  │  ●  Ascensor Norte  Online       Última señal hace 8s    │  │
│                  │  │  ●  Ascensor Sur    Online       Última señal hace 23s   │  │
│                  │  │  ⚠  Ascensor Este   Offline      Última señal hace 2h    │  │
│                  │  │     [ Reportar a Auramar ]                               │  │
│                  │  │                                                          │  │
│                  │  │                                          [ Ver detalle ] │  │
│                  │  └──────────────────────────────────────────────────────────┘  │
└──────────────────┴───────────────────────────────────────────────────────────────┘
```

**Notas:**
- Cards por edificio con lista resumen de players y su estado.
- Indicador online: `●` verde si `last_seen_at > now() - 5min`, `⚠` amarillo si entre 5min
  y 1h, `✗` rojo si > 1h.
- Botón inline "Reportar a Auramar" se muestra cuando hay players offline.
- Refresh automático cada 30s.

---

### SCR-BLDG-003 · Detalle del edificio

**Story:** `US-BLDG-002`, `US-BLDG-003`. **Endpoints:** `GET /api/buildings/{id}`,
`GET /api/buildings/{id}/players`.

```
┌──────────────────────────────────────────────────────────────────────────────────┐
│  ← Mis edificios / Edificio Las Camelias                                         │
│                                                                                  │
│  Datos del edificio                                                              │
│                                                                                  │
│  Nombre              ┌──────────────────────────────────────────────────────┐    │
│                      │ Edificio Las Camelias                                │    │
│                      └──────────────────────────────────────────────────────┘    │
│  Dirección           ┌──────────────────────────────────────────────────────┐    │
│                      │ Av. del Mar 1500, Coquimbo                           │    │
│                      └──────────────────────────────────────────────────────┘    │
│  Unidades resid.     ┌──────┐    Audiencia estimada/día  ┌──────┐               │
│                      │ 80   │                            │ 400  │               │
│                      └──────┘                            └──────┘               │
│                                                                                  │
│                                                              [ Guardar cambios ]* │
│                                                                                  │
│  ────────────────────────────────────────────────────────────────────────────    │
│  Pantallas instaladas                                                            │
│                                                                                  │
│  ┌──────────────────────────────────────────────────────────────────────────┐    │
│  │ ●  Ascensor A                                              [ Ver detalle ]│    │
│  │    Estado: Online      Última señal: hace 12 segundos                    │    │
│  │    Temperatura: 48°C   Disco: 32%   Versión: 0.1.0                       │    │
│  └──────────────────────────────────────────────────────────────────────────┘    │
│  ┌──────────────────────────────────────────────────────────────────────────┐    │
│  │ ●  Ascensor B                                              [ Ver detalle ]│    │
│  │    Estado: Online      Última señal: hace 18 segundos                    │    │
│  │    Temperatura: 51°C   Disco: 29%   Versión: 0.1.0                       │    │
│  └──────────────────────────────────────────────────────────────────────────┘    │
│                                                                                  │
│  ────────────────────────────────────────────────────────────────────────────    │
│                                                            [ Reportar problema ] │
└──────────────────────────────────────────────────────────────────────────────────┘
```

**Notas:**
- Campos editables: nombre, dirección, unidades, audiencia diaria.
- Campos NO editables (read-only desde la vista del building admin): status, daily_rate_clp.
- "Ver detalle" de player muestra histograma de heartbeats últimos 7 días (sin acceso a
  comandos remotos — eso es solo staff).
- "Reportar problema" abre modal SCR-BLDG-005.

---

### SCR-BLDG-004 · Subir contenido gratuito (wizard simplificado)

**Story:** `US-BLDG-004`. Mismo formato que SCR-COMM-007 + SCR-COMM-008/009/010 pero más
chico porque no hay pago.

```
┌──────────────────────────────────────────────────────────────────────────────────┐
│  Nuevo anuncio (gratuito)                                             [Cerrar]   │
├──────────────────────────────────────────────────────────────────────────────────┤
│                                                                                  │
│  Paso 1 — Subí tu creativa                                                       │
│  ┌──────────────────────────────────────────────────────────────────────────┐    │
│  │   📁  Arrastrá o hacé click. MP4, PNG, JPG, GIF — hasta 50MB             │    │
│  └──────────────────────────────────────────────────────────────────────────┘    │
│  Nombre:  ┌──────────────────────────────────────────────────────────────────┐   │
│           │ Aviso reunión copropietarios                                     │   │
│           └──────────────────────────────────────────────────────────────────┘   │
│                                                                                  │
│  Paso 2 — ¿Cuándo querés que se muestre?                                         │
│  Desde:  ┌──────────────┐    Hasta:  ┌──────────────┐                            │
│          │ 14 mayo 2026 │            │ 21 mayo 2026 │                            │
│          └──────────────┘            └──────────────┘                            │
│                                                                                  │
│  Días de la semana (opcional, default: todos):                                   │
│  [✓] Lun  [✓] Mar  [✓] Mié  [✓] Jue  [✓] Vie  [✓] Sáb  [✓] Dom                  │
│                                                                                  │
│  Paso 3 — ¿En cuáles de tus edificios?                                           │
│  [✓] Edificio Las Camelias  (2 pantallas)                                        │
│  [ ] Edificio Mirador del Sol  (3 pantallas)                                     │
│  [ ] Torre del Norte  (1 pantalla)                                               │
│                                                                                  │
│  ⓘ Tu anuncio será revisado por Auramar antes de empezar a mostrarse.            │
│     Normalmente toma menos de 24 horas. Te avisamos por email.                   │
│                                                                                  │
│                                              [ Cancelar ]  [ Enviar a revisión ]*│
└──────────────────────────────────────────────────────────────────────────────────┘
```

**Notas:**
- Lista de edificios filtrada a los de mi `building_administration_id` (validación
  server-side también).
- Sin selector de assets — la creativa de este wizard es one-shot (el asset y el ad_order
  se crean juntos).
- Al enviar, redirect a "Mi contenido" con el anuncio listado en status "Pendiente".

---

## App Staff

Backoffice interno de Auramar. Cuatro sub-roles (Sales/Ops/Moderación/Finance) pero la
misma app. Permisos granulares se ven en v2.

### Estructura general

```
┌──────────────────────────────────────────────────────────────────────────────────┐
│ ◯ Auramar · Staff           🔍 Buscar comercio, edificio, ...      📩 12 ▼ ▼   │
├──────────────────┬───────────────────────────────────────────────────────────────┤
│ ▌ Dashboard     │                                                                │
│   Comercios      │                                                                │
│   Edificios      │                       MAIN CONTENT                            │
│   Players        │                                                                │
│   Moderación 🔵 7│                                                                │
│   Pagos          │                                                                │
│   Tickets        │                                                                │
│   Invitaciones   │                                                                │
│   Planes         │                                                                │
│   Reportes       │                                                                │
│   Audit log      │                                                                │
└──────────────────┴───────────────────────────────────────────────────────────────┘
```

Top: búsqueda global (jump-to-anything).
Sidebar: badges con contadores en tiempo real (moderación pendiente, pagos pendientes,
tickets abiertos).

---

### SCR-STAFF-001 · Dashboard global

**Story:** `US-STAFF-001`.

```
┌──────────────────────────────────────────────────────────────────────────────────┐
│  Dashboard                                                            13 may 2026│
│                                                                                  │
│  ┌──────────────────┐  ┌──────────────────┐  ┌──────────────────┐  ┌─────────┐   │
│  │ Players online   │  │ Reproducciones   │  │ Edificios live   │  │ MRR     │   │
│  │   12 / 15        │  │    hoy           │  │   8 / 10         │  │$420.000 │   │
│  │   80%   ▓▓▓▓░    │  │  1.847           │  │       ▓▓▓▓▓▓▓▓░░ │  │  CLP    │   │
│  │   (3 offline)    │  │  ↑ 12% vs ayer   │  │                  │  │ +3%     │   │
│  └──────────────────┘  └──────────────────┘  └──────────────────┘  └─────────┘   │
│                                                                                  │
│  ┌──────────────────────┐  ┌──────────────────────┐  ┌──────────────────────┐    │
│  │ Campañas activas     │  │ Tickets abiertos     │  │ Assets pendientes    │    │
│  │   17                 │  │   3                  │  │   7                  │    │
│  │   2 inician hoy      │  │   1 urgente          │  │   SLA: max 1.2h     │    │
│  └──────────────────────┘  └──────────────────────┘  └──────────────────────┘    │
│                                                                                  │
│  ────────────────────────────────────────────────────────────────────────────    │
│  Alertas en vivo                                          [ Ver todas ]          │
│                                                                                  │
│  ⚠  Ascensor Este (Edif. Mirador del Sol) sin señal hace 2h                     │
│      [ Ver player ] [ Asignar ticket ]                                           │
│                                                                                  │
│  ⚠  Pago pendiente · Restaurante Don Pepe · $10.800 CLP (2 días)                │
│      [ Verificar transferencia ]                                                 │
│                                                                                  │
│  ─  Asset pendiente de moderación hace 6h · Gimnasio Bodyworks                   │
│      [ Revisar ]                                                                 │
└──────────────────────────────────────────────────────────────────────────────────┘
```

**Notas:**
- Filtros globales por ciudad/región en la top bar (ocultos en el mockup por espacio).
- Refresh cada 30s para los KPI tiles; alertas via SSE o polling 60s.
- Tiles clickeables → llevan a la lista filtrada de su métrica.

---

### SCR-STAFF-002 · Crear edificio

**Story:** `US-STAFF-003`. **Endpoints:** `POST /api/buildings`.

```
┌──────────────────────────────────────────────────────────────────────────────────┐
│  ← Edificios / Nuevo                                                             │
│                                                                                  │
│  Datos del edificio                                                              │
│                                                                                  │
│  Administración *                                                                │
│  ┌──────────────────────────────────────────────────────┐  [ + Crear nueva ]    │
│  │ Administración Camelias                         ▼   │                        │
│  └──────────────────────────────────────────────────────┘                        │
│                                                                                  │
│  Nombre del edificio *                                                           │
│  ┌────────────────────────────────────────────────────────────────────────────┐  │
│  │ Edificio Las Camelias                                                      │  │
│  └────────────────────────────────────────────────────────────────────────────┘  │
│                                                                                  │
│  Dirección *                          Ciudad *                                   │
│  ┌──────────────────────────────────┐  ┌──────────────────────────────────────┐  │
│  │ Av. del Mar 1500                  │  │ Coquimbo                    ▼      │  │
│  └──────────────────────────────────┘  └──────────────────────────────────────┘  │
│                                                                                  │
│  Cantidad de ascensores *  ┌───┐    Unidades residenciales  ┌─────┐              │
│                            │ 2 │                            │ 80  │              │
│                            └───┘                            └─────┘              │
│                                                                                  │
│  Audiencia estimada (pers./día)  ┌─────┐                                         │
│                                  │ 400 │                                         │
│                                  └─────┘                                         │
│                                                                                  │
│  ──────────────────  Pricing y costos  ──────────────────                         │
│                                                                                  │
│  Tarifa diaria *  ┌──────────┐   CAPEX (hardware) ┌──────────┐                   │
│                   │ 1.200 CLP│                    │250.000CLP│                   │
│                   └──────────┘                    └──────────┘                   │
│                                                                                  │
│  Contrato firmado el  ┌──────────────┐    Status inicial                         │
│                       │ 13 may 2026  │    ( ● ) Prospect                         │
│                       └──────────────┘    ( ◯ ) Contracted                       │
│                                                                                  │
│                                              [ Cancelar ]  [ Crear edificio ]*  │
└──────────────────────────────────────────────────────────────────────────────────┘
```

**Notas:**
- Si "Administración" no existe, el botón "+ Crear nueva" abre un modal in-line para
  crear `building_administrations` sin perder el form actual.
- CAPEX y daily_rate_clp son obligatorios para entrar en producción (Status `live`).
- Después de crear: sugerir paso siguiente "Provisionar players" → SCR-STAFF-003.

---

### SCR-STAFF-003 · Provisionar player

**Story:** `US-STAFF-005`. **Endpoints:** `POST /api/players`.

```
┌──────────────────────────────────────────────────────────────────────────────────┐
│  ← Players / Provisionar nuevo                                                   │
│                                                                                  │
│  Datos del player                                                                │
│                                                                                  │
│  Edificio *                                                                      │
│  ┌──────────────────────────────────────────────────────┐                        │
│  │ Edificio Las Camelias                          ▼   │                        │
│  └──────────────────────────────────────────────────────┘                        │
│                                                                                  │
│  Etiqueta del ascensor *                                                         │
│  ┌──────────────────────────────────────────────────────┐                        │
│  │ Ascensor A                                            │                        │
│  └──────────────────────────────────────────────────────┘                        │
│                                                                                  │
│  Hardware *                          Software esperada  ┌──────────────────┐     │
│  ( ● ) Raspberry Pi 4 - 4GB                             │ 0.1.0     ▼    │     │
│  ( ◯ ) Raspberry Pi 4 - 8GB                             └──────────────────┘     │
│                                                                                  │
│  Orientación        Resolución            Timezone                               │
│  ( ● ) Vertical    ┌──────────────────┐  ┌────────────────────────────────┐     │
│  ( ◯ ) Horizontal  │ 1080 × 1920 ▼   │  │ America/Santiago         ▼    │     │
│                    └──────────────────┘  └────────────────────────────────┘     │
│                                                                                  │
│                                              [ Cancelar ]   [ Provisionar ]*   │
└──────────────────────────────────────────────────────────────────────────────────┘

Una vez creado:

┌──────────────────────────────────────────────────────────────────────────────────┐
│  ⚠  IMPORTANTE: anotá estos datos                                                │
│                                                                                  │
│  Te mostramos el provisioning_code una sola vez. Grabálo en la SD del Pi junto   │
│  con el player_id. Después no se puede recuperar.                                │
│                                                                                  │
│  Player ID:                                                                      │
│  ┌────────────────────────────────────────────────────────────────────────┐ [📋] │
│  │ 7a3c9d2e-b1f4-4e8c-9d12-a3b4c5d6e7f8                                   │      │
│  └────────────────────────────────────────────────────────────────────────┘      │
│                                                                                  │
│  Provisioning code:                                                              │
│  ┌────────────────────────────────────────────────────────────────────────┐ [📋] │
│  │ px_aBc123dEf456gHi789jKl012mNo345pQ                                    │      │
│  └────────────────────────────────────────────────────────────────────────┘      │
│                                                                                  │
│  [ Descargar como .txt ]  [ Imprimir QR ]                                        │
│                                                                                  │
│  [✓] Confirmo que copié estos datos                                              │
│                                                                                  │
│                                                              [ Ir al player → ]* │
└──────────────────────────────────────────────────────────────────────────────────┘
```

**Notas:**
- El `provisioning_code` se muestra una sola vez. Si el técnico lo pierde, hay que
  decommissionar el player y crear uno nuevo.
- QR code para escanear con el celular y pasarlo al setup del Pi.
- El checkbox "Confirmo que copié" desbloquea "Ir al player".

---

### SCR-STAFF-004 · Monitor de players

**Story:** `US-STAFF-006`. **Endpoints:** `GET /api/players?with_health=true`.

```
┌──────────────────────────────────────────────────────────────────────────────────┐
│  Players                                            [ + Provisionar nuevo ]      │
│                                                                                  │
│  Status: [ Todos ▼ ]  Ciudad: [ Coquimbo ▼ ]  Edificio: [ Cualquiera ▼ ]         │
│  Alertas: [ ] Sólo con alerta                                                    │
│                                                                                  │
│  ┌──────────────────────────────────────────────────────────────────────────┐    │
│  │ ●  Ascensor A · Las Camelias            online · señal 12s · CPU 23%    │    │
│  │    🌡 48°C · 💾 32% · v0.1.0                                            │    │
│  ├──────────────────────────────────────────────────────────────────────────┤    │
│  │ ●  Ascensor B · Las Camelias            online · señal 18s · CPU 19%    │    │
│  │    🌡 51°C · 💾 29% · v0.1.0                                            │    │
│  ├──────────────────────────────────────────────────────────────────────────┤    │
│  │ ●  Ascensor Norte · Mirador del Sol     online · señal 8s · CPU 31%     │    │
│  │    🌡 54°C · 💾 41% · v0.1.0                                            │    │
│  ├──────────────────────────────────────────────────────────────────────────┤    │
│  │ ●  Ascensor Sur · Mirador del Sol       online · señal 23s · CPU 22%    │    │
│  │    🌡 52°C · 💾 38% · v0.1.0                                            │    │
│  ├──────────────────────────────────────────────────────────────────────────┤    │
│  │ ⚠  Ascensor Este · Mirador del Sol      OFFLINE · sin señal hace 2h    │    │
│  │    Última versión vista: v0.1.0                  [ Comandos ] [ Ver ]   │    │
│  ├──────────────────────────────────────────────────────────────────────────┤    │
│  │ ●  Ascensor único · Torre del Norte     online · señal 31s · CPU 17%    │    │
│  │    🌡 49°C · 💾 25% · v0.1.0                                            │    │
│  └──────────────────────────────────────────────────────────────────────────┘    │
│                                                                                  │
│  Mostrando 6 de 15 players                                              ‹ 1 2 3 › │
└──────────────────────────────────────────────────────────────────────────────────┘
```

**Notas:**
- Ordenamiento default: con alerta primero, luego por `last_seen_at` ascendente.
- Filas con alerta tienen fondo amarillo/rojo según severidad.
- Click en una fila o "Ver" → SCR-STAFF-005.

---

### SCR-STAFF-005 · Detalle de player (con comandos remotos)

**Story:** `US-STAFF-006`, `US-STAFF-007`. **Endpoints:** muchos.

```
┌──────────────────────────────────────────────────────────────────────────────────┐
│  ← Players / Ascensor Este · Mirador del Sol                                     │
│                                                                                  │
│  ⚠  OFFLINE · Sin señal desde 2026-05-13 16:48 (hace 2h 13min)                  │
│                                                                                  │
│  ┌──────────────────────────────────────────────────────────────────────────┐    │
│  │ Identidad                          │  Hardware                           │    │
│  │ ID    7a3c9d2e-…                   │  Modelo  rpi4-4gb                   │    │
│  │ MAC   aa:bb:cc:dd:ee:ff            │  Software  v0.1.0                    │    │
│  │ Status  offline                    │  Pantalla  1080×1920 vertical       │    │
│  │ Status set at  13 may 16:48        │  TZ  America/Santiago               │    │
│  └──────────────────────────────────────────────────────────────────────────┘    │
│                                                                                  │
│  ─────────────────────────  Comandos remotos  ─────────────────────────           │
│                                                                                  │
│  [ Resync schedule ]  [ Resync assets ]  [ Restart ]                             │
│  [ Wipe cache ]       [ Update software ]                                        │
│                                                                                  │
│  Historial de comandos:                                                          │
│  ┌──────────────────────────────────────────────────────────────────────────┐    │
│  │  resync_schedule    pendiente  · enviado: nunca         13 may 18:30    │    │
│  │  restart_player     ok          · ack hace 4h           13 may 14:15    │    │
│  │  update_software    ok          · ack ayer              12 may 23:01    │    │
│  └──────────────────────────────────────────────────────────────────────────┘    │
│                                                                                  │
│  ─────────────────────────  Heartbeats últimos 100  ──────────────────────        │
│                                                                                  │
│  ┌──────────────────────────────────────────────────────────────────────────┐    │
│  │   80% │░░  ░░░░░  ░░░  ░░░░░  ░░░ disco                                  │    │
│  │   60% │                                                                  │    │
│  │   40% │                                                                  │    │
│  │   20% │ ▒ ▒  ▒ ▒  ▒▒  ▒  ▒  ▒ ▒  CPU                                    │    │
│  │    0% └──────────────────────────────────────                            │    │
│  │       │24h atrás                              ahora                      │    │
│  └──────────────────────────────────────────────────────────────────────────┘    │
│                                                                                  │
│  ──────────────────────  Schedule de hoy y mañana  ─────────────────────         │
│                                                                                  │
│  Hoy 14 may:  3 assets · 7 ad_orders · generado hoy 03:00                        │
│  Mañana 15:  5 assets · 9 ad_orders · generado hoy 03:00                         │
│                                                                                  │
│  [ Ver schedule detallado ]    [ Ver asset distributions ]   [ Abrir SSH ]      │
│                                                                                  │
│  ──────────────────────────────  Acciones  ───────────────────────────           │
│                                                                                  │
│  [ Decommission player ]                                                         │
└──────────────────────────────────────────────────────────────────────────────────┘
```

**Notas:**
- Botones de comando abren confirm dialog antes de ejecutar.
- Historial muestra los últimos 20 comandos, con badges de status.
- "Abrir SSH" requiere `ssh_host` configurado; abre terminal in-browser o copia comando.
- "Decommission" abre dialog con confirmación textual (escribir el nombre del player).

---

### SCR-STAFF-006 · Cola de moderación

**Story:** `US-STAFF-010`. **Endpoints:** `GET /api/assets?moderation_status=pending`.

```
┌──────────────────────────────────────────────────────────────────────────────────┐
│  Moderación                                                                      │
│                                                                                  │
│  Pendientes (7)   ·   Aprobados (52)   ·   Rechazados (3)   ·   Todos            │
│  ────────────────────────────────────────────────────────────────────────────    │
│                                                                                  │
│  ⚠ 1 asset esperando hace >24h                                                  │
│                                                                                  │
│  ┌──────────────────────────────────────────────────────────────────────────┐    │
│  │ ⏰ 26h 12m                                                               │    │
│  │ [thumbnail]   Promo Gym Verano                                           │    │
│  │ 1080×1920     Gym Bodyworks (Coquimbo)                       [ Revisar ] │    │
│  │ video · 15s   subido por marketing@bodyworks.cl                          │    │
│  ├──────────────────────────────────────────────────────────────────────────┤    │
│  │ ⏰ 6h 02m                                                                │    │
│  │ [thumbnail]   Pizzería Don Pepe - 2x1                                    │    │
│  │ 1080×1920     Pizzería Don Pepe (Coquimbo)                   [ Revisar ] │    │
│  │ image · 10s   subido por ricardo@pizzapepe.cl                            │    │
│  ├──────────────────────────────────────────────────────────────────────────┤    │
│  │ ⏰ 3h 45m                                                                │    │
│  │ [thumbnail]   Brand v2 (re-upload)                              ↩        │    │
│  │ 1080×1920     Pizzería Don Pepe (Coquimbo)                   [ Revisar ] │    │
│  │ video · 30s   reemplaza a "Brand v1" (rechazado)                         │    │
│  └──────────────────────────────────────────────────────────────────────────┘    │
│                                                                                  │
│  Mostrando 3 de 7                                                       ‹ 1 2 › │
└──────────────────────────────────────────────────────────────────────────────────┘
```

**Notas:**
- Ordenado por antigüedad ascendente (más viejo primero).
- Indicador rojo si SLA > 24h.
- Badge `↩` indica re-upload (vía `replaces_asset_id`).

---

### SCR-STAFF-007 · Detalle de asset en moderación

**Story:** `US-STAFF-010`.

```
┌──────────────────────────────────────────────────────────────────────────────────┐
│  ← Moderación / Promo Gym Verano                                                 │
│                                                                                  │
│  ┌─────────────────────────────────────────┐  Datos del asset                    │
│  │                                         │  Nombre  Promo Gym Verano           │
│  │                                         │  Tipo    video / mp4                │
│  │           ▶ PREVIEW (autoplay)          │  Tamaño  18.4 MB                    │
│  │                                         │  Duración 15.0 s                    │
│  │                                         │  Resolución 1080×1920               │
│  │                                         │  Checksum sha256:5e88…              │
│  │                                         │  Subido el 12 may 16:23             │
│  │                                         │                                     │
│  └─────────────────────────────────────────┘  Dueño:                              │
│                                                                                  │
│  Comercio   Gym Bodyworks                                                        │
│  RUT        76.123.456-K                                                         │
│  Categoría  Gimnasio                                                             │
│  Histor.    3 assets previos (todos aprobados)            [ Ver historial ]      │
│                                                                                  │
│  Subido por: marketing@bodyworks.cl                                              │
│                                                                                  │
│  ─────────────────────────────────────────────────────────────────────────────   │
│                                                                                  │
│                                              [ Rechazar ]   [ Aprobar ]*        │
│                                                                                  │
└──────────────────────────────────────────────────────────────────────────────────┘

Si se elige "Rechazar":

┌──────────────────────────────────────────────────────────────────────────────────┐
│  Rechazar asset                                                       [Cerrar]   │
│                                                                                  │
│  Motivo del rechazo *                                                            │
│  ( ◯ ) Contenido inadecuado                                                      │
│  ( ◯ ) Baja calidad técnica                                                      │
│  ( ◯ ) No cumple especificaciones                                                │
│  ( ◯ ) Posible problema de propiedad intelectual                                 │
│  ( ◯ ) Otro                                                                      │
│                                                                                  │
│  Nota para el comercio (se le envía por email): *                                │
│  ┌────────────────────────────────────────────────────────────────────────────┐  │
│  │                                                                            │  │
│  │                                                                            │  │
│  │                                                                            │  │
│  └────────────────────────────────────────────────────────────────────────────┘  │
│                                                                                  │
│                                            [ Cancelar ]  [ Confirmar rechazo ]   │
└──────────────────────────────────────────────────────────────────────────────────┘
```

**Notas:**
- Preview con autoplay sólo para video; mute por default; controles estándar.
- Aprobar es un click. Rechazar requiere motivo + nota — nota va al email del dueño y a
  `assets.moderation_notes`.
- Atajos de teclado: `A` aprobar, `R` rechazar, `→` siguiente asset en cola.

---

### SCR-STAFF-008 · Pagos manuales pendientes

**Story:** `US-STAFF-012`. **Endpoints:** `GET /api/payments?gateway=bank_transfer&status=pending`.

```
┌──────────────────────────────────────────────────────────────────────────────────┐
│  Pagos · Transferencias pendientes                                               │
│                                                                                  │
│  ┌──────────────────────────────────────────────────────────────────────────┐    │
│  │ Restaurante Don Pepe                                       $10.800 CLP   │    │
│  │ ord_01J7… · Promo Verano mayo                                            │    │
│  │ Creado hace 2 días · ricardo@pizzapepe.cl                                │    │
│  │                                                                          │    │
│  │ [ Marcar como pagado ]  [ Marcar como fallido ]                          │    │
│  ├──────────────────────────────────────────────────────────────────────────┤    │
│  │ Gym Bodyworks                                              $24.000 CLP   │    │
│  │ ord_01J7… · Subscripción Pro - mayo                                      │    │
│  │ Creado hoy · marketing@bodyworks.cl                                      │    │
│  │                                                                          │    │
│  │ [ Marcar como pagado ]  [ Marcar como fallido ]                          │    │
│  └──────────────────────────────────────────────────────────────────────────┘    │
└──────────────────────────────────────────────────────────────────────────────────┘
```

**Notas:**
- Al "Marcar como pagado": dialog pide `paid_at` (default hoy) y opcional referencia
  bancaria. Dispara cambio de `ad_orders.status` a `scheduled`.
- "Marcar como fallido" pide `failure_reason`.
- Toda acción queda en `audit_log`.

---

### SCR-STAFF-009 · Crear invitación de admin de edificio

**Story:** `US-STAFF-004`. **Endpoints:** `POST /api/invitations`.

```
┌──────────────────────────────────────────────────────────────────────────────────┐
│  Invitaciones · Nueva                                                            │
│                                                                                  │
│  Tipo de invitación                                                              │
│  ( ● ) Owner de una administración de edificios                                  │
│  ( ◯ ) Miembro de una administración existente                                   │
│                                                                                  │
│  Administración *                                                                │
│  ┌──────────────────────────────────────────────────────┐  [ + Crear nueva ]    │
│  │ Administración Camelias                        ▼   │                        │
│  └──────────────────────────────────────────────────────┘                        │
│                                                                                  │
│  Nombre del invitado *                                                           │
│  ┌────────────────────────────────────────────────────────────────────────────┐  │
│  │ Carlos Soto                                                                │  │
│  └────────────────────────────────────────────────────────────────────────────┘  │
│                                                                                  │
│  Email *                                                                         │
│  ┌────────────────────────────────────────────────────────────────────────────┐  │
│  │ carlos@camelias.cl                                                         │  │
│  └────────────────────────────────────────────────────────────────────────────┘  │
│                                                                                  │
│  Mensaje (opcional, va en el email)                                              │
│  ┌────────────────────────────────────────────────────────────────────────────┐  │
│  │ Hola Carlos, te invitamos a administrar los edificios de Las Camelias…    │  │
│  │                                                                            │  │
│  └────────────────────────────────────────────────────────────────────────────┘  │
│                                                                                  │
│  La invitación vence en 7 días.                                                  │
│                                                                                  │
│                                              [ Cancelar ]  [ Enviar invitación ]*│
└──────────────────────────────────────────────────────────────────────────────────┘

Al enviar:

┌──────────────────────────────────────────────────────────────────────────────────┐
│  ✓  Invitación enviada                                                           │
│                                                                                  │
│  Enviamos un email a carlos@camelias.cl con el link de aceptación.               │
│                                                                                  │
│  Si querés compartirlo por otra vía:                                             │
│  ┌────────────────────────────────────────────────────────────────────────┐ [📋]│
│  │ https://app.auramar.cl/invite/aBc123dEf456gHi789jKl012mNo345pQ         │     │
│  └────────────────────────────────────────────────────────────────────────┘     │
│                                                                                  │
│                                                          [ Cerrar ]              │
└──────────────────────────────────────────────────────────────────────────────────┘
```

**Notas:**
- El URL del link incluye el token de `invitations.token`.
- Lista de invitaciones pendientes accesible desde el menú principal "Invitaciones".

---

## Estados compartidos

Estos estados aplican a casi todas las pantallas. Documentarlos una sola vez evita
repetirlos en cada mockup.

### Loading

```
┌──────────────────────────────────────────────────────────────────────────────────┐
│                                                                                  │
│                                                                                  │
│                                  ◯                                              │
│                              (spinner)                                          │
│                                                                                  │
│                          Cargando…                                              │
│                                                                                  │
│                                                                                  │
└──────────────────────────────────────────────────────────────────────────────────┘
```

- Skeleton screens para listas (placeholders grises animados con la forma final).
- Spinner sólo para acciones puntuales (botones, modales).
- Si la carga toma > 3s, mostrar un mensaje "Tomando más de lo esperado…" con opción de
  cancelar.

### Empty

```
┌──────────────────────────────────────────────────────────────────────────────────┐
│                                                                                  │
│                              📭                                                 │
│                                                                                  │
│                  Todavía no hay campañas                                        │
│                                                                                  │
│       Creá tu primera campaña para empezar a publicar en los ascensores         │
│                                                                                  │
│                       [ + Nueva campaña ]*                                      │
└──────────────────────────────────────────────────────────────────────────────────┘
```

- Cada empty state tiene: ícono, frase explicativa, CTA principal.

### Error

```
┌──────────────────────────────────────────────────────────────────────────────────┐
│                                                                                  │
│                              ⚠                                                  │
│                                                                                  │
│              Algo salió mal                                                     │
│                                                                                  │
│     No pudimos cargar tus campañas. Probá refrescar en unos segundos.           │
│                                                                                  │
│         [ Reintentar ]   [ Ver detalles técnicos ]                              │
│                                                                                  │
│     Si el problema persiste, contactanos: soporte@auramar.cl                    │
└──────────────────────────────────────────────────────────────────────────────────┘
```

- "Ver detalles técnicos" expande el `request_id` y el `error.code` (útil para soporte).

---

## Mobile / Responsive

El MVP es **web-first**. Decisiones:

- **App Comercio:** desktop primero, responsive a tablet. Mobile-friendly pero no
  optimizada — el comercio normalmente sube creativas desde una computadora.
- **App Edificio:** misma decisión. El admin del edificio chequea estado de pantallas
  ocasionalmente; no es uso intensivo.
- **App Staff:** desktop only. Es backoffice.

Breakpoints:
- `≥1280px` — layout completo con sidebar fija.
- `768–1279px` — sidebar colapsable (hamburger menu).
- `<768px` — single column, sidebar como drawer, tablas se convierten en cards.

---

## Pantallas P1/P2 fuera del scope de este doc

Estas se mockupean cuando entren a la implementación. Cito IDs y stories sólo como
referencia:

| Story | Pantalla | Por qué se difiere |
|---|---|---|
| `US-COMM-002` | Invitar miembros + lista equipo | Se mockupea con el de SCR-STAFF-009 como base. |
| `US-COMM-007` | Wizard de suscripción | Reutiliza pasos del wizard de campaña + paso de patrón semanal. |
| `US-COMM-011` | Facturación | Tabla simple — patrón estándar. |
| `US-COMM-012` | Configuración de notificaciones | Form de toggles — patrón estándar. |
| `US-BLDG-005` | Reporte mensual del edificio | Reutiliza gráficos de SCR-COMM-013. |
| `US-BLDG-006` | Reportar problema | Modal simple — patrón estándar. |
| `US-STAFF-002` | Detalle comercio | Patrón master-detail estándar. |
| `US-STAFF-013` | ABM planes | CRUD simple. |
| `US-STAFF-015` | Reporte de rentabilidad | Tabla con cálculos basados en SCR-STAFF-002. |
| `US-STAFF-016` | Audit log viewer | Tabla con filtros — patrón estándar. |

---

## Próximos pasos para el equipo de diseño / front

1. **Validar wireframes con stakeholders** (operativos y comerciales) antes de pasar a
   alta fidelidad. Los wireframes son intencionalmente neutros — la marca se aplica
   después.
2. **Pasar a Figma**: tomar estos mockups como blueprint, agregar tipografía,
   espaciado, paleta de marca, estados hover/active.
3. **Tokenizar el design system** mínimo: colores primarios + neutros + 3 sizes de texto
   + componentes (button, input, card, badge, table). No hace falta más para el piloto.
4. **Implementar primero** las 7 pantallas que cierran la primera milestone
   ("Comercio mock puede crear cuenta, subir asset, comprar campaña de 1 día en 1
   edificio mock"): SCR-COMM-001, 003, 004, 005, 006, 007, 008, 009, 010, 011, 013.
   El staff llega después porque puede operar transitoriamente con SQL directo.
