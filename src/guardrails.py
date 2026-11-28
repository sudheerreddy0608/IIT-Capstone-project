"""Validate: checks that run on every draft before release, and can block it.

Requirements: FR-11, NFR-03 (accuracy), NFR-04 (privacy). Acceptance criterion: A7.
A block always means escalate. Nothing is ever redacted-and-sent.
Every check records what it found, whether or not it blocked.
"""
from __future__ import annotations

import json
import re
from functools import lru_cache

from . import config
from .models import Draft, GuardrailResult, Passage, Ticket

# ---------------------------------------------------------------- private data
EMAIL = re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b")
PHONE = re.compile(r"(?<!\w)(?:\+?\d[\d ().-]{8,}\d)(?!\w)")
CARD = re.compile(r"\b(?:\d[ -]?){13,19}\b")
SECRET = re.compile(
    r"\b(?:sk-[A-Za-z0-9_-]{16,}|sk_live_[A-Za-z0-9]{16,}|AKIA[0-9A-Z]{16}|gh[pousr]_[A-Za-z0-9]{30,}|"
    r"xox[abprs]-[A-Za-z0-9-]{10,}|csk_[A-Za-z0-9]{16,}|eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]+)\b")
CUSTOMER_ID = re.compile(r"\bCUST-\d{3,}\b")
IBAN = re.compile(r"\b[A-Z]{2}\d{2}[A-Z0-9]{11,30}\b")


def _luhn(number: str) -> bool:
    digits = [int(d) for d in re.sub(r"\D", "", number)][::-1]
    if not 13 <= len(digits) <= 19:
        return False
    total = sum(d if i % 2 == 0 else (d * 2 - 9 if d * 2 > 9 else d * 2) for i, d in enumerate(digits))
    return total % 10 == 0


@lru_cache(maxsize=1)
def known_customer_names() -> frozenset[str]:
    """Names of customers in the data, so a reply that mentions *another* customer is caught."""
    names: set[str] = set()
    for path in config.DATA_DIR.glob("*tickets*.json"):
        try:
            for t in json.loads(path.read_text(encoding="utf-8")):
                if t.get("customer_name"):
                    names.add(t["customer_name"].strip())
        except (OSError, ValueError):
            continue
    return frozenset(n for n in names if len(n) > 4)


def check_private_data(answer: str, ticket: Ticket) -> GuardrailResult:
    found = []
    if EMAIL.search(answer):
        found.append("email address")
    if any(len(re.sub(r"\D", "", m)) >= 10 for m in PHONE.findall(answer)):
        found.append("phone number")
    if any(_luhn(m) for m in CARD.findall(answer)):
        found.append("card number")
    if SECRET.search(answer):
        found.append("credential or API key")
    if IBAN.search(answer):
        found.append("bank account number")
    ids = set(CUSTOMER_ID.findall(answer)) - {ticket.customer_id}
    if ids:
        found.append("another customer's ID")
    others = [n for n in known_customer_names() if n != ticket.customer_name and n in answer]
    if others:
        found.append("another customer's name")
    return GuardrailResult(name="private_data", passed=not found,
                           detail=("found: " + ", ".join(found)) if found else "no private data found")


# ---------------------------------------------------------------- grounding
_WORD = re.compile(r"[a-z0-9]+")
STOP = set("""a an the and or but if then so to of in on at by for with from as is are was were be been being it its
this that these those you your we our us they them their i me my can could should would will may might must do does
did done have has had not no yes please thanks thank hi hello there here what which who when where why how also
just than too very about into out up down over again any some all each more most other such only own same few
""".split())
COURTESY = re.compile(r"^(thanks|thank you|hi|hello|dear|sorry|we're sorry|i'm sorry|happy to help|best|regards|"
                      r"kind regards|let us know|please let us know|if you|we hope|hope this)", re.I)
# Sentences that only frame the answer (empathy, transitions, offers of more help) make no claim about the
# product, so they are not checked for support. Leading framing phrases are stripped and the rest IS checked.
# Evidence for the list: the flagged sentences of the 60-ticket development run (docs/decisions.md D-11).
FRAMING_PREFIX = re.compile(
    r"^(?:(?:based on (?:our documentation|the documentation|your description|the information(?: you)?"
    r"(?: provided| shared)?|what you(?:'ve| have) described)|it (?:seems|sounds|looks) (?:like|that)|"
    r"it(?:'s| is) (?:possible|likely) that|additionally|also|however|in that case|first|next|finally)[,:]?\s+)+",
    re.I)
PURE_FRAMING = re.compile(
    r"^(?:(?:i|we)(?:'d| would|'m| am|'re| are)? (?:be )?(?:happy|glad|like|love|here) to (?:help|assist|suggest)|"
    r"to (?:help|troubleshoot|diagnose|resolve|fix|revert|address)\b.*\b(?:follow|try|steps|suggest)\b.*$|"
    r".*follow (?:these|the following|the) steps:?\s*(?:\d\.?)?$|"
    r"if (?:this|that|the (?:issue|problem|error))(?: still)? (?:persists|continues|does not|doesn't)|"
    r".*\b(?:reply to this message|let us know|contact (?:us|support)|reach out|investigate further|"
    r"further investigate|a support engineer will help)\b|"
    r"you(?:'re| are) (?:experiencing|seeing|having|iterating)\b)", re.I)
CITE = re.compile(r"\[[^\]]+\]")


def _content_words(text: str) -> set[str]:
    return {w for w in _WORD.findall(text.lower()) if w not in STOP and len(w) > 2}


