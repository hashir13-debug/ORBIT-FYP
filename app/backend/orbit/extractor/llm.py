"""Optional Claude engine. Used only when the admin turns it on and gives an
API key. The local rules engine always runs first; Claude's answer replaces
the structured fields, while highlights and reply signals stay from the
rules run. Any failure (no network, refusal, bad JSON) silently falls back
to the rules result, so mail processing never stops."""
from __future__ import annotations

import json
import logging
from datetime import datetime
from typing import Any

log = logging.getLogger("orbit.llm")

_NULLABLE_STR = {"type": ["string", "null"]}
_DT = {"type": ["string", "null"], "description": "Local date-time YYYY-MM-DDTHH:MM, or null"}

SCHEMA = {
    "type": "object",
    "properties": {
        "category": {"type": "string", "enum": ["meeting", "deadline", "input_request", "document", "action", "reply", "update", "info"]},
        "confidence": {"type": "number"},
        "status_change": {"type": ["string", "null"], "enum": ["cancelled", "postponed", None]},
        "meeting": {
            "type": ["object", "null"],
            "properties": {
                "title": {"type": "string"},
                "start_at": _DT,
                "end_at": _DT,
                "time_known": {"type": "boolean"},
                "venue": {"type": "string"},
                "participants": {"type": "array", "items": {
                    "type": "object",
                    "properties": {"name": {"type": "string"}, "email": {"type": "string"}},
                    "required": ["name", "email"], "additionalProperties": False}},
                "agenda": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["title", "start_at", "end_at", "time_known", "venue", "participants", "agenda"],
            "additionalProperties": False,
        },
        "tasks": {"type": "array", "items": {
            "type": "object",
            "properties": {
                "kind": {"type": "string", "enum": ["deadline", "action", "document"]},
                "doc_type": {"type": "string", "description": "MoM, Report, Presentation, Brief, Plan or empty"},
                "title": {"type": "string"},
                "owner": {"type": "string", "description": "Department or person responsible, empty if the reader"},
                "due_at": _DT,
                "time_known": {"type": "boolean"},
            },
            "required": ["kind", "doc_type", "title", "owner", "due_at", "time_known"],
            "additionalProperties": False}},
        "input_request": {
            "type": ["object", "null"],
            "properties": {
                "title": {"type": "string"},
                "departments": {"type": "array", "items": {"type": "string"}},
                "due_at": _DT,
            },
            "required": ["title", "departments", "due_at"],
            "additionalProperties": False,
        },
    },
    "required": ["category", "confidence", "status_change", "meeting", "tasks", "input_request"],
    "additionalProperties": False,
}

SYSTEM = (
    "You read office e-mails for a project manager at a government space agency in Pakistan and extract "
    "what must be tracked. Dates are written day-first (20/11/2026 is 20 November). Resolve relative dates "
    "(tomorrow, next Friday, within 3 working days; weekends are Saturday and Sunday) against the e-mail's "
    "received time. 'COB' means the end of office hours. Only report what the e-mail states; never invent "
    "times, venues or people. A meeting needs a stated date. Tasks are obligations with an owner and, if given, "
    "a deadline. An input request is a request for inputs/comments from several departments. Use department "
    "names exactly from the provided list when they match. Confidence is 0-1: how sure you are that the fields are right."
)


def analyse_with_claude(email: dict[str, Any], *, ref: datetime, departments: list[dict], settings: dict[str, Any],
                        base: dict[str, Any]) -> dict[str, Any]:
    import anthropic

    key = settings.get("claude_api_key") or None
    client = anthropic.Anthropic(api_key=key, timeout=45.0, max_retries=1)
    dept_names = ", ".join(d["name"] for d in departments) or "(none configured)"
    rcpt = "; ".join(f'{r.get("name","")} <{r.get("email","")}>' for r in (email.get("to") or []) + (email.get("cc") or []))
    prompt = (
        f"Departments: {dept_names}\n"
        f"Mailbox owner: {settings.get('my_email','')}\n"
        f"Received: {ref.strftime('%A %d %B %Y %H:%M')}\n"
        f"From: {email.get('sender_name','')} <{email.get('sender_email','')}>\n"
        f"To/Cc: {rcpt}\n"
        f"Subject: {email.get('subject','')}\n"
        f"Attachments: {', '.join(email.get('attachments') or []) or 'none'}\n\n"
        f"{(email.get('body') or '')[:12000]}"
    )
    try:
        resp = client.messages.create(
            model=settings.get("claude_model") or "claude-opus-5-5",
            max_tokens=4000,
            system=SYSTEM,
            output_config={"effort": "low", "format": {"type": "json_schema", "schema": SCHEMA}},
            messages=[{"role": "user", "content": prompt}],
        )
    except anthropic.AuthenticationError:
        log.warning("Claude: API key rejected; using rules engine")
        return {**base, "engine_note": "Claude key rejected — rules used"}
    except anthropic.RateLimitError:
        return {**base, "engine_note": "Claude rate limited — rules used"}
    except anthropic.APIStatusError as e:
        log.warning("Claude API error %s", e.status_code)
        return {**base, "engine_note": f"Claude error {e.status_code} — rules used"}
    except anthropic.APIConnectionError:
        return {**base, "engine_note": "Claude unreachable — rules used"}

    if resp.stop_reason in ("refusal", "max_tokens"):
        return {**base, "engine_note": f"Claude stopped ({resp.stop_reason}) — rules used"}
    text = "".join(b.text for b in resp.content if b.type == "text")
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        return {**base, "engine_note": "Claude returned bad JSON — rules used"}

    out = dict(base)
    out["engine"] = "claude"
    out["category"] = data["category"]
    out["confidence"] = round(max(0.0, min(1.0, float(data.get("confidence", 0.7)))), 2)
    out["status_change"] = data.get("status_change")
    m = data.get("meeting")
    if m and m.get("start_at"):
        m.setdefault("organizer_name", email.get("sender_name") or "")
        m.setdefault("organizer_email", email.get("sender_email") or "")
        m.setdefault("chair", "")
        out["meeting"] = m
    else:
        out["meeting"] = None
    out["tasks"] = [{**t, "details": t["title"]} for t in data.get("tasks") or []]
    ir = data.get("input_request")
    out["input_request"] = {**ir, "direction": base.get("direction", "in")} if ir else None
    return out
