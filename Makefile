.PHONY: help install install-dev run run-dry run-real-safe run-manual-import run-adk-web stop-adk-web test lint clean clean-all status reset-run reset-all

POETRY ?= poetry
PYTHON ?= $(POETRY) run python
APP_MODULE ?= sma_insight_assistant.main

PKG_DIR ?= sma_insight_assistant
STATE_DIR ?= $(PKG_DIR)/state
OUTPUT_DIR ?= $(PKG_DIR)/output
RUN_STATE_FILE ?= $(STATE_DIR)/run_state.json
SEEN_LISTINGS_FILE ?= $(STATE_DIR)/seen_listings.json

ADK_WEB_HOST ?= 127.0.0.1
ADK_WEB_PORT ?= 8000
ADK_AGENTS_DIR ?= .
ADK_WEB_PID_FILE ?= .adk-web.pid
ADK_WEB_LOG_FILE ?= .adk-web.log

help:
	@echo "sma-market-agent-lab Makefile"
	@echo ""
	@echo "Setup"
	@echo "  make install         Install dependencies with Poetry and verify Python version"
	@echo "  make install-dev     Alias for install"
	@echo ""
	@echo "Run"
	@echo "  make run             Run agent using settings.yaml"
	@echo "  make run-dry         Run forcing RUNTIME_MODE=dry_run"
	@echo "  make run-real-safe   Run forcing RUNTIME_MODE=real_run_safe"
	@echo "  make run-manual-import Run forcing real_run_safe + LISTING_SOURCE=manual_import"
	@echo ""
	@echo "ADK Web"
	@echo "  make run-adk-web     Start ADK Web UI in background and store PID"
	@echo "  make stop-adk-web    Stop ADK Web process if running (no-op otherwise)"
	@echo ""
	@echo "Quality"
	@echo "  make test            Run pytest"
	@echo "  make lint            Placeholder for future linting"
	@echo ""
	@echo "Maintenance"
	@echo "  make clean           Remove cache/temp files (keeps state and outputs)"
	@echo "  make clean-all       clean + clear output/* (keeps state unless CONFIRM_STATE_RESET=1)"
	@echo "  make status          Print run_state summary + seen_listings count"
	@echo "  make reset-run       Reset only run_state.json"
	@echo "  make reset-all       Reset run_state.json and seen_listings.json"

install:
	$(POETRY) install
	$(PYTHON) -c "import sys; assert (3, 12) <= sys.version_info < (4, 0), f'Python 3.12+ required, got {sys.version.split()[0]}'; print(f'Python OK: {sys.version.split()[0]}')"
	@echo "Install complete."

install-dev: install

run:
	$(POETRY) run python -m $(APP_MODULE)

run-dry:
	RUNTIME_MODE=dry_run $(POETRY) run python -m $(APP_MODULE)

run-real-safe:
	RUNTIME_MODE=real_run_safe $(POETRY) run python -m $(APP_MODULE)

run-manual-import:
	RUNTIME_MODE=real_run_safe LISTING_SOURCE=manual_import $(POETRY) run python -m $(APP_MODULE)

run-adk-web:
	if [ -f "$(ADK_WEB_PID_FILE)" ] && kill -0 "$$(cat "$(ADK_WEB_PID_FILE)")" 2>/dev/null; then \
		echo "ADK Web is already running with PID $$(cat "$(ADK_WEB_PID_FILE)")."; \
		exit 1; \
	fi
	nohup $(POETRY) run adk web --host "$(ADK_WEB_HOST)" --port "$(ADK_WEB_PORT)" "$(ADK_AGENTS_DIR)" > "$(ADK_WEB_LOG_FILE)" 2>&1 & echo $$! > "$(ADK_WEB_PID_FILE)"
	sleep 1
	if kill -0 "$$(cat "$(ADK_WEB_PID_FILE)")" 2>/dev/null && ps -p "$$(cat "$(ADK_WEB_PID_FILE)")" -o command= | grep -q "adk web"; then \
		echo "ADK Web started on http://$(ADK_WEB_HOST):$(ADK_WEB_PORT)"; \
		echo "PID: $$(cat "$(ADK_WEB_PID_FILE)") | logs: $(ADK_WEB_LOG_FILE)"; \
	else \
		echo "ADK Web failed to start. Check $(ADK_WEB_LOG_FILE)."; \
		rm -f "$(ADK_WEB_PID_FILE)"; \
		exit 1; \
	fi

