from __future__ import annotations

import json
import os
import re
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

ENV_PATTERN = re.compile(r"\$\{([A-Z0-9_]+)\}")
DEFAULT_ENV_VARS: dict[str, str] = {
    "MARKETPLACE_SOURCE_NAME": "marketplace",
    "MARKETPLACE_BASE_URL": "https://example-marketplace.invalid",
    "MARKETPLACE_A5_SPORTBACK_URL": "https://example-marketplace.invalid/search/audi-a5-sportback",
    "MARKETPLACE_A5_COUPE_URL": "https://example-marketplace.invalid/search/audi-a5-coupe",
}


def load_dotenv(root_dir: Path) -> None:
    dotenv_path = root_dir / ".env"
    if not dotenv_path.exists():
        return

    for raw_line in dotenv_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip()
        if not key:
            continue
        os.environ.setdefault(key, value)


def load_default_env() -> None:
    for key, value in DEFAULT_ENV_VARS.items():
        os.environ.setdefault(key, value)


def resolve_env_placeholders(payload: Any) -> Any:
    if isinstance(payload, dict):
        return {key: resolve_env_placeholders(value) for key, value in payload.items()}
    if isinstance(payload, list):
        return [resolve_env_placeholders(item) for item in payload]
    if not isinstance(payload, str):
        return payload

    def _replace(match: re.Match[str]) -> str:
        env_key = match.group(1)
        env_value = os.getenv(env_key)
        if env_value is None:
            raise ValueError(f"Missing required environment variable: {env_key}")
        return env_value

    return ENV_PATTERN.sub(_replace, payload)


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
    raw = resolve_env_placeholders(raw)
    return SettingsConfig.model_validate(raw)


def load_profiles(config_dir: Path) -> ProfilesConfig:
    raw = _load_yaml(config_dir / "profiles.yaml")
    raw = resolve_env_placeholders(raw)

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

    runtime_payload = settings.runtime.model_dump(exclude={"dry_run"})
    if mode:
        runtime_payload["mode"] = mode
    if listing_source:
        runtime_payload["listing_source"] = listing_source
    if max_actions:
        runtime_payload["max_actions_per_run"] = int(max_actions)

    settings.runtime = RuntimeConfig.model_validate(runtime_payload)
    return settings


def runtime_limits_snapshot(settings: SettingsConfig) -> dict[str, int]:
    if settings.runtime.mode == "real_run_safe":
        return {
            "max_cards_per_profile": min(
                settings.hard_limits.max_cards_per_profile,
                settings.runtime.real_run_limits.max_cards_per_profile,
            ),
            "max_detail_opens_per_profile": min(
                settings.hard_limits.max_detail_opens_per_profile,
                settings.runtime.real_run_limits.max_detail_opens_per_profile,
            ),
            "max_detail_opens_per_run": min(
                settings.hard_limits.max_detail_opens_per_run,
                settings.runtime.real_run_limits.max_detail_opens_per_run,
            ),
            "max_actions_per_run": settings.runtime.max_actions_per_run,
        }
    return {
        "max_cards_per_profile": settings.hard_limits.max_cards_per_profile,
        "max_detail_opens_per_profile": settings.hard_limits.max_detail_opens_per_profile,
        "max_detail_opens_per_run": settings.hard_limits.max_detail_opens_per_run,
        "max_actions_per_run": settings.runtime.max_actions_per_run,
    }


def print_runtime_boot_info(settings_path: Path, settings: SettingsConfig) -> None:
    limits = runtime_limits_snapshot(settings)
    print(f"Loaded settings from: {settings_path.resolve()}")
    print("Effective runtime:")
    print(f"- mode: {settings.runtime.mode}")
    print(f"- listing_source: {settings.runtime.listing_source}")
    print(f"- dry_run: {settings.runtime.dry_run}")
    print(
        "- limits: cards/profile={cards}, detail/profile={detail_profile}, detail/run={detail_run}, actions/run={actions}".format(
            cards=limits["max_cards_per_profile"],
            detail_profile=limits["max_detail_opens_per_profile"],
            detail_run=limits["max_detail_opens_per_run"],
            actions=limits["max_actions_per_run"],
        )
    )


def main() -> None:
    package_dir = Path(__file__).resolve().parent
    project_root = package_dir.parent
    load_default_env()
    load_dotenv(project_root)

    config_dir = package_dir / "config"
    settings_path = config_dir / "settings.yaml"

    settings = load_settings(config_dir)
    settings = apply_runtime_env_overrides(settings)
    print_runtime_boot_info(settings_path, settings)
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
