from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from sma_insight_assistant.models import RunState, SeenListingsState


class FileStore:
    """Simple file persistence tool used by the agent runtime."""

    def __init__(self, base_dir: Path) -> None:
        self.base_dir = base_dir

    def resolve(self, relative_path: str) -> Path:
        path = Path(relative_path)
        return path if path.is_absolute() else self.base_dir / path

    def ensure_parent(self, relative_path: str) -> Path:
        full_path = self.resolve(relative_path)
        full_path.parent.mkdir(parents=True, exist_ok=True)
        return full_path

    def read_json(self, relative_path: str, *, default: dict[str, Any] | None = None) -> dict[str, Any]:
        full_path = self.resolve(relative_path)
        if not full_path.exists():
            return default.copy() if default is not None else {}

        with full_path.open("r", encoding="utf-8") as file:
            payload = json.load(file)
        if not isinstance(payload, dict):
            raise ValueError(f"JSON payload at {full_path} must be an object")
        return payload

    def write_json(self, relative_path: str, payload: dict[str, Any]) -> Path:
        full_path = self.ensure_parent(relative_path)
        with full_path.open("w", encoding="utf-8") as file:
            json.dump(payload, file, indent=2, ensure_ascii=True)
        return full_path

    def load_seen_state(self, relative_path: str) -> SeenListingsState:
        payload = self.read_json(relative_path, default=SeenListingsState().model_dump())
        return SeenListingsState.model_validate(payload)

    def save_seen_state(self, relative_path: str, seen_state: SeenListingsState) -> Path:
        return self.write_json(relative_path, seen_state.model_dump())

    def load_run_state(self, relative_path: str) -> RunState:
        payload = self.read_json(relative_path, default=RunState().model_dump())
        return RunState.model_validate(payload)

    def save_run_state(self, relative_path: str, run_state: RunState) -> Path:
        return self.write_json(relative_path, run_state.model_dump())

    def write_text(self, relative_path: str, content: str) -> Path:
        full_path = self.ensure_parent(relative_path)
        full_path.write_text(content, encoding="utf-8")
        return full_path

    def as_adk_tools(self) -> list[Any]:
        """Expose core file operations as ADK tools when ADK is available."""
        try:
            from google.adk.tools import FunctionTool
        except Exception:
            return []

        def read_json_tool(relative_path: str) -> dict[str, Any]:
            return self.read_json(relative_path)

        def write_json_tool(relative_path: str, payload: dict[str, Any]) -> str:
            return str(self.write_json(relative_path, payload))

        def write_text_tool(relative_path: str, content: str) -> str:
            return str(self.write_text(relative_path, content))

        return [
            FunctionTool(read_json_tool),
            FunctionTool(write_json_tool),
            FunctionTool(write_text_tool),
        ]
