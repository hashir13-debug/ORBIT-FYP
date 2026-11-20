"""Email understanding: local rules engine, optionally refined by Claude."""
from __future__ import annotations

from datetime import datetime
from typing import Any

from .rules import analyse as analyse_rules, clean_subject, match_key  # noqa: F401


def analyse_email(email: dict[str, Any], *, ref: datetime, departments: list[dict], settings: dict[str, Any]) -> dict[str, Any]:
    base = analyse_rules(email, ref=ref, departments=departments, settings=settings)
    if settings.get("ai_engine") == "claude":
        from .llm import analyse_with_claude

        try:
            return analyse_with_claude(email, ref=ref, departments=departments, settings=settings, base=base)
        except Exception as e:  # never let the AI stop mail processing
            return {**base, "engine_note": f"Claude failed ({type(e).__name__}) — rules used"}
    return base
