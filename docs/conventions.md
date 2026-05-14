# Convenciones del proyecto

## Estilo de código
<!-- Linters/formatters (ruff, prettier, eslint), naming conventions, imports, etc. -->

## Formato de historias de usuario
<!--
Ejemplo:
Como [rol] quiero [acción] para [beneficio].
Criterios de aceptación:
- Dado [contexto], cuando [acción], entonces [resultado].
-->

## Convenciones de commits / PRs
<!-- Conventional Commits, prefijos, plantillas de PR. -->

## Patrones a seguir
<!-- Cosas idiosincráticas del equipo: dónde van los tests, cómo se organizan los módulos. -->

## Patrones a evitar
<!-- Anti-patterns conocidos, deuda técnica a no replicar. -->

---

## Decisiones de producto y scheduler

Acá viven las decisiones de comportamiento del producto que no son código pero sí afectan
cómo se implementan los servicios. Cada decisión incluye contexto y la fecha en que se
tomó, para que se entienda el por qué cuando alguien la lea meses después.

### D-001 · Rotación del player: aleatoria sin reemplazo dentro de una ronda

**Fecha:** 2026-05-13
**Aplica a:** firmware del player (lógica de reproducción)
**Relacionado con:** `docs/data-model-v1.md` (sección `player_schedules`).

**Decisión.** El player no elige el próximo asset con un sorteo independiente cada vez.
Recibe del server la **playlist del día** (lista de `{ad_order_id, asset_id, weight}`) y
reproduce en **rondas sin reemplazo**:

1. Al inicio del día (o al primer asset de una ronda nueva), el player toma todos los
   items de la playlist y los mezcla aleatoriamente con probabilidad proporcional a su
   `weight` — pero **garantizando que cada item aparece exactamente una vez en la ronda**.
2. Reproduce esa ronda hasta agotarla.
3. Genera una nueva ronda y vuelve al paso 1.

**Por qué.** El sorteo independiente puro funciona en promedio pero tiene varianza alta:
un asset con `weight=1` compitiendo contra otro con `weight=100` podría no aparecer en
todo un día si la ronda diaria es corta. Para el piloto, donde las reproducciones por día
son del orden de cientos y la cantidad de items en la playlist es del orden de unidades a
decenas, **garantizar presencia mínima de cada asset es más justo y más fácil de explicar
al comercio**: "tu anuncio salió N veces hoy, donde N es el número de rondas completas".

**Implicaciones de reporting.** El `weight` ya no es probabilidad pura — es un factor de
ordenamiento + frecuencia dentro de la ronda. Con weights iguales, todos los assets se
reproducen la misma cantidad de veces por día. Con weights desiguales, un asset con
`weight=2` aparece más temprano y/o aparece más rondas que uno con `weight=1`. La
implementación exacta de "ronda con peso" la decide el firmware (ej: stochastic
acceptance, weighted shuffle); lo importante es que **respete la regla de presencia
mínima**.

**Lo que sigue funcionando igual.**
- El `playback_event` se sigue emitiendo por cada reproducción efectiva, con
  `ad_order_id` y `asset_id`, exactamente como dice `data-model-v1.md`.
- El billing y los reportes corren contra `playback_events`, no contra los weights.
- El server no necesita cambiar nada: sólo materializa la playlist del día con weights.

**Cuándo revisar esta decisión.** Si pasa alguna de estas tres cosas:
- La playlist diaria crece a más de ~50 items en un mismo player.
- Aparece un requerimiento de garantizar un mínimo absoluto de impresiones por asset.
- Aparece pricing por slot de tiempo y la rotación deja de ser aleatoria pura.
