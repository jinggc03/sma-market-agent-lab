from __future__ import annotations

import os
import re
from random import uniform
from collections import Counter
from datetime import date, datetime, timezone
from html import unescape
from typing import Any
from urllib.parse import urljoin
from zoneinfo import ZoneInfo

import requests

from sma_insight_assistant.models import (
    AgentRunResult,
    Candidate,
    ProfileMetrics,
    ProfilesConfig,
    RunState,
    SearchProfile,
    SeenListingEntry,
    SeenListingsState,
    SettingsConfig,
)
from sma_insight_assistant.tools.computer import ActionBudgetExceeded, ComputerTool
from sma_insight_assistant.tools.filestore import FileStore


MOCK_PROFILE_LISTINGS: dict[str, list[dict[str, Any]]] = {
    "Audi A5 Sportback": [
        {
            "id": "sportback-001",
            "url": "https://example-marketplace.invalid/audi-a5-sportback-40-tfsi-2022-madrid-58500001-covo.aspx",
            "title": "Audi A5 Sportback 40 TFSI 2022",
            "price_eur": 32900,
            "year": 2022,
            "kilometers": 36000,
            "fuel": "Gasolina",
            "eco_label": "ECO",
            "location": "Madrid",
            "seller_type": "private",
            "condition_ok": True,
            "photo_style": "real",
            "text_style": "honest",
            "version_sellable": True,
        },
        {
            "id": "sportback-002",
            "url": "https://example-marketplace.invalid/audi-a5-sportback-35-tdi-2020-barcelona-58500002-covo.aspx",
            "title": "Audi A5 Sportback 35 TDI 2020",
            "price_eur": 31900,
            "year": 2020,
            "kilometers": 98000,
            "fuel": "Diesel",
            "eco_label": "",
            "location": "Barcelona",
            "seller_type": "private",
            "condition_ok": True,
            "photo_style": "real",
            "text_style": "neutral",
            "version_sellable": True,
        },
        {
            "id": "sportback-003",
            "url": "https://example-marketplace.invalid/audi-a5-sportback-45-tfsi-2021-valencia-58500003-covo.aspx",
            "title": "Audi A5 Sportback 45 TFSI quattro 2021",
            "price_eur": 35900,
            "year": 2021,
            "kilometers": 41000,
            "fuel": "Gasolina",
            "eco_label": "ECO",
            "location": "Valencia",
            "seller_type": "private",
            "condition_ok": True,
            "photo_style": "real",
            "text_style": "honest",
            "version_sellable": True,
        },
        {
            "id": "sportback-004",
            "url": "https://example-marketplace.invalid/audi-a5-sportback-40-tdi-2019-sevilla-58500004-covo.aspx",
            "title": "Audi A5 Sportback 40 TDI 2019",
            "price_eur": 27900,
            "year": 2019,
            "kilometers": 129000,
            "fuel": "Diesel",
            "eco_label": "ECO",
            "location": "Sevilla",
            "seller_type": "professional",
            "condition_ok": True,
            "photo_style": "stock",
            "text_style": "marketing",
            "version_sellable": True,
        },
        {
            "id": "sportback-005",
            "url": "https://example-marketplace.invalid/audi-a5-sportback-40-tfsi-2023-malaga-58500005-covo.aspx",
            "title": "Audi A5 Sportback 40 TFSI 2023",
            "price_eur": 40900,
            "year": 2023,
            "kilometers": 12000,
            "fuel": "Gasolina",
            "eco_label": "ECO",
            "location": "Malaga",
            "seller_type": "private",
            "condition_ok": True,
            "photo_style": "real",
            "text_style": "honest",
            "version_sellable": False,
        },
    ],
    "Audi A5 Coupe/Avant": [
        {
            "id": "coupe-001",
            "url": "https://example-marketplace.invalid/audi-a5-coupe-40-tfsi-2021-alicante-58501001-covo.aspx",
            "title": "Audi A5 Coupe 40 TFSI 2021",
            "price_eur": 30500,
            "year": 2021,
            "kilometers": 44000,
            "fuel": "Gasolina",
            "eco_label": "ECO",
            "location": "Alicante",
            "seller_type": "private",
            "condition_ok": True,
            "photo_style": "real",
            "text_style": "honest",
            "version_sellable": True,
        },
        {
            "id": "coupe-002",
            "url": "https://example-marketplace.invalid/audi-a5-coupe-35-tdi-2020-zaragoza-58501002-covo.aspx",
            "title": "Audi A5 Coupe 35 TDI 2020",
            "price_eur": 29900,
            "year": 2020,
            "kilometers": 92000,
            "fuel": "Diesel",
            "eco_label": "",
            "location": "Zaragoza",
            "seller_type": "pro_camuflado",
            "condition_ok": True,
            "photo_style": "real",
            "text_style": "neutral",
            "version_sellable": True,
        },
        {
            "id": "coupe-003",
            "url": "https://example-marketplace.invalid/audi-a5-coupe-40-tfsi-2022-bilbao-58501003-covo.aspx",
            "title": "Audi A5 Coupe 40 TFSI 2022",
            "price_eur": 31800,
            "year": 2022,
            "kilometers": 25000,
            "fuel": "Gasolina",
            "eco_label": "ECO",
            "location": "Bilbao",
            "seller_type": "private",
            "condition_ok": True,
            "photo_style": "real",
            "text_style": "honest",
            "version_sellable": True,
        },
        {
            "id": "coupe-004",
            "url": "https://example-marketplace.invalid/audi-a5-coupe-40-tfsi-2022-captcha-58501004-covo.aspx",
            "title": "Ups! Parece que algo no va bien...",
            "price_eur": 31000,
            "year": 2022,
            "kilometers": 29000,
            "fuel": "Gasolina",
            "eco_label": "ECO",
            "location": "Online",
            "seller_type": "private",
            "condition_ok": True,
            "photo_style": "real",
            "text_style": "neutral",
            "version_sellable": True,
            "page_marker": "captcha",
        },
    ],
}


