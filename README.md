# sma-market-agent-lab

Laboratorio interno de StartMotion para investigación y pruebas controladas con agentes de IA orientados a exploración de mercado.

## Project Status

- Status: Archived / Research Lab
- Scope: validación técnica de patrones de agentes, observabilidad y control de riesgos.
- Non-goals: no promesa de automatización de scraping a producción.

Contexto breve:

- El proyecto se mantuvo deliberadamente en modo conservador para minimizar bloqueos y riesgo operativo.
- La prioridad fue trazabilidad, límites duros y aprendizaje de arquitectura de agentes.
- Se conserva como base reusable para futuros experimentos.

## Estado actual del proyecto

- Agente operativo con plan obligatorio antes de ejecutar.
- 2 tools mínimas:
  - `ComputerTool` (navegación prudente, presupuesto de acciones, detección de bloqueo).
  - `FileStore` (estado y outputs persistentes).
- Modos de ejecución:
  - `dry_run` (dataset controlado, reproducible, sin riesgo).
  - `real_run_safe` (con límites estrictos anti-bloqueo).
- Fuentes de listado:
  - `computer` (browser/ADK Web).
  - `manual_import` (input manual para evitar bloqueo de fuente).
- Dependencias clave:
  - `google-adk==1.24.1`
  - `litellm`

## Requisitos

- Python 3.12+
- Poetry
- macOS/Linux (comandos Makefile estándar)

## Instalación

```bash
make install
```

O equivalente:

```bash
poetry install
```

Configura variables de entorno locales:

```bash
cp .env.example .env
```

## Estructura principal

```text
sma-market-agent-lab/
├─ <package_dir>/
│  ├─ main.py
│  ├─ agents/insight_agent.py
│  ├─ tools/computer.py
│  ├─ tools/filestore.py
│  ├─ config/settings.yaml
│  ├─ config/profiles.yaml
│  ├─ input/manual_listings.json
│  ├─ state/
│  │  ├─ seen_listings.json
│  │  └─ run_state.json
│  └─ output/
│     ├─ latest.json
│     ├─ latest.toon
│     └─ run_report.md
├─ tests/
├─ Makefile
└─ pyproject.toml
```

## Configuración

### 1) Runtime (`settings.yaml`)

Archivo: `<package_dir>/config/settings.yaml`

Campos importantes:

- `runtime.mode`: `dry_run` | `real_run_safe`
- `runtime.listing_source`: `computer` | `manual_import` (también existe `http_fetch` legado)
- `runtime.max_actions_per_run`: presupuesto global de acciones
- `runtime.real_run_limits`:
  - `max_cards_per_profile`
  - `max_detail_opens_per_profile`
  - `max_detail_opens_per_run`
- `runtime.captured_at_timezone`: `Europe/Madrid`
- `runtime.manual_input_file`: archivo para import manual

### 2) Perfiles (`profiles.yaml`)

Archivo: `<package_dir>/config/profiles.yaml`

Cada perfil define:

- `name`
- `search_url`
- `limits` opcionales por perfil (siempre recortados por límites globales)

## Cómo ejecutar

### Ejecución por defecto

```bash
make run
```

Usa lo que esté en `settings.yaml`.

### Modo seguro local (sin navegar real)

```bash
make run-dry
```

### Modo real conservador

```bash
make run-real-safe
```

### Modo manual import (recomendado si hay bloqueo de fuente)

```bash
make run-manual-import
```

Equivalente:

```bash
RUNTIME_MODE=real_run_safe LISTING_SOURCE=manual_import make run
```

## Plan obligatorio antes de ejecutar

En cada run, el agente imprime primero:

- perfiles a ejecutar
- límites activos
- estrategia de selección
- estrategia anti-bloqueo
- outputs a generar
- criterios de parada

Después arranca `EXECUTION START`.

## Outputs y dónde ver resultados

Se escriben en:

- `<package_dir>/output/latest.json`
- `<package_dir>/output/latest.toon`
- `<package_dir>/output/run_report.md`

### Ver links de candidatos

```bash
jq '.candidates[] | {title, url, price_eur, year, kilometers, eco_label, location}' <package_dir>/output/latest.json
```

Si no tienes `jq`:

```bash
cat <package_dir>/output/latest.json
```

## Estado persistente y dedupe

### `seen_listings.json`

