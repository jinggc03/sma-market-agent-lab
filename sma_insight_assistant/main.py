from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

import yaml

from sma_insight_assistant.agents.insight_agent import InsightAgent
from sma_insight_assistant.models import (
    ProfilesConfig,
    RuntimeConfig,
    RunState,
    SeenListingsState,
    SettingsConfig,
)
from sma_insight_assistant.tools.computer import ComputerTool
from sma_insight_assistant.tools.filestore import FileStore


def _load_yaml(path: Path) -> dict[str, Any] | list[dict[str, Any]]:
    with path.open("r", encoding="utf-8") as file:
        data = yaml.safe_load(file)

    if data is None:
        raise ValueError(f"YAML file is empty: {path}")
    if not isinstance(data, (dict, list)):
        raise ValueError(f"Unexpected YAML format in {path}")
    return data


def load_settings(config_dir: Path) -> SettingsConfig:
    raw = _load_yaml(config_dir / "settings.yaml")
    if not isinstance(raw, dict):
        raise ValueError("settings.yaml must be a mapping")
    return SettingsConfig.model_validate(raw)


def load_profiles(config_dir: Path) -> ProfilesConfig:
    raw = _load_yaml(config_dir / "profiles.yaml")

    if isinstance(raw, list):
        payload = {"profiles": raw}
    else:
        payload = raw

    config = ProfilesConfig.model_validate(payload)
    if not config.profiles:
        raise ValueError("profiles.yaml must contain at least one profile")
    return config


def initialize_state_files(settings: SettingsConfig, file_store: FileStore) -> tuple[Path, Path]:
    seen_rel = f"{settings.paths.state_dir}/{settings.paths.seen_listings_file}"
    run_rel = f"{settings.paths.state_dir}/{settings.paths.run_state_file}"

    seen_state = file_store.load_seen_state(seen_rel)
    run_state = file_store.load_run_state(run_rel)

    seen_path = file_store.save_seen_state(
        seen_rel,
        SeenListingsState.model_validate(seen_state.model_dump()),
    )
    run_path = file_store.save_run_state(
        run_rel,
        RunState.model_validate(run_state.model_dump()),
    )
    return seen_path, run_path


def apply_runtime_env_overrides(settings: SettingsConfig) -> SettingsConfig:
    mode = os.getenv("RUNTIME_MODE")
    listing_source = os.getenv("LISTING_SOURCE")
    max_actions = os.getenv("MAX_ACTIONS_PER_RUN")

    if not any([mode, listing_source, max_actions]):
        return settings

    runtime_payload = settings.runtime.model_dump()
    if mode:
        runtime_payload["mode"] = mode
    if listing_source:
        runtime_payload["listing_source"] = listing_source
    if max_actions:
        runtime_payload["max_actions_per_run"] = int(max_actions)

    settings.runtime = RuntimeConfig.model_validate(runtime_payload)
    return settings


def main() -> None:
    package_dir = Path(__file__).resolve().parent
    config_dir = package_dir / "config"

    settings = load_settings(config_dir)
    settings = apply_runtime_env_overrides(settings)
    profiles = load_profiles(config_dir)

    if len(profiles.profiles) < 1:
        raise RuntimeError("At least one profile is required")

    file_store = FileStore(base_dir=package_dir)
    initialize_state_files(settings, file_store)

    computer = ComputerTool(
        min_wait_seconds=settings.runtime.min_wait_seconds,
        max_wait_seconds=settings.runtime.max_wait_seconds,
        dry_run=settings.runtime.dry_run,
        max_actions_per_run=settings.runtime.max_actions_per_run,
    )

    agent = InsightAgent(
        settings=settings,
        profiles_config=profiles,
        computer_tool=computer,
        file_store=file_store,
    )

    result = agent.run()

    print("\nSUMMARY TABLE")
    print(result.summary_table)
    print("\nFINAL METRICS")
    print(json.dumps(result.metrics, indent=2, ensure_ascii=True))

    latest_path = package_dir / settings.paths.output_dir / settings.paths.latest_json_file
    toon_path = package_dir / settings.paths.output_dir / settings.paths.latest_toon_file
    report_path = package_dir / settings.paths.output_dir / settings.paths.run_report_file

    print(f"\nlatest.json -> {latest_path}")
    if result.toon_payload is not None:
        print(f"latest.toon -> {toon_path}")
    print(f"run_report.md -> {report_path}")


if __name__ == "__main__":
    main()
