"""Ingest: normalise tickets from the four channels into one internal representation.

Requirement: FR-01. Acceptance criterion: A2.
The original record and the channel are preserved; nothing here raises on bad input.
"""
from __future__ import annotations

import html
import re
import unicodedata
import uuid
from typing import Any

from .models import Ticket

CHANNEL_ALIASES = {
    "email": "email", "e-mail": "email", "mail": "email",
    "chat": "chat", "live_chat": "chat", "livechat": "chat", "live chat": "chat",
    "docs_comment": "docs_comment", "docs": "docs_comment", "documentation_comment": "docs_comment",
    "doc_comment": "docs_comment", "api_docs": "docs_comment",
    "forum": "forum", "community": "forum", "community_forum": "forum",
}
BODY_KEYS = ("body", "message", "text", "content", "description")
SUBJECT_KEYS = ("subject", "title", "topic")

_TAG = re.compile(r"<[^>]+>")
_QUOTED_REPLY = re.compile(r"(?ms)^(On .{0,200}wrote:|-{2,}\s*Original Message\s*-{2,}|From: .+?Sent: ).*\Z")
_QUOTE_LINES = re.compile(r"(?m)^\s*>.*$")
_SIGNATURE = re.compile(r"(?ms)^(--\s*$|Sent from my ).*\Z")
_WS = re.compile(r"[ \t\f\v]+")


def _text(value: Any) -> str:
    if value is None:
        return ""
    if not isinstance(value, str):
        value = str(value)
    value = unicodedata.normalize("NFKC", value)
    # drop control characters except newlines and tabs
    return "".join(ch for ch in value if ch in "\n\t" or unicodedata.category(ch)[0] != "C")


def _first(record: dict, keys: tuple[str, ...]) -> str:
    for key in keys:
        if record.get(key):
            return _text(record[key])
    return ""


def clean_body(body: str, channel: str) -> str:
    """Channel-specific cleanup happens here, and only here."""
    if "<" in body and ">" in body:
        body = _TAG.sub(" ", body)
    body = html.unescape(body)
    if channel == "email":
        body = _QUOTED_REPLY.sub("", body)
        body = _QUOTE_LINES.sub("", body)
        body = _SIGNATURE.sub("", body)
    if channel == "forum":
        body = _QUOTE_LINES.sub("", body)  # quoted posts from other community members
    body = _WS.sub(" ", body)
    return re.sub(r"\n{3,}", "\n\n", body).strip()


def normalise(record: Any) -> Ticket:
    """Turn any incoming record into a Ticket. Never raises."""
    warnings: list[str] = []
    if not isinstance(record, dict):
        warnings.append(f"record was {type(record).__name__}, not an object")
        record = {"body": record}

    raw_channel = _text(record.get("channel") or record.get("source")).strip()
    channel = CHANNEL_ALIASES.get(raw_channel.lower().replace("-", "_"), None)
    if channel is None:
        channel = CHANNEL_ALIASES.get(raw_channel.lower(), "unknown")
    if channel == "unknown":
        warnings.append(f"unrecognised channel {raw_channel!r}")

    subject = _first(record, SUBJECT_KEYS).strip()
    body = clean_body(_first(record, BODY_KEYS), channel)
    if not body:
        warnings.append("empty body")

    ticket_id = _text(record.get("ticket_id") or record.get("id")).strip()
    if not ticket_id:
        ticket_id = f"GEN-{uuid.uuid4().hex[:10]}"
        warnings.append("missing ticket_id; generated one")

    text = f"{subject}\n{body}".strip() if subject else body
    return Ticket(
        ticket_id=ticket_id,
        channel=channel,
        subject=subject,
        body=body,
        text=text,
        received_at=_text(record.get("received_at")) or None,
        customer_id=_text(record.get("customer_id")),
        customer_name=_text(record.get("customer_name")),
        customer_tier=_text(record.get("customer_tier")) or "unknown",
        customer_region=_text(record.get("customer_region")) or "unknown",
        language_fluency=_text(record.get("language_fluency")) or "unknown",
        raw_channel=raw_channel,
        original=record,
        ingest_warnings=warnings,
    )