Guarda deduplicación por `listing_id` y memoria enriquecida:

- `first_seen`
- `last_seen`
- `last_price_eur`
- `last_title`, `last_km`, `last_year`, `last_location`
- `flags`

### `run_state.json`

Guarda contadores globales:

- runs
- acciones usadas (`actions_used`)
- bloqueos
- último plan y resumen

## Importante: por qué puede salir `candidates: []`

Caso más común: **dedupe activo**.

Si ves en métricas algo como:

- `discard_patterns: {"already_seen": N}`

significa que los anuncios ya estaban en `seen_listings.json` y el agente los descartó correctamente.

### Para validar de nuevo con los mismos anuncios

```bash
make reset-all
make run-manual-import
```

O usa nuevos `listing_id` en `<package_dir>/input/manual_listings.json`.

## Formato de `manual_listings.json`

Ruta por defecto: `<package_dir>/input/manual_listings.json`

Ejemplo mínimo:

```json
{
  "profiles": {
    "Audi A5 Sportback": [
      {
        "id": "sb-1001",
        "url": "https://www.marketplace/...",
        "title": "Audi A5 Sportback 40 TFSI 2022",
        "price_eur": 32900,
        "year": 2022,
        "kilometers": 36000,
        "fuel": "Gasolina",
        "eco_label": "ECO",
        "location": "Madrid",
        "seller_type": "private"
      }
    ],
    "Audi A5 Coupe/Avant": []
  }
}
```

## Anti-bloqueo y límites duros

Reglas aplicadas por el agente:

- límite de cards por perfil
- límite de aperturas de ficha por perfil
- límite de aperturas por run
- límite global de acciones
- stop por bloqueos (`stop_on_block_count`)

Señales de bloqueo detectadas (entre otras):

- captcha/bot strings
- texto tipo `Ups! Parece que algo no va bien...`
- códigos HTTP `403/401` si están disponibles

## Makefile (comandos)

```bash
make help
```

Comandos principales:

- `make install`: instala dependencias
- `make install-dev`: alias de install
- `make run`: ejecuta con config actual
- `make run-dry`: fuerza `dry_run`
- `make run-real-safe`: fuerza `real_run_safe`
- `make run-manual-import`: fuerza `real_run_safe + manual_import`
- `make run-adk-web`: arranca ADK Web en background
- `make stop-adk-web`: para ADK Web
- `make test`: `pytest -q`
- `make lint`: placeholder
- `make clean`: limpia cachés, no toca estado/output
- `make clean-all`: limpia output, estado solo con `CONFIRM_STATE_RESET=1`
- `make status`: resumen rápido de estado
- `make reset-run`: resetea solo `run_state.json`
- `make reset-all`: resetea `run_state.json` y `seen_listings.json`

## ADK Web

Arranque:

```bash
make run-adk-web
```

Parada:

```bash
make stop-adk-web
```

Variables útiles:

- `ADK_WEB_HOST` (default `127.0.0.1`)
- `ADK_WEB_PORT` (default `8000`)
- `ADK_AGENTS_DIR` (default `.`)

## Tests

```bash
make test
```

## Añadir un perfil nuevo

Editar `<package_dir>/config/profiles.yaml`:

```yaml
profiles:
  - name: Audi A5 Cabrio
    search_url: https://example-marketplace.invalid/search/audi-a5-cabrio
    limits:
      max_cards_per_profile: 20
      max_detail_opens_per_profile: 1
```

## Troubleshooting rápido

### 1) `No candidates` en resumen

- Revisa `run_report.md` y `discard_patterns`.
- Si aparece `already_seen`, ejecuta `make reset-all` para una validación limpia.

### 2) `make run-manual-import` no existe

- Asegúrate de estar en la raíz del repo y de tener el Makefile actualizado.
- Ejecuta `make help` para listar targets disponibles.

### 3) Bloqueos en real

- Cambia temporalmente a `manual_import`.
- Mantén `real_run_safe` para conservar límites y trazabilidad.

## Comando base sin Makefile

```bash
make run
```

Variables de entorno soportadas:

- `RUNTIME_MODE` (`dry_run` o `real_run_safe`)
- `LISTING_SOURCE` (`computer`, `manual_import`, `http_fetch`)
- `MAX_ACTIONS_PER_RUN` (entero)