class InsightAgent:
    def __init__(
        self,
        *,
        settings: SettingsConfig,
        profiles_config: ProfilesConfig,
        computer_tool: ComputerTool,
        file_store: FileStore,
    ) -> None:
        self.settings = settings
        self.profiles_config = profiles_config
        self.computer_tool = computer_tool
        self.file_store = file_store

    def run(self) -> AgentRunResult:
        seen_rel = self._state_relative(self.settings.paths.seen_listings_file)
        run_rel = self._state_relative(self.settings.paths.run_state_file)

        seen_state = self.file_store.load_seen_state(seen_rel)
        run_state = self.file_store.load_run_state(run_rel)

        selected_profiles = self.profiles_config.profiles
        if self.settings.runtime.mode == "real_run_safe":
            selected_profiles = selected_profiles[:2]
        execution_plan = self._build_execution_plan(selected_profiles)
        self._print_execution_plan(execution_plan)

        all_candidates: list[Candidate] = []
        profile_metrics: list[ProfileMetrics] = []
        discard_patterns_global: Counter[str] = Counter()
        block_events: list[dict[str, str]] = []

        detail_opens_this_run = 0
        blocks_this_run = 0
        llm_calls_total = 0
        run_stop_reason: str | None = None

        for profile in selected_profiles:
            metrics = ProfileMetrics(profile_name=profile.name)
            profile_limits = self._profile_limits(profile)
            profile_action_start = self.computer_tool.get_action_count()

            try:
                self.computer_tool.open_url(self.settings.marketplace_base_url)
                self._wait_human()
                self.computer_tool.click("accept-cookies-if-visible")
                self._wait_human()
                self.computer_tool.open_url(profile.search_url)
                self._wait_human()
            except ActionBudgetExceeded:
                run_stop_reason = "action_budget_exceeded"
                metrics.stop_reason = run_stop_reason
                metrics.actions_used = self.computer_tool.get_action_count() - profile_action_start
                profile_metrics.append(metrics)
                break

            listings, block_info = self._load_profile_cards(profile)
            if block_info is not None:
                blocks_this_run += 1
                metrics.blocked = True
                metrics.block_step = block_info["step"]
                metrics.stop_reason = "profile_stopped_due_to_block"
                self._track_discard(metrics, discard_patterns_global, "blocked_or_captcha")
                block_events.append(
                    {
                        "profile": profile.name,
                        "step": block_info["step"],
                        "reason": block_info["reason"],
                    }
                )
                metrics.actions_used = self.computer_tool.get_action_count() - profile_action_start
                profile_metrics.append(metrics)
                if blocks_this_run >= self.settings.hard_limits.stop_on_block_count:
                    run_stop_reason = "stop_on_block_count_reached"
                    break
                continue

            preselected_for_detail: list[tuple[int, dict[str, Any]]] = []
            for listing in listings[: profile_limits["max_cards_per_profile"]]:
                metrics.cards_reviewed += 1

                listing_id = self._stable_listing_id(listing)
                already_seen = listing_id in seen_state.seen_ids
                self._upsert_seen_listing(seen_state, listing)
                discard_reason = self._pre_filter_discard_reason(listing, already_seen=already_seen)
                if discard_reason:
                    self._append_seen_flag(seen_state, listing_id, discard_reason)
                    self._track_discard(metrics, discard_patterns_global, discard_reason)
                    continue

                if not self._should_open_detail(listing):
                    self._append_seen_flag(seen_state, listing_id, "weak_retail_signal")
                    self._track_discard(metrics, discard_patterns_global, "weak_retail_signal")
                    continue

                if self.settings.runtime.mode == "real_run_safe":
                    opening_score, llm_used = self._score_real_run_opening(listing)
                    llm_calls_total += int(llm_used)
                    preselected_for_detail.append((opening_score, listing))
                    continue

                if metrics.detail_opens >= profile_limits["max_detail_opens_per_profile"]:
                    metrics.stop_reason = "max_detail_opens_per_profile_reached"
                    break
                if detail_opens_this_run >= self._max_detail_opens_per_run():
                    metrics.stop_reason = "max_detail_opens_per_run_reached"
                    break

                try:
                    self.computer_tool.scroll(direction="down", amount=1)
                    self.computer_tool.click(f"open-card:{listing_id}")
                    self.computer_tool.open_url(str(listing.get("url", "")))
                    self._wait_human()
                except ActionBudgetExceeded:
                    run_stop_reason = "action_budget_exceeded"
                    metrics.stop_reason = run_stop_reason
                    break

                metrics.detail_opens += 1
                detail_opens_this_run += 1

                page_marker = str(listing.get("page_marker", ""))
                page_status = int(listing.get("status_code", 0)) if listing.get("status_code") else None
                if self.computer_tool.detect_block(
                    page_marker,
                    status_code=page_status,
                    url=str(listing.get("url", "")),
                ):
                    blocks_this_run += 1
                    metrics.blocked = True
                    metrics.block_step = "detail_open"
                    self._append_seen_flag(seen_state, listing_id, "blocked_or_captcha")
                    self._track_discard(metrics, discard_patterns_global, "blocked_or_captcha")
                    metrics.stop_reason = "profile_stopped_due_to_block"
                    block_events.append(
                        {
                            "profile": profile.name,
                            "step": "detail_open",
                            "reason": page_marker or f"http_{page_status}",
                        }
                    )
                    if blocks_this_run >= self.settings.hard_limits.stop_on_block_count:
                        run_stop_reason = "stop_on_block_count_reached"
                    break

                candidate, reason = self._evaluate_detail_listing(listing)
                if candidate is None:
                    self._append_seen_flag(seen_state, listing_id, reason)
                    self._track_discard(metrics, discard_patterns_global, reason)
                    continue

                all_candidates.append(candidate)
                metrics.candidates_found += 1

            if self.settings.runtime.mode == "real_run_safe" and run_stop_reason is None and not metrics.blocked:
                preselected_for_detail.sort(key=lambda item: item[0], reverse=True)
                if profile_limits["max_detail_opens_per_profile"] == 0:
                    for _, listing in preselected_for_detail[:1]:
                        listing_id = self._stable_listing_id(listing)
                        candidate, reason = self._build_listing_only_candidate(listing)
                        if candidate is None:
                            self._append_seen_flag(seen_state, listing_id, reason)
                            self._track_discard(metrics, discard_patterns_global, reason)
                            continue
                        all_candidates.append(candidate)
                        metrics.candidates_found += 1
                        self._append_seen_flag(seen_state, listing_id, "listing_only_shortlist")
                    if metrics.stop_reason is None:
                        metrics.stop_reason = "listing_only_mode"
                    metrics.actions_used = self.computer_tool.get_action_count() - profile_action_start
                    profile_metrics.append(metrics)
                    if run_stop_reason is not None:
                        break
                    continue

                for _, listing in preselected_for_detail:
                    if metrics.detail_opens >= profile_limits["max_detail_opens_per_profile"]:
                        metrics.stop_reason = "max_detail_opens_per_profile_reached"
                        break
                    if detail_opens_this_run >= self._max_detail_opens_per_run():
                        metrics.stop_reason = "max_detail_opens_per_run_reached"
                        break

                    listing_id = self._stable_listing_id(listing)
                    try:
                        self.computer_tool.scroll(direction="down", amount=1)
                        self.computer_tool.click(f"open-card:{listing_id}")
                        self.computer_tool.open_url(str(listing.get("url", "")))
                        self._wait_human()
                    except ActionBudgetExceeded:
                        run_stop_reason = "action_budget_exceeded"
                        metrics.stop_reason = run_stop_reason
                        break

                    metrics.detail_opens += 1
                    detail_opens_this_run += 1

                    page_marker = str(listing.get("page_marker", ""))
                    page_status = int(listing.get("status_code", 0)) if listing.get("status_code") else None
                    if self.computer_tool.detect_block(
                        page_marker,
                        status_code=page_status,
                        url=str(listing.get("url", "")),
                    ):
                        blocks_this_run += 1
                        metrics.blocked = True
                        metrics.block_step = "detail_open"
                        self._append_seen_flag(seen_state, listing_id, "blocked_or_captcha")
                        self._track_discard(metrics, discard_patterns_global, "blocked_or_captcha")
                        metrics.stop_reason = "profile_stopped_due_to_block"
                        block_events.append(
                            {
                                "profile": profile.name,
                                "step": "detail_open",
                                "reason": page_marker or f"http_{page_status}",
                            }
                        )
                        if blocks_this_run >= self.settings.hard_limits.stop_on_block_count:
                            run_stop_reason = "stop_on_block_count_reached"
                        break

                    candidate, reason = self._evaluate_detail_listing(listing)
                    if candidate is None:
                        self._append_seen_flag(seen_state, listing_id, reason)
                        self._track_discard(metrics, discard_patterns_global, reason)
                        continue

                    all_candidates.append(candidate)
                    metrics.candidates_found += 1

            metrics.actions_used = self.computer_tool.get_action_count() - profile_action_start
            profile_metrics.append(metrics)

            if run_stop_reason is not None:
                break

        latest_payload = self._build_latest_output(all_candidates)
        summary_table = self._build_summary_table(all_candidates)

        viability = "viable" if blocks_this_run == 0 else "viable_with_risk"
        fragile = "anti-bot/captcha detection and UI changes in result cards"
        report_markdown = self._build_run_report(
            profile_metrics=profile_metrics,
            discard_patterns=discard_patterns_global,
            viability=viability,
            fragile_component=fragile,
            total_cards=sum(metric.cards_reviewed for metric in profile_metrics),
            actions_total=self.computer_tool.get_action_count(),
            detail_opens_total=detail_opens_this_run,
            blocks_total=blocks_this_run,
            llm_calls_total=llm_calls_total,
            block_events=block_events,
            run_stop_reason=run_stop_reason,
        )

        run_state.runs += 1
        run_state.listings_seen_total += sum(metric.cards_reviewed for metric in profile_metrics)
        run_state.detail_opens_total += detail_opens_this_run
        run_state.block_count_total += blocks_this_run
        run_state.action_count_total += self.computer_tool.get_action_count()
        run_state.actions_used = self.computer_tool.get_action_count()
        run_state.last_run_at = datetime.now(timezone.utc).isoformat()
        run_state.last_stop_reason = run_stop_reason
        run_state.last_plan = execution_plan
        run_state.last_run_summary = {
            "profiles_executed": [metric.profile_name for metric in profile_metrics],
            "cards_reviewed": sum(metric.cards_reviewed for metric in profile_metrics),
            "detail_opens": detail_opens_this_run,
            "candidates": len(all_candidates),
            "blocks": blocks_this_run,
            "llm_calls_total": llm_calls_total,
            "actions_total": self.computer_tool.get_action_count(),
            "stop_reason": run_stop_reason,
            "discard_patterns": dict(discard_patterns_global),
        }

        self.file_store.save_seen_state(seen_rel, seen_state)
        self.file_store.save_run_state(run_rel, run_state)
        self.file_store.write_json(self._output_relative(self.settings.paths.latest_json_file), latest_payload)

        toon_payload = None
        if self.settings.runtime.enable_toon_output:
            toon_payload = self._build_toon_output(latest_payload)
            self.file_store.write_text(self._output_relative(self.settings.paths.latest_toon_file), toon_payload)

        self.file_store.write_text(self._output_relative(self.settings.paths.run_report_file), report_markdown)

        metrics_payload = {
            "mode": self.settings.runtime.mode,
            "listing_source": self.settings.runtime.listing_source,
            "actions_total": self.computer_tool.get_action_count(),
            "actions_used": self.computer_tool.get_action_count(),
            "action_budget": self.settings.runtime.max_actions_per_run,
            "cards_reviewed": sum(metric.cards_reviewed for metric in profile_metrics),
            "discarded": sum(metric.discarded for metric in profile_metrics),
            "discard_patterns": dict(discard_patterns_global),
            "automation_viability": viability,
            "fragile_component": fragile,
            "detail_opens": detail_opens_this_run,
            "blocks": blocks_this_run,
            "llm_calls_total": llm_calls_total,
            "stop_reason": run_stop_reason,
        }

        return AgentRunResult(
            plan=execution_plan,
            latest_json_payload=latest_payload,
            toon_payload=toon_payload,
            summary_table=summary_table,
            report_markdown=report_markdown,
            metrics=metrics_payload,
            profile_metrics=profile_metrics,
        )

    def _build_execution_plan(self, profiles: list[SearchProfile]) -> dict[str, Any]:
        if self.settings.runtime.mode == "real_run_safe":
            active_limits = {
                "max_cards_per_profile": min(
                    self.settings.hard_limits.max_cards_per_profile,
                    self.settings.runtime.real_run_limits.max_cards_per_profile,
                ),
                "max_detail_opens_per_profile": min(
                    self.settings.hard_limits.max_detail_opens_per_profile,
                    self.settings.runtime.real_run_limits.max_detail_opens_per_profile,
                ),
                "max_detail_opens_per_run": min(
                    self.settings.hard_limits.max_detail_opens_per_run,
                    self.settings.runtime.real_run_limits.max_detail_opens_per_run,
                ),
                "stop_on_block_count": self.settings.hard_limits.stop_on_block_count,
                "max_actions_per_run": self.settings.runtime.max_actions_per_run,
                "max_profiles_per_run": 2,
                "limits_source": "real_run_limits",
            }
        else:
            active_limits = {
                "max_cards_per_profile": self.settings.hard_limits.max_cards_per_profile,
                "max_detail_opens_per_profile": self.settings.hard_limits.max_detail_opens_per_profile,
                "max_detail_opens_per_run": self.settings.hard_limits.max_detail_opens_per_run,
                "stop_on_block_count": self.settings.hard_limits.stop_on_block_count,
                "max_actions_per_run": self.settings.runtime.max_actions_per_run,
                "limits_source": "hard_limits",
            }

        return {
            "mode": self.settings.runtime.mode,
            "listing_source": self.settings.runtime.listing_source,
            "profiles_to_execute": [profile.name for profile in profiles],
            "active_limits": active_limits,
            "selection_strategy": (
                "Open detail only when card score is high (brand/model + recency + eco/seller signals),"
                " then validate strict candidate rules on detail page."
            ),
            "anti_block_strategy": (
                "Human-like waits, sequential browsing, no Ctrl+F, no rapid back/forward,"
                " no multi-tab bursts, immediate stop on block signal."
            ),
            "outputs": [
                self.settings.paths.latest_json_file,
                self.settings.paths.latest_toon_file if self.settings.runtime.enable_toon_output else None,
                self.settings.paths.run_report_file,
            ],
            "manual_input_file": self.settings.runtime.manual_input_file,
            "stop_criteria": [
                "Per-profile card budget reached",
                "Per-profile detail-open budget reached",
                "Run detail-open budget reached",
                "Action budget reached",
                "Block count threshold reached",
            ],
        }

    def _print_execution_plan(self, plan: dict[str, Any]) -> None:
        print("PLAN BEFORE EXECUTION")
        print(f"- Mode: {plan['mode']}")
        print(f"- Listing source: {plan['listing_source']}")
        print(f"- Profiles: {', '.join(plan['profiles_to_execute'])}")
        limits = plan["active_limits"]
        print(
            "- Limits: cards/profile={cards}, detail/profile={detail_profile}, detail/run={detail_run}, "
            "actions/run={actions}, stop_on_blocks={blocks}".format(
                cards=limits["max_cards_per_profile"],
                detail_profile=limits["max_detail_opens_per_profile"],
                detail_run=limits["max_detail_opens_per_run"],
                actions=limits["max_actions_per_run"],
                blocks=limits["stop_on_block_count"],
            )
        )
        print(f"- Limits source: {limits['limits_source']}")
        if plan["mode"] == "real_run_safe":
            print(
                "- Real-safe limits: profiles/run={profiles}, cards/profile={cards}, detail/profile={detail}, detail/run={detail_run}".format(
                    profiles=limits["max_profiles_per_run"],
                    cards=limits["max_cards_per_profile"],
                    detail=limits["max_detail_opens_per_profile"],
                    detail_run=limits["max_detail_opens_per_run"],
                )
            )
        print(f"- Selection strategy: {plan['selection_strategy']}")
        print(f"- Anti-block strategy: {plan['anti_block_strategy']}")
        output_targets = [item for item in plan["outputs"] if item is not None]
        print(f"- Outputs: {', '.join(output_targets)}")
        if plan["listing_source"] == "manual_import":
            print(f"- Manual input file: {plan['manual_input_file']}")
        print(f"- Stop criteria: {', '.join(plan['stop_criteria'])}")
        print("EXECUTION START")

    def _profile_limits(self, profile: SearchProfile) -> dict[str, int]:
        max_cards = self.settings.hard_limits.max_cards_per_profile
        max_detail = self.settings.hard_limits.max_detail_opens_per_profile

        if self.settings.runtime.mode == "real_run_safe":
            max_cards = min(max_cards, self.settings.runtime.real_run_limits.max_cards_per_profile)
            max_detail = min(max_detail, self.settings.runtime.real_run_limits.max_detail_opens_per_profile)

        if profile.limits and profile.limits.max_cards_per_profile is not None:
            max_cards = min(max_cards, profile.limits.max_cards_per_profile)
        if profile.limits and profile.limits.max_detail_opens_per_profile is not None:
            max_detail = min(max_detail, profile.limits.max_detail_opens_per_profile)

        return {
            "max_cards_per_profile": max_cards,
            "max_detail_opens_per_profile": max_detail,
        }

    def _load_profile_cards(self, profile: SearchProfile) -> tuple[list[dict[str, Any]], dict[str, str] | None]:
        if self.settings.runtime.listing_source == "manual_import":
            return self._load_profile_cards_manual(profile)

        if self.settings.runtime.mode == "dry_run":
            return MOCK_PROFILE_LISTINGS.get(profile.name, []), None

        if self.settings.runtime.listing_source == "computer":
            return self._load_profile_cards_computer(profile)

        return self._load_profile_cards_real(profile)

    def _load_profile_cards_manual(self, profile: SearchProfile) -> tuple[list[dict[str, Any]], dict[str, str] | None]:
        payload = self.file_store.read_json(
            self.settings.runtime.manual_input_file,
            default={"profiles": {}},
        )
        profiles_payload = payload.get("profiles", {})
        if not isinstance(profiles_payload, dict):
            return [], {"step": "manual_import", "reason": "invalid_manual_input_format"}

        raw_cards = profiles_payload.get(profile.name, [])
        if not isinstance(raw_cards, list):
            return [], {"step": "manual_import", "reason": "invalid_manual_profile_cards"}

        cards = [card for card in raw_cards if isinstance(card, dict)]
        return cards[: self._profile_limits(profile)["max_cards_per_profile"]], None

    def _load_profile_cards_computer(self, profile: SearchProfile) -> tuple[list[dict[str, Any]], dict[str, str] | None]:
        payload = self.computer_tool.extract_listing_cards(
            profile_name=profile.name,
            source_url=profile.search_url,
            max_cards=self._profile_limits(profile)["max_cards_per_profile"],
        )
        cards = payload.get("cards", [])
        page_text = str(payload.get("page_text", ""))
        status_code = payload.get("status_code")
        current_url = str(payload.get("current_url", profile.search_url))

        if self.computer_tool.detect_block(page_text, status_code=status_code, url=current_url):
            return [], {"step": "listing_scan", "reason": "computer_source_blocked"}

        if not isinstance(cards, list):
            return [], {"step": "listing_scan", "reason": "invalid_cards_payload"}

        normalized_cards = [card for card in cards if isinstance(card, dict)]
        return normalized_cards[: self._profile_limits(profile)["max_cards_per_profile"]], None

    def _load_profile_cards_real(self, profile: SearchProfile) -> tuple[list[dict[str, Any]], dict[str, str] | None]:
        try:
            response = requests.get(
                profile.search_url,
                timeout=20,
                headers={
                    "User-Agent": (
                        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                        "AppleWebKit/537.36 (KHTML, like Gecko) "
                        "Chrome/120.0.0.0 Safari/537.36"
                    )
                },
            )
        except requests.RequestException as exc:
            return [], {"step": "listing_fetch", "reason": f"network_error:{type(exc).__name__}"}

        if self.computer_tool.detect_block(
            response.text,
            status_code=response.status_code,
            url=getattr(response, "url", profile.search_url),
        ):
            return [], {"step": "listing_fetch", "reason": f"http_{response.status_code}_or_captcha"}

        cards = self._extract_cards_from_html(response.text, profile.search_url)
        return cards[: self.settings.runtime.real_run_limits.max_cards_per_profile], None

    def _extract_cards_from_html(self, html: str, base_url: str) -> list[dict[str, Any]]:
        pattern = re.compile(r'<a[^>]+href="([^"]*?-covo\.aspx[^"]*)"[^>]*>(.*?)</a>', re.IGNORECASE | re.DOTALL)
        cards: list[dict[str, Any]] = []
        seen_urls: set[str] = set()

        for href, anchor_body in pattern.findall(html):
            absolute_url = urljoin(base_url, href)
            if absolute_url in seen_urls:
                continue
            seen_urls.add(absolute_url)

            title = self._normalize_text(anchor_body)
            if self.settings.search_profile.brand.lower() not in title.lower():
                continue
            if self.settings.search_profile.model.lower() not in title.lower():
                continue

            year = self._extract_year(title)
            card = {
                "id": self._stable_listing_id({"url": absolute_url}),
                "url": absolute_url,
                "title": title,
                "price_eur": self._extract_price(anchor_body),
                "year": year,
                "kilometers": self._extract_km(anchor_body),
                "fuel": self._extract_fuel(anchor_body),
                "eco_label": self._extract_eco(anchor_body),
                "location": "unknown",
                "seller_type": "unknown",
                "condition_ok": True,
                "photo_style": "unknown",
                "text_style": "unknown",
                "version_sellable": True,
            }
            cards.append(card)

        return cards

    def _pre_filter_discard_reason(self, listing: dict[str, Any], *, already_seen: bool) -> str | None:
        if already_seen:
            return "already_seen"

        eco_label = str(listing.get("eco_label", "")).upper()
        if not eco_label:
            return "eco_label_missing"

        seller_type = str(listing.get("seller_type", "")).lower()
        if seller_type in {"professional", "pro_camuflado", "dealer", "compraventa"}:
            return "seller_not_private"

        return None

    def _should_open_detail(self, listing: dict[str, Any]) -> bool:
        if self.settings.runtime.mode == "real_run_safe":
            return self._score_real_run_opening_heuristic(listing) >= 3

        current_year = date.today().year
        min_year = current_year - self.settings.search_profile.max_age_years
        year = int(listing.get("year", 0) or 0)
        eco_label = str(listing.get("eco_label", "")).upper()

        if year < min_year:
            return False
        if eco_label not in {label.upper() for label in self.settings.search_profile.eco_label}:
            return False

        return self._price_within_heuristic(
            year=year,
            kilometers=int(listing.get("kilometers", 0) or 0),
            price_eur=int(listing.get("price_eur", 0) or 0),
        )

    def _score_real_run_opening_heuristic(self, listing: dict[str, Any]) -> int:
        score = 0
        title = str(listing.get("title", "")).lower()
        if self.settings.search_profile.brand.lower() in title:
            score += 1
        if self.settings.search_profile.model.lower() in title:
            score += 1

        current_year = date.today().year
        year = int(listing.get("year", 0) or 0)
        if year >= current_year - self.settings.search_profile.max_age_years:
            score += 1

        eco_label = str(listing.get("eco_label", "")).upper()
        if eco_label in {label.upper() for label in self.settings.search_profile.eco_label}:
            score += 1

        seller_type = str(listing.get("seller_type", "")).lower()
        if seller_type == "private":
            score += 1
        return score

    def _score_real_run_opening(self, listing: dict[str, Any]) -> tuple[int, bool]:
        score = self._score_real_run_opening_heuristic(listing)
        llm_score = self._score_real_run_opening_with_llm(listing)
        if llm_score is None:
            return score, False
        return max(score, llm_score), True

    def _score_real_run_opening_with_llm(self, listing: dict[str, Any]) -> int | None:
        if not os.getenv("OPENAI_API_KEY"):
            return None

        try:
            from litellm import completion
        except Exception:
            return None

        prompt = (
            "Score this used-car listing for opening detail in real_run_safe mode. "
            "Return only one integer between 0 and 5.\n"
            f"Title: {listing.get('title', '')}\n"
            f"Year: {listing.get('year', 0)}\n"
            f"Price EUR: {listing.get('price_eur', 0)}\n"
            f"KM: {listing.get('kilometers', 0)}\n"
            f"ECO label: {listing.get('eco_label', '')}\n"
            f"Seller type: {listing.get('seller_type', '')}\n"
        )

        try:
            response = completion(
                model=self.settings.llm_model,
                messages=[{"role": "user", "content": prompt}],
                max_tokens=3,
                temperature=0,
            )
            raw = response["choices"][0]["message"]["content"]
            score = int(str(raw).strip().split()[0])
            return max(0, min(5, score))
        except Exception:
            return None

    def _evaluate_detail_listing(self, listing: dict[str, Any]) -> tuple[Candidate | None, str]:
        title = str(listing.get("title", ""))
        brand = self.settings.search_profile.brand.lower()
        model = self.settings.search_profile.model.lower()
        title_lower = title.lower()

        if brand not in title_lower or model not in title_lower:
            return None, "brand_model_mismatch"

        current_year = date.today().year
        max_age = self.settings.search_profile.max_age_years
        year = int(listing.get("year", 0) or 0)
        if year < current_year - max_age:
            return None, "too_old"

        eco_label = str(listing.get("eco_label", "")).upper()
        if not eco_label:
            return None, "eco_label_missing"
        if eco_label not in {label.upper() for label in self.settings.search_profile.eco_label}:
            return None, "eco_label_not_allowed"

        seller_type = str(listing.get("seller_type", "")).lower()
        if seller_type != "private":
            return None, "seller_not_private"

        if not bool(listing.get("condition_ok", False)):
            return None, "poor_condition"

        if str(listing.get("photo_style", "")).lower() in {"stock", "campa"}:
            return None, "non_authentic_photos"

        if str(listing.get("text_style", "")).lower() == "marketing":
            return None, "marketing_text"

        if not bool(listing.get("version_sellable", False)):
            return None, "version_low_liquidity"

        price_eur = int(listing.get("price_eur", 0) or 0)
        kilometers = int(listing.get("kilometers", 0) or 0)
        if price_eur <= 0:
            return None, "price_missing"
        if not self._price_within_heuristic(year=year, kilometers=kilometers, price_eur=price_eur):
            return None, "price_not_competitive"

        if not self._kilometers_within_heuristic(year=year, kilometers=kilometers):
            return None, "kilometers_too_high"

        short_notes = (
            "Private seller, ECO/CERO compliant, year/km ratio inside resale heuristic,"
            " and listing content appears authentic."
        )
        candidate = Candidate(
            listing_id=self._stable_listing_id(listing),
            url=str(listing.get("url", "")),
            title=title,
            price_eur=price_eur,
            year=year,
            kilometers=kilometers,
            fuel=str(listing.get("fuel", "")),
            eco_label=eco_label,
            location=str(listing.get("location", "")),
            seller_type="private",
            short_notes=short_notes,
        )
        return candidate, "accepted"

    def _build_listing_only_candidate(self, listing: dict[str, Any]) -> tuple[Candidate | None, str]:
        eco_label = str(listing.get("eco_label", "")).upper()
        if not eco_label:
            return None, "eco_label_missing"

        price_eur = int(listing.get("price_eur", 0) or 0)
        if price_eur <= 0:
            return None, "price_missing"

        candidate = Candidate(
            listing_id=self._stable_listing_id(listing),
            url=str(listing.get("url", "")),
            title=str(listing.get("title", "")),
            price_eur=price_eur,
            year=int(listing.get("year", 0) or 0),
            kilometers=int(listing.get("kilometers", 0) or 0),
            fuel=str(listing.get("fuel", "")),
            eco_label=eco_label,
            location=str(listing.get("location", "")),
            seller_type="private",
            short_notes=(
                "Listing-only shortlist: high-score card in real_run_safe with detail openings disabled."
            ),
        )
        return candidate, "accepted"

    def _upsert_seen_listing(self, seen_state: SeenListingsState, listing: dict[str, Any]) -> None:
        listing_id = self._stable_listing_id(listing)
        captured_at = self._captured_date()

        price = int(listing.get("price_eur", 0) or 0)
        km = int(listing.get("kilometers", 0) or 0)
        year = int(listing.get("year", 0) or 0)
        title = str(listing.get("title", "")).strip() or None
        location = str(listing.get("location", "")).strip() or None

        normalized_price = price if price > 0 else None
        normalized_km = km if km > 0 else None
        normalized_year = year if year > 0 else None

        if listing_id not in seen_state.seen_ids:
            seen_state.seen_ids.append(listing_id)

        existing = seen_state.listings.get(listing_id)
        if existing is None:
            seen_state.listings[listing_id] = SeenListingEntry(
                first_seen=captured_at,
                last_seen=captured_at,
                last_price_eur=normalized_price,
                last_title=title,
                last_km=normalized_km,
                last_year=normalized_year,
                last_location=location,
                flags=[],
            )
            return

        previous_price = existing.last_price_eur
        existing.last_seen = captured_at
        if normalized_price is not None:
            if previous_price is not None and normalized_price < previous_price:
                self._append_seen_flag(seen_state, listing_id, "price_drop")
            existing.last_price_eur = normalized_price
        if title is not None:
            existing.last_title = title
        if normalized_km is not None:
            existing.last_km = normalized_km
        if normalized_year is not None:
            existing.last_year = normalized_year
        if location is not None:
            existing.last_location = location

    def _append_seen_flag(self, seen_state: SeenListingsState, listing_id: str, flag: str) -> None:
        entry = seen_state.listings.get(listing_id)
        if entry is None:
            return
        if flag and flag not in entry.flags:
            entry.flags.append(flag)

    def _price_within_heuristic(self, *, year: int, kilometers: int, price_eur: int) -> bool:
        current_year = date.today().year
        age = max(1, current_year - year)
        base_price = 52000
        yearly_depreciation = 2800 * age
        km_penalty = int(kilometers * 0.02)
        fair_price = max(14000, base_price - yearly_depreciation - km_penalty)
        return price_eur <= fair_price

    def _kilometers_within_heuristic(self, *, year: int, kilometers: int) -> bool:
        current_year = date.today().year
        age = max(1, current_year - year)
        threshold = age * 22000
        return kilometers <= threshold

    def _build_latest_output(self, candidates: list[Candidate]) -> dict[str, Any]:
        return {
            "source": self.settings.source,
            "role": self.settings.role,
            "search_profile": {
                "brand": self.settings.search_profile.brand,
                "model": self.settings.search_profile.model,
                "max_age_years": self.settings.search_profile.max_age_years,
                "eco_label": self.settings.search_profile.eco_label,
                "seller_type": self.settings.search_profile.seller_type,
            },
            "captured_at": self._captured_date(),
            "candidates": [
                {
                    "url": candidate.url,
                    "title": candidate.title,
                    "price_eur": candidate.price_eur,
                    "year": candidate.year,
                    "kilometers": candidate.kilometers,
                    "fuel": candidate.fuel,
                    "eco_label": candidate.eco_label,
                    "location": candidate.location,
                    "seller_type": candidate.seller_type,
                    "short_notes": candidate.short_notes,
                }
                for candidate in candidates
            ],
        }

    def _build_toon_output(self, latest_payload: dict[str, Any]) -> str:
        lines = [
            f"source: {self.settings.source}",
            f"role: {self.settings.role}",
            f"captured_at: {latest_payload['captured_at']}",
            "candidates:",
        ]

        for candidate in latest_payload["candidates"]:
            lines.append(
                "- title={title}; price_eur={price}; year={year}; kilometers={km}; "
                "eco_label={eco}; location={location}; url={url}".format(
                    title=candidate["title"],
                    price=candidate["price_eur"],
                    year=candidate["year"],
                    km=candidate["kilometers"],
                    eco=candidate["eco_label"],
                    location=candidate["location"],
                    url=candidate["url"],
                )
            )

        return "\n".join(lines) + "\n"

    def _build_summary_table(self, candidates: list[Candidate]) -> str:
        if not candidates:
            return "| title | price_eur | year | km | eco | location |\n|---|---:|---:|---:|---|---|\n| No candidates | - | - | - | - | - |"

        header = "| title | price_eur | year | km | eco | location |"
        separator = "|---|---:|---:|---:|---|---|"
        rows = [
            f"| {candidate.title} | {candidate.price_eur} | {candidate.year} | {candidate.kilometers} | {candidate.eco_label} | {candidate.location} |"
            for candidate in candidates
        ]
        return "\n".join([header, separator, *rows])

    def _build_run_report(
        self,
        *,
        profile_metrics: list[ProfileMetrics],
        discard_patterns: Counter[str],
        viability: str,
        fragile_component: str,
        total_cards: int,
        actions_total: int,
        detail_opens_total: int,
        blocks_total: int,
        llm_calls_total: int,
        block_events: list[dict[str, str]],
        run_stop_reason: str | None,
    ) -> str:
        total_discarded = sum(metric.discarded for metric in profile_metrics)
        lines = [
            "# Run Report",
            "",
            "## Mandatory summary",
            f"- Cards reviewed: {total_cards}",
            f"- Discarded: {total_discarded}",
            f"- Viability for daily automation: {viability}",
            f"- Most fragile area: {fragile_component}",
            "",
            "## Runtime observability",
            f"- Mode: {self.settings.runtime.mode}",
            f"- listing_source: {self.settings.runtime.listing_source}",
            f"- actions_used: {actions_total}/{self.settings.runtime.max_actions_per_run}",
            f"- cards_scanned_total: {total_cards}",
            f"- details_opened_total: {detail_opens_total}",
            f"- block_count: {blocks_total}",
            f"- llm_calls_total: {llm_calls_total}",
            f"- Stop reason: {run_stop_reason or 'completed'}",
            "",
            "## Discard patterns",
        ]
        if self.settings.runtime.listing_source == "manual_import":
            lines.insert(11, f"- manual_input_file: {self.settings.runtime.manual_input_file}")

        if discard_patterns:
            for reason, count in discard_patterns.most_common():
                lines.append(f"- {reason}: {count}")
        else:
            lines.append("- none")

        lines.extend(["", "## Block events (step/state)"])
        if block_events:
            where_blocked = ", ".join(sorted({event["step"] for event in block_events}))
            lines.append(f"- where_blocked: {where_blocked}")
            for event in block_events:
                lines.append(
                    f"- profile={event['profile']}, step={event['step']}, reason={event['reason']}"
                )
        else:
            lines.append("- none")

        lines.extend(["", "## Per-profile metrics"])
        for metric in profile_metrics:
            lines.append(
                f"- {metric.profile_name}: cards={metric.cards_reviewed}, details={metric.detail_opens},"
                f" candidates={metric.candidates_found}, discarded={metric.discarded}, blocked={metric.blocked},"
                f" block_step={metric.block_step or 'n/a'}, actions={metric.actions_used},"
                f" stop_reason={metric.stop_reason or 'completed'}"
            )

        lines.append("")
        lines.append("## Anti-block notes")
        lines.append("- No Ctrl+F used")
        lines.append("- No repeated back/forward loops")
        lines.append("- Sequential single-tab navigation")

        return "\n".join(lines) + "\n"

    def _track_discard(self, metrics: ProfileMetrics, global_counter: Counter[str], reason: str) -> None:
        metrics.discarded += 1
        metrics.discard_patterns[reason] = metrics.discard_patterns.get(reason, 0) + 1
        global_counter[reason] += 1

    def _max_detail_opens_per_run(self) -> int:
        if self.settings.runtime.mode == "real_run_safe":
            return min(
                self.settings.hard_limits.max_detail_opens_per_run,
                self.settings.runtime.real_run_limits.max_detail_opens_per_run,
            )
        return self.settings.hard_limits.max_detail_opens_per_run

    def _wait_human(self) -> None:
        if self.settings.runtime.mode == "real_run_safe":
            self.computer_tool.wait(seconds=round(uniform(0.8, 2.5), 2))
            return
        self.computer_tool.wait()

    def _captured_date(self) -> str:
        tz = ZoneInfo(self.settings.runtime.captured_at_timezone)
        return datetime.now(tz).date().isoformat()

    def _extract_year(self, text: str) -> int:
        year_match = re.search(r"\b(20\d{2})\b", text)
        return int(year_match.group(1)) if year_match else 0

    def _extract_price(self, text: str) -> int:
        match = re.search(r"([0-9]{1,3}(?:[\.,][0-9]{3})+)\s*€", text)
        if not match:
            return 0
        return int(match.group(1).replace(".", "").replace(",", ""))

    def _extract_km(self, text: str) -> int:
        match = re.search(r"([0-9]{1,3}(?:[\.,][0-9]{3})+)\s*km", text.lower())
        if not match:
            return 0
        return int(match.group(1).replace(".", "").replace(",", ""))

    def _extract_eco(self, text: str) -> str:
        upper = text.upper()
        if "CERO" in upper:
            return "CERO"
        if "ECO" in upper:
            return "ECO"
        return ""

    def _extract_fuel(self, text: str) -> str:
        lowered = text.lower()
        if "diesel" in lowered:
            return "Diesel"
        if "hibrid" in lowered:
            return "Hybrid"
        if "electrico" in lowered:
            return "Electric"
        return "Gasolina"

    def _normalize_text(self, text: str) -> str:
        cleaned = re.sub(r"<[^>]+>", " ", text)
        cleaned = unescape(cleaned)
        cleaned = re.sub(r"\s+", " ", cleaned)
        return cleaned.strip()

    def _stable_listing_id(self, listing: dict[str, Any]) -> str:
        explicit = str(listing.get("id", ""))
        if explicit:
            return explicit

        url = str(listing.get("url", ""))
        match = re.search(r"-(\d+)-covo\.aspx", url)
        if match:
            return match.group(1)
        return url

    def _state_relative(self, file_name: str) -> str:
        return f"{self.settings.paths.state_dir}/{file_name}"

    def _output_relative(self, file_name: str) -> str:
        return f"{self.settings.paths.output_dir}/{file_name}"
