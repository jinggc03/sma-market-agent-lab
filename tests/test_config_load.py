from pathlib import Path

from sma_insight_assistant.main import initialize_state_files, load_profiles, load_settings
from sma_insight_assistant.tools.filestore import FileStore


def test_load_config_files() -> None:
    config_dir = Path(__file__).resolve().parents[1] / "sma_insight_assistant" / "config"

    settings = load_settings(config_dir)
    profiles = load_profiles(config_dir)

    assert settings.llm_model == "gpt-5-mini"
    assert settings.hard_limits.max_cards_per_profile == 30
    assert settings.runtime.max_actions_per_run == 150
    assert settings.runtime.mode == "dry_run"
    assert settings.runtime.real_run_limits.max_cards_per_profile == 10
    assert settings.runtime.real_run_limits.max_detail_opens_per_profile == 1
    assert settings.runtime.real_run_limits.max_detail_opens_per_run == 2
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
