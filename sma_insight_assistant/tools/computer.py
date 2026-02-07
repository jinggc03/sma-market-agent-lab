from __future__ import annotations

from dataclasses import dataclass
from random import Random
from typing import Any


class ActionBudgetExceeded(RuntimeError):
    pass


@dataclass
class ComputerAction:
    action: str
    payload: dict[str, Any]


class ComputerTool:
    """Thin ADK-ready wrapper for browser-like actions."""

    def __init__(
        self,
        *,
        min_wait_seconds: float = 0.2,
        max_wait_seconds: float = 0.8,
        dry_run: bool = True,
        max_actions_per_run: int = 150,
        listing_snapshots: dict[str, list[dict[str, Any]]] | None = None,
        seed: int = 17,
    ) -> None:
        self.min_wait_seconds = min_wait_seconds
        self.max_wait_seconds = max_wait_seconds
        self.dry_run = dry_run
        self.max_actions_per_run = max_actions_per_run
        self._rng = Random(seed)
        self.actions: list[ComputerAction] = []
        self.listing_snapshots = listing_snapshots or {}

    def _record(self, action: str, **payload: Any) -> dict[str, Any]:
        if len(self.actions) >= self.max_actions_per_run:
            raise ActionBudgetExceeded(
                f"Action budget exceeded ({self.max_actions_per_run}) while attempting '{action}'"
            )
        step = ComputerAction(action=action, payload=payload)
        self.actions.append(step)
        return {"status": "ok", "action": action, **payload}

    def open_url(self, url: str) -> dict[str, Any]:
        return self._record("open_url", url=url)

    def click(self, target: str) -> dict[str, Any]:
        return self._record("click", target=target)

    def type(self, target: str, text: str) -> dict[str, Any]:
        return self._record("type", target=target, text=text)

    def scroll(self, direction: str = "down", amount: int = 1) -> dict[str, Any]:
        return self._record("scroll", direction=direction, amount=amount)

    def wait(self, seconds: float | None = None) -> dict[str, Any]:
        if seconds is None:
            seconds = round(self._rng.uniform(self.min_wait_seconds, self.max_wait_seconds), 2)
        return self._record("wait", seconds=seconds)

    def detect_block(
        self,
        text: str = "",
        *,
        status_code: int | None = None,
        url: str | None = None,
    ) -> bool:
        if status_code is not None and status_code in {401, 403, 429, 503}:
            return True

        lowered = text.lower()
        markers = [
            "captcha",
            "robot",
            "unusual traffic",
            "bloqueado",
            "acceso denegado",
            "verifica que eres humano",
            "ups! parece que",
            "no va bien",
            "algo en tu navegador nos hizo pensar que eres un bot",
            "eres un bot",
            "forbidden",
        ]
        if any(marker in lowered for marker in markers):
            return True

        if url:
            url_lower = url.lower()
            url_markers = ["/captcha", "/blocked", "/forbidden", "/challenge"]
            if any(marker in url_lower for marker in url_markers):
                return True

        return False

    def get_action_log(self) -> list[dict[str, Any]]:
        return [{"action": step.action, **step.payload} for step in self.actions]

    def get_action_count(self) -> int:
        return len(self.actions)

    def extract_listing_cards(
        self,
        *,
        profile_name: str,
        source_url: str,
        max_cards: int,
    ) -> dict[str, Any]:
        self._record(
            "extract_listing_cards",
            profile_name=profile_name,
            source_url=source_url,
            max_cards=max_cards,
        )
        cards = self.listing_snapshots.get(profile_name, [])[:max_cards]
        return {
            "cards": cards,
            "page_text": "",
            "status_code": None,
            "current_url": source_url,
        }

    def set_listing_snapshots(self, listing_snapshots: dict[str, list[dict[str, Any]]]) -> None:
        self.listing_snapshots = listing_snapshots

    def as_adk_tools(self) -> list[Any]:
        try:
            from google.adk.tools import FunctionTool
        except Exception:
            return []

        return [
            FunctionTool(self.open_url),
            FunctionTool(self.click),
            FunctionTool(self.type),
            FunctionTool(self.scroll),
            FunctionTool(self.wait),
        ]
