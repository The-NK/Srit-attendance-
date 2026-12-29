"""Remove student identifiers from content sent to external AI providers."""

from __future__ import annotations

import copy
import json
import re
from typing import Any

from portal.reliability import metrics, trace

_EMAIL = re.compile(r"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b", re.I)
_SECRET = re.compile(r"\b(?:AIza[A-Za-z0-9_-]{20,}|AQ\.[A-Za-z0-9._-]{20,}|sk-[A-Za-z0-9_-]{20,}|(?:xai-|gsk_|csk-|pplx-|nvapi-|tgp_v1_|hf_|cpk_|vck_)[A-Za-z0-9_-]{20,})\b")
_ROLL = re.compile(
    r"\b((?:roll(?:\s*(?:no|number))?|hall\s*ticket(?:\s*(?:no|number))?|student\s*id)"
    r"\s*(?:is\s*)?[:=#-]?\s*)([A-Z0-9][A-Z0-9_-]{2,31})\b",
    re.I,
)
_ATTENDANCE = re.compile(
    r"\b(?:my\s+attendance\s+(?:is|was|=|:)?\s*\d+(?:\.\d+)?\s*%|"
    r"attendance\s*[:=]\s*\d+(?:\.\d+)?\s*%)",
    re.I,
)
_LABELLED_PHONE = re.compile(
    r"\b((?:phone|mobile|telephone|contact\s+number)\s*(?:is\s*)?[:=-]?\s*)"
    r"(\+?\d[\d\s-]{7,16}\d)", re.I,
)


def remember(*values: Any) -> None:
    current = trace.get()
    if current is None:
        return
    extra = getattr(current, "identifiers", None)
    if extra is None:
        extra = set()
        setattr(current, "identifiers", extra)
    for value in values:
        if isinstance(value, str) and len(value.strip()) >= 3:
            extra.add(value.strip())


def _identifiers() -> list[str]:
    current = trace.get()
    if current is None:
        return []
    values = set(getattr(current, "identifiers", set()))
    actor = current.actor
    if actor is not None:
        values.update(v for v in (actor.email, actor.display_name) if isinstance(v, str) and len(v.strip()) >= 3)
        from portal.db import db_session

        with db_session() as conn:
            row = conn.execute(
                "SELECT name, roll_number FROM student_profiles WHERE owner_id=?", (actor.owner_id,)
            ).fetchone()
        if row:
            values.update(v.strip() for v in (row["name"], row["roll_number"]) if v and len(v.strip()) >= 3)
    return sorted(values, key=len, reverse=True)


def redact_text(text: str, identifiers: list[str]) -> str:
    # Preserve nested JSON encoding by redacting decoded values.
    stripped = text.strip()
    if stripped.startswith(("{", "[")) and len(text) < 2_000_000:
        try:
            parsed = json.loads(text)
        except (ValueError, RecursionError):
            parsed = None
        if isinstance(parsed, (dict, list)):
            cleaned = _walk(parsed, identifiers)
            return text if cleaned == parsed else json.dumps(cleaned, ensure_ascii=False)
    out = text
    for value in identifiers:
        out = re.sub(r"(?<!\w)" + re.escape(value) + r"(?!\w)", "[private]", out, flags=re.I)
    out = _EMAIL.sub("[private email]", out)
    out = _SECRET.sub("[private credential]", out)
    out = _ROLL.sub(lambda m: m.group(1) + "[private]" if any(c.isdigit() for c in m.group(2)) else m.group(0), out)
    out = _ATTENDANCE.sub("[private attendance]", out)
    out = _LABELLED_PHONE.sub(lambda m: m.group(1) + "[private phone]", out)
    return out


def _walk(value: Any, identifiers: list[str]) -> Any:
    if isinstance(value, str):
        return redact_text(value, identifiers)
    if isinstance(value, list):
        return [_walk(v, identifiers) for v in value]
    if isinstance(value, dict):
        return {k: _walk(v, identifiers) for k, v in value.items()}
    return value


def sanitize(value: Any) -> Any:
    cleaned = _walk(copy.deepcopy(value), _identifiers())
    if cleaned != value:
        metrics.count("privacy.redacted_requests")
    return cleaned
