import copy
import json
import os
from datetime import datetime as real_datetime
from pathlib import Path
from types import SimpleNamespace

from sma_insight_assistant.agents import insight_agent as insight_agent_module
from sma_insight_assistant.agents.insight_agent import InsightAgent
from sma_insight_assistant.main import initialize_state_files, load_profiles, load_settings
from sma_insight_assistant.tools.computer import ComputerTool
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


def _build_agent(tmp_path: Path) -> tuple[InsightAgent, FileStore, object]:
    settings = load_settings(Path(__file__).resolve().parents[1] / "sma_insight_assistant" / "config")
    profiles = load_profiles(Path(__file__).resolve().parents[1] / "sma_insight_assistant" / "config")

    file_store = FileStore(base_dir=tmp_path)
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
    return agent, file_store, settings


def test_agent_outputs_and_state_updates(tmp_path: Path, capsys) -> None:
    agent, _, settings = _build_agent(tmp_path)

    result = agent.run()
    stdout = capsys.readouterr().out

    assert "PLAN BEFORE EXECUTION" in stdout
    assert "EXECUTION START" in stdout
    assert stdout.index("PLAN BEFORE EXECUTION") < stdout.index("EXECUTION START")

    assert result.latest_json_payload["source"] == "marketplace"
    assert result.latest_json_payload["role"] == "premium_car_hunter"
    assert isinstance(result.latest_json_payload["candidates"], list)
    assert result.toon_payload is not None

    run_state_path = tmp_path / settings.paths.state_dir / settings.paths.run_state_file
    seen_state_path = tmp_path / settings.paths.state_dir / settings.paths.seen_listings_file

    run_state_text = run_state_path.read_text(encoding="utf-8")
    seen_state_text = seen_state_path.read_text(encoding="utf-8")

    assert '"runs": 1' in run_state_text
    assert '"action_count_total"' in run_state_text
    assert '"actions_used"' in run_state_text
    assert '"listings"' in seen_state_text


def test_seen_listings_updates_first_last_price(monkeypatch, tmp_path: Path) -> None:
    scenario = copy.deepcopy(insight_agent_module.MOCK_PROFILE_LISTINGS)
    scenario["Audi A5 Sportback"][0]["price_eur"] = 32900
    monkeypatch.setattr(insight_agent_module, "MOCK_PROFILE_LISTINGS", scenario)

    agent, _, settings = _build_agent(tmp_path)
    monkeypatch.setattr(agent, "_captured_date", lambda: "2026-02-07")
    agent.run()

    scenario2 = copy.deepcopy(scenario)
    scenario2["Audi A5 Sportback"][0]["price_eur"] = 31900
    monkeypatch.setattr(insight_agent_module, "MOCK_PROFILE_LISTINGS", scenario2)

    agent2, _, _ = _build_agent(tmp_path)
    monkeypatch.setattr(agent2, "_captured_date", lambda: "2026-02-08")
    agent2.run()

    seen_state_path = tmp_path / settings.paths.state_dir / settings.paths.seen_listings_file
    payload = json.loads(seen_state_path.read_text(encoding="utf-8"))
    entry = payload["listings"]["sportback-001"]

    assert entry["first_seen"] == "2026-02-07"
    assert entry["last_seen"] == "2026-02-08"
    assert entry["last_price_eur"] == 31900
    assert "price_drop" in entry["flags"]


def test_action_budget_stops_run(tmp_path: Path) -> None:
    agent, _, settings = _build_agent(tmp_path)
    agent.settings.runtime.max_actions_per_run = 4
    agent.computer_tool.max_actions_per_run = 4

    result = agent.run()

    run_state_path = tmp_path / settings.paths.state_dir / settings.paths.run_state_file
    run_state_payload = json.loads(run_state_path.read_text(encoding="utf-8"))

    assert result.metrics["stop_reason"] == "action_budget_exceeded"
    assert result.metrics["actions_total"] == 4
    assert run_state_payload["actions_used"] == 4


def test_block_detection_patterns_and_status() -> None:
    tool = ComputerTool()
    assert tool.detect_block("Ups! Parece que algo no va bien...")
    assert tool.detect_block("Algo en tu navegador nos hizo pensar que eres un bot")
    assert tool.detect_block("", status_code=403)


