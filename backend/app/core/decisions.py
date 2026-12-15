import hashlib
import json

from app.core.config import get_settings
from app.core.errors import AppError


def validate_body_size(title: str, context_md: str, options_md: str,
                       decision_md: str, consequences_md: str) -> int:
    s = get_settings()
    if len(title) > s.decision_title_max_chars:
        raise AppError(
            "title_too_long",
            f"Title exceeds {s.decision_title_max_chars} characters",
            status_code=400,
        )
    fields = {
        "title": title or "",
        "context_md": context_md or "",
        "options_md": options_md or "",
        "decision_md": decision_md or "",
        "consequences_md": consequences_md or "",
    }
    total = sum(len(v.encode("utf-8")) for v in fields.values())
    if total > s.decision_body_max_bytes:
        raise AppError(
            "body_too_large",
            f"Total decision content is {total} bytes; limit is {s.decision_body_max_bytes}",
            status_code=400,
        )
    return total


def validate_tags(tags: list[str]) -> list[str]:
    s = get_settings()
    if len(tags) > s.decision_max_tags:
        raise AppError("too_many_tags", f"Maximum {s.decision_max_tags} tags allowed", status_code=400)
    cleaned: list[str] = []
    for raw in tags:
        t = (raw or "").strip().lower()
        if not t:
            continue
        if len(t) > s.decision_tag_max_chars:
            raise AppError(
                "tag_too_long",
                f"Tag exceeds {s.decision_tag_max_chars} characters", status_code=400,
            )
        if any(ch in t for ch in "\n\r\t"):
            raise AppError("tag_invalid", "Tags cannot contain whitespace", status_code=400)
        if t not in cleaned:
            cleaned.append(t)
    return cleaned


def validate_for_submission(decision) -> None:
    missing: list[str] = []
    if not (decision.title or "").strip():
        missing.append("title")
    if not (decision.context_md or "").strip():
        missing.append("context_md")
    if not (decision.options_md or "").strip():
        missing.append("options_md")
    if not (decision.decision_md or "").strip():
        missing.append("decision_md")
    if not (decision.consequences_md or "").strip():
        missing.append("consequences_md")
    if missing:
        raise AppError(
            "incomplete_decision",
            f"Missing required fields: {', '.join(missing)}",
            status_code=400, details={"missing": missing},
        )


def build_snapshot(decision, tags: list[str]) -> dict:
    return {
        "title": decision.title,
        "context_md": decision.context_md,
        "options_md": decision.options_md,
        "decision_md": decision.decision_md,
        "consequences_md": decision.consequences_md,
        "impact": decision.impact,
        "tags": sorted(tags),
    }


def snapshot_hash(snapshot: dict) -> str:
    encoded = json.dumps(snapshot, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()