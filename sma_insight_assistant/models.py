from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field, model_validator


class SearchProfileConfig(BaseModel):
    brand: str = "Audi"
    model: str = "A5"
    max_age_years: int = Field(default=5, gt=0)
    eco_label: list[str] = Field(default_factory=lambda: ["ECO", "CERO"])
    seller_type: str = "private_only"


class HardLimitsConfig(BaseModel):
    max_cards_per_profile: int = Field(default=30, gt=0)
    max_detail_opens_per_profile: int = Field(default=2, gt=0)
    max_detail_opens_per_run: int = Field(default=6, gt=0)
    stop_on_block_count: int = Field(default=2, gt=0)


class RuntimeConfig(BaseModel):
    mode: Literal["dry_run", "real_run_safe"] = "dry_run"
    listing_source: Literal["computer", "http_fetch"] | None = None
    dry_run: bool = True
    min_wait_seconds: float = Field(default=0.2, ge=0)
    max_wait_seconds: float = Field(default=0.8, ge=0)
    enable_toon_output: bool = True
    max_actions_per_run: int = Field(default=150, gt=0)
    captured_at_timezone: str = "Europe/Madrid"
    real_run_limits: "RealRunLimitsConfig" = Field(default_factory=lambda: RealRunLimitsConfig())

    @model_validator(mode="after")
    def align_mode_and_dry_run(self) -> "RuntimeConfig":
        if self.mode == "real_run_safe":
            self.dry_run = False
            if self.max_actions_per_run == 150:
                self.max_actions_per_run = 100
        else:
            self.dry_run = True
        if self.listing_source is None:
            self.listing_source = "computer" if self.mode == "real_run_safe" else "http_fetch"
        return self


class RealRunLimitsConfig(BaseModel):
    max_cards_per_profile: int = Field(default=10, gt=0)
    max_detail_opens_per_profile: int = Field(default=0, ge=0)
    max_detail_opens_per_run: int = Field(default=0, ge=0)


class PathsConfig(BaseModel):
    state_dir: str
    output_dir: str
    seen_listings_file: str
    run_state_file: str
    latest_json_file: str = "latest.json"
    latest_toon_file: str = "latest.toon"
    run_report_file: str = "run_report.md"


class SettingsConfig(BaseModel):
    llm_model: str
    source: str = "coches.net"
    role: str = "premium_car_hunter"
    search_profile: SearchProfileConfig = Field(default_factory=SearchProfileConfig)
    hard_limits: HardLimitsConfig = Field(default_factory=HardLimitsConfig)
    runtime: RuntimeConfig = Field(default_factory=RuntimeConfig)
    paths: PathsConfig


class ProfileLimits(BaseModel):
    max_cards_per_profile: int | None = Field(default=None, gt=0)
    max_detail_opens_per_profile: int | None = Field(default=None, gt=0)


class SearchProfile(BaseModel):
    name: str
    search_url: str
    limits: ProfileLimits | None = None


class ProfilesConfig(BaseModel):
    profiles: list[SearchProfile]


class Candidate(BaseModel):
    listing_id: str
    url: str
    title: str
    price_eur: int = Field(gt=0)
    year: int
    kilometers: int = Field(ge=0)
    fuel: str
    eco_label: str
    location: str
    seller_type: str = "private"
    short_notes: str


class RunState(BaseModel):
    runs: int = 0
    listings_seen_total: int = 0
    detail_opens_total: int = 0
    block_count_total: int = 0
    action_count_total: int = 0
    actions_used: int = 0
    last_run_at: str | None = None
    last_plan: dict[str, Any] | None = None
    last_run_summary: dict[str, Any] | None = None
    last_stop_reason: str | None = None


class SeenListingEntry(BaseModel):
    first_seen: str
    last_seen: str
    last_price_eur: int | None = None
    last_title: str | None = None
    last_km: int | None = None
    last_year: int | None = None
    last_location: str | None = None
    flags: list[str] = Field(default_factory=list)


class SeenListingsState(BaseModel):
    seen_ids: list[str] = Field(default_factory=list)
    listings: dict[str, SeenListingEntry] = Field(default_factory=dict)


class ProfileMetrics(BaseModel):
    profile_name: str
    cards_reviewed: int = 0
    detail_opens: int = 0
    candidates_found: int = 0
    discarded: int = 0
    blocked: bool = False
    stop_reason: str | None = None
    discard_patterns: dict[str, int] = Field(default_factory=dict)
    actions_used: int = 0
    block_step: str | None = None


class AgentRunResult(BaseModel):
    plan: dict[str, Any]
    latest_json_payload: dict[str, Any]
    toon_payload: str | None = None
    summary_table: str
    report_markdown: str
    metrics: dict[str, Any]
    profile_metrics: list[ProfileMetrics]
