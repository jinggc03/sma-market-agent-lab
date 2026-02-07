# sma-insight-assistant

Herramienta interna de apoyo a decisiones para StartMotion, orientada a detectar oportunidades de reventa en coches.net con un flujo tipo ADK Web.

## Instalacion

```bash
poetry install
```

## Ejecucion

```bash
poetry run python -m sma_insight_assistant.main
```

Cada run hace lo siguiente:

1. Carga `settings.yaml` y `profiles.yaml`.
2. Inicializa/recupera estado (`seen_listings.json`, `run_state.json`).
3. Imprime primero un plan de ejecucion trazable.
4. Ejecuta perfiles bajo limites duros y politica anti-bloqueo.
5. Genera outputs finales (`latest.json`, `latest.toon`, `run_report.md`).

Nota: por defecto `runtime.dry_run: true`, por lo que el flujo usa un dataset de cards controlado para mantener reproducibilidad local y evitar bloqueos anti-bot en desarrollo.

## Modos de runtime

En `sma_insight_assistant/config/settings.yaml`:

- `runtime.mode: dry_run` usa dataset mock.
- `runtime.mode: real_run_safe` activa una pasada real prudente de listado.

Controles clave para `real_run_safe`:

- `max_actions_per_run` (presupuesto global de acciones `ComputerTool`; recomendado 150 en `dry_run` y 100 en `real_run_safe`)
- `real_run_limits.max_cards_per_profile` (arranque conservador: 10)
- `real_run_limits.max_detail_opens_per_profile` (por defecto 1)
- `real_run_limits.max_detail_opens_per_run` (por defecto 2)
- `max_profiles_per_run` efectivo en este modo: 2 perfiles
- pausas humanas en acciones de navegación: 0.8s a 2.5s

Cuando hay señal de bloqueo (`captcha`, `Ups! Parece que...`, `403/429/503`), el perfil se detiene de inmediato y el run puede cortarse según `stop_on_block_count`.

## Configuracion

- Archivo global: `sma_insight_assistant/config/settings.yaml`
- Perfiles: `sma_insight_assistant/config/profiles.yaml`

`settings.yaml` define:

- modelo LLM
- perfil de busqueda objetivo (Audi A5, antiguedad, etiquetas ECO/CERO, vendedor particular)
- limites duros del run:
  - `max_cards_per_profile`
  - `max_detail_opens_per_profile`
  - `max_detail_opens_per_run`
  - `stop_on_block_count`
- configuracion runtime (esperas humanas, salida TOON)
- rutas de estado/output

## Anadir un perfil nuevo

Edita `sma_insight_assistant/config/profiles.yaml` y agrega un bloque en `profiles`:

```yaml
profiles:
  - name: Audi A5 Cabrio
    search_url: https://www.coches.net/coches-segunda-mano/audi-a5-cabrio.htm
    limits:
      max_cards_per_profile: 20
      max_detail_opens_per_profile: 2
```

`limits` es opcional y siempre se recorta por los limites globales (nunca los supera).

## Estado y outputs

Estado persistente:

- `sma_insight_assistant/state/seen_listings.json`
- `sma_insight_assistant/state/run_state.json`

`seen_listings.json` guarda:

- `seen_ids` (dedupe por `listing_id` estable)
- `listings[listing_id]` con `first_seen`, `last_seen`, `last_price_eur`, `last_title`, `last_km`, `last_year`, `last_location`, `flags`

Outputs por run:

- `sma_insight_assistant/output/latest.json`
- `sma_insight_assistant/output/latest.toon`
- `sma_insight_assistant/output/run_report.md`

## Buenas practicas anti-bloqueo

- Navegacion secuencial (sin rafagas de pestanas).
- Sin `Ctrl+F` ni loops de back/forward.
- Esperas humanas entre acciones.
- Si aparece captcha/bloqueo: parar perfil y contar bloqueo para posible corte del run.

## Tests

```bash
poetry run pytest -q
```
