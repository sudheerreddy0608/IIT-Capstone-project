"""Route: answer automatically or escalate, and say why in plain language.

Requirements: FR-05, FR-06, FR-10. Acceptance criterion: A5.
Pure function of its inputs: no randomness, no model calls, so the same ticket
always gets the same decision.
"""
from __future__ import annotations

from . import config
from .models import Classification, Passage, RouteDecision

# Classes that always go to a person, whatever the confidence (labels.must_not_auto_respond).
# Security incidents and compliance requests carry legal/contractual risk; feature requests and
# unclear requests have nothing in the documentation to answer from.
ALWAYS_ESCALATE = {
    "security_incident": "possible security incident; a human must handle it",
    "compliance_request": "compliance or legal request; needs an accountable human",
    "feature_request": "feature request; product team owns the answer, docs cannot answer it",
    "unclear_request": "request is unclear; a person should clarify with the customer",
}


def decide(classification: Classification, passages: list[Passage], threshold: float,
           auto_enabled: bool = True, answer_threshold: float | None = None) -> RouteDecision:
    """threshold: minimum intent confidence. answer_threshold: minimum answerability probability."""
    if answer_threshold is None:
        answer_threshold = config.ANSWERABILITY_THRESHOLD
    intent = classification.intent
    conf = intent.confidence

    def esc(rule: str, reason: str, reqs: list[str]) -> RouteDecision:
        return RouteDecision(action="escalate", rule=rule, reason=reason, threshold_applied=threshold,
                             requirement_ids=reqs)

    if not auto_enabled:
        return esc("kill_switch", "Automatic answers are switched off (kill switch); every ticket goes to an agent.",
                   ["FR-10"])
    if intent.value in ALWAYS_ESCALATE:
        return esc("mandatory_escalation",
                   f"Classified as {intent.value} ({conf:.0%} confident): {ALWAYS_ESCALATE[intent.value]}.",
                   ["FR-06"])
    if classification.fallback_used or conf is None:
        return esc("no_confidence", "The ticket could not be classified, so there is no confidence to rely on.",
                   ["FR-02", "FR-05"])
    # A second-choice class that must escalate, close behind the top choice, is too risky to answer.
    for alt in classification.intent_alternatives[:1]:
        if alt.value in ALWAYS_ESCALATE and alt.confidence >= 0.5 * conf:
            return esc("risky_alternative",
                       f"Most likely {intent.value} ({conf:.0%}) but could be {alt.value} ({alt.confidence:.0%}), "
                       "which must be handled by a person.", ["FR-06"])
    if conf < threshold:
        return esc("low_confidence",
                   f"Classified as {intent.value} with {conf:.0%} confidence, below the {threshold:.0%} threshold "
                   "for answering automatically.", ["FR-05"])
    if classification.answerability < answer_threshold:
        return esc("not_answerable",
                   f"Classified as {intent.value}, but only {classification.answerability:.0%} likely to be "
                   f"resolved from the documentation (needs {answer_threshold:.0%}); an agent should look at it.",
                   ["FR-05", "FR-04"])
    if not passages:
        return esc("no_documentation",
                   f"Classified as {intent.value}, but no documentation passage was relevant enough to answer from.",
                   ["FR-04", "FR-05"])
    return RouteDecision(
        action="auto_respond", rule="confident_and_documented", threshold_applied=threshold,
        reason=(f"Classified as {intent.value} with {conf:.0%} confidence (threshold {threshold:.0%}), "
                f"{classification.answerability:.0%} likely answerable from docs, and "
                f"{len(passages)} relevant passage(s) found, best {passages[0].doc_id} ({passages[0].score:.2f})."),
        requirement_ids=["FR-05"],
    )
