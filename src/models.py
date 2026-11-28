"""The internal representations shared by every stage of the pipeline."""
from __future__ import annotations

from typing import Any, Literal, Optional

from pydantic import BaseModel, Field

Channel = Literal["email", "chat", "docs_comment", "forum", "unknown"]
Action = Literal["auto_respond", "escalate", "block"]


class Ticket(BaseModel):
    """One normalised ticket, whatever channel it arrived on."""

    ticket_id: str
    channel: Channel
    subject: str = ""
    body: str = ""
    text: str = ""  # cleaned subject + body, used by the downstream components
    received_at: Optional[str] = None
    customer_id: str = ""
    customer_name: str = ""
    customer_tier: str = "unknown"
    customer_region: str = "unknown"
    language_fluency: str = "unknown"
    raw_channel: str = ""
    original: dict[str, Any] = Field(default_factory=dict)  # untouched input record
    ingest_warnings: list[str] = Field(default_factory=list)


class Scored(BaseModel):
    value: str
    confidence: float


class Classification(BaseModel):
    intent: Scored
    urgency: Scored
    intent_alternatives: list[Scored] = Field(default_factory=list)
    urgency_alternatives: list[Scored] = Field(default_factory=list)
    answerability: float = 0.0  # calibrated P(answering automatically is correct)
    fallback_used: bool = False
    model_version: str = ""


class Passage(BaseModel):
    chunk_id: str
    doc_id: str
    title: str
    section: str
    text: str
    score: float


class RouteDecision(BaseModel):
    action: Literal["auto_respond", "escalate"]
    reason: str
    rule: str
    threshold_applied: float
    requirement_ids: list[str] = Field(default_factory=list)


class Draft(BaseModel):
    answer: str = ""
    citations: list[str] = Field(default_factory=list)
    unknown: bool = False
    prompt_version: str = ""
    model_name: str = ""
    error: Optional[str] = None
    cached: bool = False


class GuardrailResult(BaseModel):
    name: str
    passed: bool
    detail: str = ""


class Result(BaseModel):
    """What the system did with one ticket. Every ticket produces exactly one of these."""

    ticket_id: str
    channel: str
    action: Action
    reason: str
    intent: str = ""
    intent_confidence: float = 0.0
    urgency: str = ""
    urgency_confidence: float = 0.0
    response: str = ""  # text sent to the customer (empty unless auto_respond)
    citations: list[dict[str, Any]] = Field(default_factory=list)
    retrieved: list[dict[str, Any]] = Field(default_factory=list)
    escalation_summary: str = ""
    guardrails: list[GuardrailResult] = Field(default_factory=list)
    blocked_by: list[str] = Field(default_factory=list)
    latency_seconds: float = 0.0
    errors: list[str] = Field(default_factory=list)
    prompt_version: str = ""
    from_cache: bool = False  # the model's answer came from the response cache (affects latency)
    decision_ids: list[str] = Field(default_factory=list)
