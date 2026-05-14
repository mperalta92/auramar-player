# auramar

Empresa que vende publicidad en pantallas instaladas en ascensores residenciales: cada
ascensor lleva un Raspberry Pi 4 conectado a internet que recibe desde un servidor central
qué contenido reproducir y cuándo, y los comercios contratan campañas on-demand o por
suscripción a través de un sitio web. Mercado inicial: región de Coquimbo, Chile, donde
ya hay acceso a administraciones de edificios de la zona.

## Objetivos

1. **Prototipo end-to-end (RPi4 + VPS).** Player en RPi4 con WiFi que al encenderse arranca
   solo y empieza a mostrar publicidad precargada; acepta conexiones SSH entrantes desde
   internet para mantenimiento remoto; se sincroniza con un servidor que le indica qué
   nuevo contenido descargar y cuándo mostrarlo. Del lado VPS: landing page + servicio web
   donde clientes se crean cuenta y compran espacios publicitarios, más un panel de
   administración de conexiones remotas con cada RPi para monitorear estado, contenido
   cargado y reproducciones efectivas.
2. **Piloto en 1 edificio real.** Instalar el prototipo en un ascensor concreto y validar
   hardware/conectividad en condiciones reales (interferencia, vibración, cortes de WiFi,
   temperatura). Definir qué condiciones técnicas son las óptimas para que el sistema
   funcione bien y sea resiliente.
3. **Modelo de negocio rentable.** Una vez aterrizados los costos de implementación por
   edificio, dimensionar el parque inicial (ej: 10 edificios), calcular OPEX y CAPEX en
   detalle, definir el volumen mínimo de ventas y suscripciones para alcanzar
   rentabilidad, y diseñar una estrategia de marketing en redes sociales asistida con IA.

## Usuario / Cliente

**Clientes (los que pagan):** restaurantes, gimnasios y comercios locales que operen
inicialmente en la región de Coquimbo, Chile.

**Usuarios del sistema:**

- **Encargados de publicidad/marketing de los comercios** — cargan sus creatividades,
  eligen en qué edificios pautar, pagan campañas on-demand o gestionan su suscripción.
- **Administradores de edificios** — contraparte que autoriza la instalación; pueden subir
  publicidad propia gratuita en las pantallas de sus edificios (incentivo para sumar
  edificios al parque).
- **Residentes de los edificios** — audiencia que consume la publicidad mientras usa el
  ascensor. No interactúan con el sistema; son el público objetivo de las pautas.

## Stack actual

Nada implementado todavía. Lenguajes preferidos del equipo: **Node.js + TypeScript** y
**Python**. Tentativo:

- **Player en Raspberry Pi 4** (con WiFi): probablemente Python, dado lo bien que se
  integra con el hardware del Pi y con tareas de I/O y scheduling de assets.
- **Backend / API / panel de administración**: Node + TypeScript (Fastify o NestJS), o
  Python (FastAPI). Decidir cuando se elija ORM y stack del front.
- **Landing + sitio comercial**: Next.js o similar; aún sin decidir.
- **Base de datos**: Postgres (tanto transaccional para usuarios/campañas/devices, como
  base de eventos para reportes de reproducción).
- **Infra inicial**: 1 VPS con el backend, la landing y el panel de monitoreo de
  conexiones remotas con los players.

## Glosario

- **Player**: unidad física instalada en un ascensor (RPi4 + monitor) que reproduce
  contenido publicitario.
- **Edificio**: instalación física donde hay uno o más ascensores; cada ascensor tiene su
  propio player.
- **Administración de edificio**: contraparte legal/operativa del edificio que aprueba la
  instalación de los players y puede subir contenido propio sin pagar.
- **Campaña on-demand**: compra puntual de espacios publicitarios para un período y
  conjunto de edificios definidos.
- **Suscripción**: contrato recurrente del comercio que asegura cierto volumen o rotación
  de impresiones en uno o varios edificios.
- **Reproducción efectiva**: registro de que un asset realmente se mostró en pantalla
  (distinto de "estaba programado"), usado para reportes a clientes.
- **Coquimbo**: región del Norte Chico de Chile, mercado inicial donde ya hay relación con
  administraciones de edificios.

## Stakeholders

<!-- Pendiente: completar nombres y roles del equipo cuando esté definido. -->
