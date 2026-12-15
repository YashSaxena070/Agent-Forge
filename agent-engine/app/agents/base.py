"""Shared plumbing for agents."""

from __future__ import annotations

import json
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

from app.core.config import Settings
from app.llm.client import LLM
from app.pipeline.workspace import Workspace

Emit = Callable[[str, str, str, dict[str, Any] | None], Awaitable[None]]
"""emit(event_type, agent, message, data)"""


@dataclass
class AgentContext:
    run_id: str
    settings: Settings
    llm: LLM
    emit: Emit
    workspace: Workspace


TEAM_PREAMBLE = (
    "You are part of AgentForge, an autonomous software team that builds small, production-quality "
    "web applications end to end. Be concrete, favour simple robust solutions, and never invent "
    "requirements the user did not ask for beyond what a professional would add by default."
)


def as_json(obj: Any) -> str:
    if hasattr(obj, "model_dump"):
        obj = obj.model_dump()
    return json.dumps(obj, indent=2, ensure_ascii=False)