def test_real_run_safe_state_transition_with_block(monkeypatch, tmp_path: Path) -> None:
    agent, _, _ = _build_agent(tmp_path)
    agent.settings.runtime.mode = "real_run_safe"
    agent.settings.runtime.dry_run = False
    agent.settings.runtime.listing_source = "http_fetch"
    agent.settings.runtime.max_actions_per_run = 100
    agent.settings.hard_limits.stop_on_block_count = 1
    agent.computer_tool.max_actions_per_run = 100

    responses = [
        SimpleNamespace(
            status_code=200,
            text=(
                '<a href="/audi-a5-sportback-40-tfsi-2023-madrid-11111111-covo.aspx">'
                "Audi A5 Sportback 2023 ECO</a>"
            ),
            url="https://www.marketplace/search-ok",
        ),
        SimpleNamespace(
            status_code=403,
            text="Ups! Parece que algo no va bien... captcha",
            url="https://www.marketplace/captcha",
        ),
    ]

    def fake_get(*_args, **_kwargs):
        return responses.pop(0)

    monkeypatch.setattr("sma_insight_assistant.agents.insight_agent.requests.get", fake_get)

    result = agent.run()

    assert result.metrics["mode"] == "real_run_safe"
    assert result.plan["active_limits"]["limits_source"] == "real_run_limits"
    assert result.metrics["blocks"] >= 1
    assert result.metrics["stop_reason"] == "stop_on_block_count_reached"

    for metric in result.profile_metrics:
        assert metric.detail_opens <= 1


def test_real_run_safe_uses_conservative_limits(monkeypatch, tmp_path: Path) -> None:
    agent, _, _ = _build_agent(tmp_path)
    agent.settings.runtime.mode = "real_run_safe"
    agent.settings.runtime.dry_run = False
    agent.settings.runtime.listing_source = "http_fetch"
    agent.settings.hard_limits.max_cards_per_profile = 50
    agent.settings.hard_limits.max_detail_opens_per_profile = 5
    agent.settings.hard_limits.max_detail_opens_per_run = 10
    agent.settings.runtime.real_run_limits.max_cards_per_profile = 10
    agent.settings.runtime.real_run_limits.max_detail_opens_per_profile = 1
    agent.settings.runtime.real_run_limits.max_detail_opens_per_run = 2
    agent.settings.runtime.max_actions_per_run = 100
    agent.computer_tool.max_actions_per_run = 100

    third_profile = copy.deepcopy(agent.profiles_config.profiles[0])
    third_profile.name = "Audi A5 Extra Profile"
    third_profile.search_url = "https://www.marketplace/audi-a5-extra.htm"
    agent.profiles_config.profiles.append(third_profile)

    call_counter = {"count": 0}

    def build_html(offset: int) -> str:
        anchors = []
        for i in range(12):
            listing_id = offset + i
            anchors.append(
                (
                    f'<a href="/audi-a5-sportback-40-tfsi-2023-madrid-{listing_id}-covo.aspx">'
                    f"Audi A5 Sportback 2023 ECO {32_000 + i} € {20_000 + i} km ECO Madrid</a>"
                )
            )
        return "".join(anchors)

    def fake_get(*_args, **_kwargs):
        call_counter["count"] += 1
        html = build_html(call_counter["count"] * 10000000)
        return SimpleNamespace(status_code=200, text=html, url="https://www.marketplace/results")

    monkeypatch.setattr("sma_insight_assistant.agents.insight_agent.requests.get", fake_get)

    result = agent.run()

    assert result.plan["active_limits"]["limits_source"] == "real_run_limits"
    assert len(result.profile_metrics) == 2
    assert result.metrics["cards_reviewed"] <= 20
    assert result.metrics["detail_opens"] <= 2
    for metric in result.profile_metrics:
        assert metric.cards_reviewed <= 10
        assert metric.detail_opens <= 1


