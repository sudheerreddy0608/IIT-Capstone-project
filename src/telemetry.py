"""Prometheus metrics, scraped from /metrics on the API (and port METRICS_PORT during harness runs)."""
from __future__ import annotations

from prometheus_client import Counter, Histogram

from .models import Result

TICKETS = Counter("tickets_processed_total", "Tickets processed", ["channel", "outcome"])
LATENCY = Histogram("response_seconds", "End to end processing time per ticket",
                    buckets=(0.1, 0.25, 0.5, 1, 2, 3, 5, 10, 30))
GUARDRAIL = Counter("guardrail_blocks_total", "Responses blocked, by guardrail", ["guardrail"])
CONFIDENCE = Histogram("intent_confidence", "Distribution of intent confidence scores",
                       buckets=(0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0))
ERRORS = Counter("pipeline_errors_total", "Tickets that hit an error in any stage")


def observe(result: Result) -> None:
    TICKETS.labels(channel=result.channel, outcome=result.action).inc()
    LATENCY.observe(result.latency_seconds)
    CONFIDENCE.observe(result.intent_confidence)
    for name in result.blocked_by:
        GUARDRAIL.labels(guardrail=name).inc()
    if any(not e.startswith(("empty body", "unrecognised", "missing", "record was")) for e in result.errors):
        ERRORS.inc()
