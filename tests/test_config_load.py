import os
from pathlib import Path

from sma_insight_assistant.main import (
    initialize_state_files,
    load_profiles,
    load_settings,
    print_runtime_boot_info,
    runtime_limits_snapshot,
)
from sma_insight_assistant.models import RuntimeConfig
from sma_insight_assistant.tools.filestore import FileStore

os.environ.setdefault("MARKETPLACE_SOURCE_NAME", "marketplace")
os.environ.setdefault("MARKETPLACE_BASE_URL", "https://example-marketplace.invalid")
os.environ.setdefault(
    "MARKETPLACE_A5_SPORTBACK_URL",
    "https://example-marketplace.invalid/search/audi-a5-sportback",
)
os.environ.setdefault(
    "MARKETPLACE_A5_COUPE_URL",
    "https://example-marketplace.invalid/search/audi-a5-coupe",
)


def test_load_config_files() -> None:
    config_dir = Path(__file__).resolve().parents[1] / "sma_insight_assistant" / "config"

    settings = load_settings(config_dir)
    profiles = load_profiles(config_dir)

    assert settings.llm_model == "gpt-5-mini"
    assert settings.hard_limits.max_cards_per_profile == 30
    assert settings.runtime.max_actions_per_run == 150
    assert settings.runtime.mode == "dry_run"
    assert settings.runtime.listing_source == "computer"
    assert settings.runtime.manual_input_file == "input/manual_listings.json"
    assert settings.runtime.real_run_limits.max_cards_per_profile == 10
    assert settings.runtime.real_run_limits.max_detail_opens_per_profile == 0
    assert settings.runtime.real_run_limits.max_detail_opens_per_run == 0
    assert len(profiles.profiles) >= 2


def test_initialize_state_creates_files(tmp_path: Path) -> None:
    settings = load_settings(Path(__file__).resolve().parents[1] / "sma_insight_assistant" / "config")
    file_store = FileStore(base_dir=tmp_path)

    seen_path, run_path = initialize_state_files(settings, file_store)

    assert seen_path.exists()
    assert run_path.exists()
    seen_text = seen_path.read_text(encoding="utf-8")
    run_text = run_path.read_text(encoding="utf-8")
    assert '"listings"' in seen_text
    assert '"action_count_total"' in run_text
    assert '"actions_used"' in run_text


def test_runtime_config_dry_run_true_forces_simulated_mode() -> None:
    runtime = RuntimeConfig.model_validate(
        {
            "mode": "real_run_safe",
            "dry_run": True,
            "max_actions_per_run": 150,
        }
    )
    assert runtime.mode == "dry_run"
    assert runtime.dry_run is True
    assert runtime.listing_source == "http_fetch"


def test_runtime_limits_snapshot_uses_real_run_limits() -> None:
    settings = load_settings(Path(__file__).resolve().parents[1] / "sma_insight_assistant" / "config")
    settings.runtime = RuntimeConfig.model_validate(
        {
            **settings.runtime.model_dump(),
            "mode": "real_run_safe",
            "dry_run": False,
            "max_actions_per_run": 100,
        }
    )
    limits = runtime_limits_snapshot(settings)
    assert limits["max_cards_per_profile"] == 10
    assert limits["max_detail_opens_per_profile"] == 0
    assert limits["max_detail_opens_per_run"] == 0
    assert limits["max_actions_per_run"] == 100


def test_print_runtime_boot_info_shows_effective_runtime(capsys) -> None:
    config_dir = Path(__file__).resolve().parents[1] / "sma_insight_assistant" / "config"
    settings = load_settings(config_dir)
    settings.runtime = RuntimeConfig.model_validate(
        {
            **settings.runtime.model_dump(),
            "mode": "real_run_safe",
            "dry_run": False,
        }
    )

    print_runtime_boot_info(config_dir / "settings.yaml", settings)
    output = capsys.readouterr().out

    assert "Loaded settings from:" in output
    assert "- mode: real_run_safe" in output
    assert "- listing_source: computer" in output
    assert "- dry_run: False" in output