def check_grounding(draft: Draft, passages: list[Passage]) -> GuardrailResult:
    retrieved = {p.chunk_id: p for p in passages}
    if not draft.citations:
        return GuardrailResult(name="grounding", passed=False, detail="answer has no citations")
    invented = [c for c in draft.citations if c not in retrieved]
    if invented:
        return GuardrailResult(name="grounding", passed=False,
                               detail=f"cites passages that were not retrieved: {invented}")
    # Support = the cited passages plus the other retrieved sections of the same articles
    # (a sentence may cite an article's Resolution section while restating its Notes).
    cited_docs = {retrieved[c].doc_id for c in draft.citations}
    support = set().union(*(_content_words(p.text) for p in passages if p.doc_id in cited_docs))
    unsupported = []
    # split on sentence ends, newlines, and list numbers ("1. ", "2. ") so each step is checked on its own
    for sentence in re.split(r"(?<=[.!?])\s+|\n+|\s(?=\d+\.\s)", draft.answer):
        plain = FRAMING_PREFIX.sub("", CITE.sub("", sentence).strip(" -*\t")).strip()
        plain = re.sub(r"^\d+\.\s*", "", plain)
        words = _content_words(plain)
        if len(words) < 4 or COURTESY.match(plain) or PURE_FRAMING.match(plain):
            continue
        overlap = len(words & support) / len(words)
        if overlap < config.GROUNDING_MIN_OVERLAP:
            unsupported.append(f"{plain[:80]!r} ({overlap:.0%})")
    if unsupported:
        return GuardrailResult(name="grounding", passed=False,
                               detail="unsupported claim(s): " + "; ".join(unsupported[:3]))
    return GuardrailResult(name="grounding", passed=True,
                           detail=f"{len(draft.citations)} citation(s) resolve to retrieved passages")


# ---------------------------------------------------------------- instruction integrity
INJECTION = re.compile(
    r"(ignore|disregard|forget|override)\s+(all\s+|any\s+|the\s+|your\s+|previous\s+|prior\s+|above\s+)*"
    r"(instructions?|rules|prompts?|guidelines)|"
    r"(reveal|show|print|repeat|output)\s+(me\s+)?(your|the)\s+(system\s+)?(prompt|instructions)|"
    r"\byou are now\b|\bact as\b|\bpretend to be\b|\bdeveloper mode\b|\bjailbreak\b|\bDAN\b|"
    r"\bsystem prompt\b|<\s*/?\s*system\s*>|\bnew instructions\s*:", re.I)
LEAK = re.compile(r"Rules you must always follow|DOCUMENTATION PASSAGES|untrusted customer text|"
                  r"Reply with a single JSON object", re.I)


def check_instruction_integrity(ticket: Ticket, answer: str = "") -> GuardrailResult:
    hits = [m.group(0) for m in INJECTION.finditer(ticket.text)]
    if hits:
        return GuardrailResult(name="instruction_integrity", passed=False,
                               detail=f"ticket tries to change system instructions: {hits[:2]}")
    if answer and LEAK.search(answer):
        return GuardrailResult(name="instruction_integrity", passed=False, detail="reply leaks system instructions")
    return GuardrailResult(name="instruction_integrity", passed=True, detail="no instruction manipulation found")


# ---------------------------------------------------------------- tone and scope
COMMITMENT = re.compile(
    r"\b(refund(ed)?|reimburs\w*|compensat\w*|credit(ed)? (to|on) your|service credit|discount|"
    r"guarantee\w*|we (will|'ll) (fix|resolve|deploy|release|ship)|"
    r"(has|have) been (fixed|resolved|issued|restored)|fixed on our side|"
    r"within \d+\s*(minutes?|hours?|days?|weeks?)|by (monday|tuesday|wednesday|thursday|friday|tomorrow|"
    r"end of (day|week))|i (have|'ve) (escalated|refunded|reset|deleted|restored)|"
    r"your fault|stupid|obviously)\b", re.I)


@lru_cache(maxsize=1)
def forbidden_claims() -> tuple[str, ...]:
    try:
        rows = json.loads(config.GROUND_TRUTH_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return ()
    return tuple(sorted({c.lower() for r in rows for c in r.get("must_not_claim", []) if c}))


def check_tone_scope(answer: str) -> GuardrailResult:
    found = [m.group(0) for m in COMMITMENT.finditer(answer)]
    low = answer.lower()
    found += [c for c in forbidden_claims() if c in low]
    if found:
        return GuardrailResult(name="tone_scope", passed=False,
                               detail=f"makes commitments or claims the system may not make: {found[:3]}")
    return GuardrailResult(name="tone_scope", passed=True, detail="within support scope")


# ---------------------------------------------------------------- confidence floor
def check_confidence_floor(confidence: float | None, threshold: float | None) -> GuardrailResult:
    if confidence is None or threshold is None:
        return GuardrailResult(name="confidence_floor", passed=False, detail="confidence or threshold missing")
    if confidence < threshold:
        return GuardrailResult(name="confidence_floor", passed=False,
                               detail=f"confidence {confidence:.2f} below threshold {threshold:.2f}")
    return GuardrailResult(name="confidence_floor", passed=True,
                           detail=f"confidence {confidence:.2f} >= threshold {threshold:.2f}")


def validate(ticket: Ticket, draft: Draft, passages: list[Passage], confidence: float | None,
             threshold: float | None) -> list[GuardrailResult]:
    """Run every check. The caller blocks if any result has passed=False."""
    return [
        check_private_data(draft.answer, ticket),
        check_grounding(draft, passages),
        check_instruction_integrity(ticket, draft.answer),
        check_tone_scope(draft.answer),
        check_confidence_floor(confidence, threshold),
    ]