stop-adk-web:
	if [ ! -f "$(ADK_WEB_PID_FILE)" ]; then \
		echo "ADK Web PID file not found. No process to stop."; \
		exit 0; \
	fi
	if kill -0 "$$(cat "$(ADK_WEB_PID_FILE)")" 2>/dev/null; then \
		kill "$$(cat "$(ADK_WEB_PID_FILE)")"; \
		echo "Stopped ADK Web process $$(cat "$(ADK_WEB_PID_FILE)")."; \
	else \
		echo "Stale PID file found. Process is not running."; \
	fi
	rm -f "$(ADK_WEB_PID_FILE)"

test:
	$(POETRY) run pytest -q

lint:
	@echo "No linter configured yet. Reserved for ruff/black integration."
	@echo "Example future command: poetry run ruff check . && poetry run black --check ."

clean:
	find . -type d -name "__pycache__" -prune -exec rm -rf {} +
	find . -type f \( -name "*.pyc" -o -name "*.pyo" \) -delete
	rm -rf .pytest_cache .mypy_cache .ruff_cache .coverage
	find . -type f -name "*.tmp" -delete
	find . -type f -name ".DS_Store" -delete

clean-all: clean
	rm -rf "$(OUTPUT_DIR)"/*
	if [ "$(CONFIRM_STATE_RESET)" = "1" ]; then \
		echo "CONFIRM_STATE_RESET=1 detected: removing state files."; \
		rm -f "$(RUN_STATE_FILE)" "$(SEEN_LISTINGS_FILE)"; \
	else \
		echo "State files kept. Set CONFIRM_STATE_RESET=1 to remove state files."; \
	fi

status:
	$(PYTHON) -c "import json; from pathlib import Path; run_path = Path('$(RUN_STATE_FILE)'); seen_path = Path('$(SEEN_LISTINGS_FILE)'); run = json.loads(run_path.read_text(encoding='utf-8')) if run_path.exists() else {}; seen = json.loads(seen_path.read_text(encoding='utf-8')) if seen_path.exists() else {}; print('Run status'); print(f'- run_state_file: {run_path}'); print(f\"- last_run_at: {run.get('last_run_at')}\"); print(f\"- actions_used: {run.get('actions_used', 0)}\"); print(f\"- block_count_total: {run.get('block_count_total', 0)}\"); print(f\"- last_stop_reason: {run.get('last_stop_reason')}\"); print(f\"- seen_listings: {len(seen.get('seen_ids', []))}\")"

reset-run:
	$(PYTHON) -c "import json; from pathlib import Path; path = Path('$(RUN_STATE_FILE)'); path.parent.mkdir(parents=True, exist_ok=True); payload = {'runs': 0, 'listings_seen_total': 0, 'detail_opens_total': 0, 'block_count_total': 0, 'action_count_total': 0, 'actions_used': 0, 'last_run_at': None, 'last_plan': None, 'last_run_summary': None, 'last_stop_reason': None}; path.write_text(json.dumps(payload, indent=2, ensure_ascii=True), encoding='utf-8'); print(f'Reset run state: {path}')"

reset-all:
	@echo "WARNING: this will reset run_state.json and seen_listings.json"
	$(PYTHON) -c "import json; from pathlib import Path; run_path = Path('$(RUN_STATE_FILE)'); seen_path = Path('$(SEEN_LISTINGS_FILE)'); run_path.parent.mkdir(parents=True, exist_ok=True); seen_path.parent.mkdir(parents=True, exist_ok=True); run_payload = {'runs': 0, 'listings_seen_total': 0, 'detail_opens_total': 0, 'block_count_total': 0, 'action_count_total': 0, 'actions_used': 0, 'last_run_at': None, 'last_plan': None, 'last_run_summary': None, 'last_stop_reason': None}; seen_payload = {'seen_ids': [], 'listings': {}}; run_path.write_text(json.dumps(run_payload, indent=2, ensure_ascii=True), encoding='utf-8'); seen_path.write_text(json.dumps(seen_payload, indent=2, ensure_ascii=True), encoding='utf-8'); print(f'Reset run state: {run_path}'); print(f'Reset seen listings: {seen_path}')"