def test_manual_import_listing_source_scans_without_opening_detail(tmp_path: Path) -> None:
    agent, file_store, settings = _build_agent(tmp_path)
    agent.settings.runtime.mode = "real_run_safe"
    agent.settings.runtime.dry_run = False
    agent.settings.runtime.listing_source = "manual_import"
    agent.settings.runtime.real_run_limits.max_cards_per_profile = 10
    agent.settings.runtime.real_run_limits.max_detail_opens_per_profile = 0
    agent.settings.runtime.real_run_limits.max_detail_opens_per_run = 0

    manual_payload = {
        "profiles": {
            "Audi A5 Sportback": [
                {
                    "id": "manual-001",
                    "url": "https://example.local/manual-001",
                    "title": "Audi A5 Sportback 40 TFSI 2022",
                    "price_eur": 32000,
                    "year": 2022,
                    "kilometers": 31000,
                    "fuel": "Gasolina",
                    "eco_label": "ECO",
                    "location": "Madrid",
                    "seller_type": "private",
                    "condition_ok": True,
                    "photo_style": "real",
                    "text_style": "honest",
                    "version_sellable": True,
                }
            ],
            "Audi A5 Coupe/Avant": [
                {
                    "id": "manual-002",
                    "url": "https://example.local/manual-002",
                    "title": "Audi A5 Coupe 40 TFSI 2021",
                    "price_eur": 30500,
                    "year": 2021,
                    "kilometers": 42000,
                    "fuel": "Gasolina",
                    "eco_label": "ECO",
                    "location": "Valencia",
                    "seller_type": "private",
                    "condition_ok": True,
                    "photo_style": "real",
                    "text_style": "honest",
                    "version_sellable": True,
                }
            ],
        }
    }
    file_store.write_json(agent.settings.runtime.manual_input_file, manual_payload)

    result = agent.run()

    assert result.metrics["mode"] == "real_run_safe"
    assert result.metrics["listing_source"] == "manual_import"
    assert result.metrics["cards_reviewed"] == 2
    assert result.metrics["detail_opens"] == 0
    assert result.metrics["blocks"] == 0

    for metric in result.profile_metrics:
        assert metric.detail_opens == 0

    seen_state_path = tmp_path / settings.paths.state_dir / settings.paths.seen_listings_file
    payload = json.loads(seen_state_path.read_text(encoding="utf-8"))
    assert "manual-001" in payload["seen_ids"]
    assert "manual-002" in payload["seen_ids"]


def test_captured_date_uses_europe_madrid(monkeypatch, tmp_path: Path) -> None:
    class FakeDateTime:
        @staticmethod
        def now(tz=None):
            assert str(tz) == "Europe/Madrid"
            return real_datetime(2026, 2, 7, 23, 30, tzinfo=tz)

    monkeypatch.setattr(insight_agent_module, "datetime", FakeDateTime)

    agent, _, _ = _build_agent(tmp_path)
    assert agent._captured_date() == "2026-02-07"


def test_llm_calls_total_increments_when_llm_scoring_is_used(monkeypatch, tmp_path: Path) -> None:
    agent, _, _ = _build_agent(tmp_path)
    agent.settings.runtime.mode = "real_run_safe"
    agent.settings.runtime.dry_run = False
    agent.settings.runtime.listing_source = "http_fetch"
    agent.settings.runtime.real_run_limits.max_cards_per_profile = 2
    agent.settings.runtime.real_run_limits.max_detail_opens_per_profile = 1
    agent.settings.runtime.real_run_limits.max_detail_opens_per_run = 1
    agent.settings.runtime.max_actions_per_run = 100
    agent.computer_tool.max_actions_per_run = 100

    monkeypatch.setattr(
        agent,
        "_score_real_run_opening_with_llm",
        lambda _listing: 5,
    )

    html = "".join(
        [
            '<a href="/audi-a5-sportback-40-tfsi-2023-madrid-90000001-covo.aspx">Audi A5 Sportback 2023 ECO 32000 € 25000 km ECO Madrid</a>',
            '<a href="/audi-a5-sportback-40-tfsi-2022-madrid-90000002-covo.aspx">Audi A5 Sportback 2022 ECO 31500 € 30000 km ECO Madrid</a>',
        ]
    )

    responses = [
        SimpleNamespace(status_code=200, text=html, url="https://www.marketplace/results"),
        SimpleNamespace(status_code=403, text="captcha", url="https://www.marketplace/captcha"),
    ]

    def fake_get(*_args, **_kwargs):
        return responses.pop(0)

    monkeypatch.setattr("sma_insight_assistant.agents.insight_agent.requests.get", fake_get)

    result = agent.run()

    assert result.metrics["llm_calls_total"] > 0
    assert "llm_calls_total:" in result.report_markdown
