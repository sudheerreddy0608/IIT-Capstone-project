"""Generate: a grounded, cited draft answer, or an honest 'unknown'.

Requirements: FR-07, FR-08, NFR-03 (accuracy). Acceptance criterion: A6.
The ticket text is fenced and labelled as untrusted data, separate from the instructions.
The model must return JSON; one repair attempt, then the ticket escalates.
"""
from __future__ import annotations

import json
import logging
import re

from . import prompts
from .llm import LLMClient, ProviderUnavailable
from .models import Draft, Passage, Ticket

log = logging.getLogger(__name__)
PROMPT_FILE = "PR-01_answer_generation.md"
_FENCE = re.compile(r"(<<<|>>>)")


def _passages_block(passages: list[Passage]) -> str:
    return "\n\n".join(f"[{p.chunk_id}] {p.title} - {p.section}\n{p.text}" for p in passages)


def build_messages(ticket: Ticket, passages: list[Passage]) -> tuple[list[dict], prompts.Prompt]:
    prompt = prompts.load(PROMPT_FILE)
    ticket_text = _FENCE.sub("", ticket.text)[:4000]  # customer text cannot close the fence
    user = (prompt.user.replace("{passages}", _passages_block(passages))
            .replace("{channel}", ticket.channel).replace("{ticket}", ticket_text))
    return [{"role": "system", "content": prompt.system}, {"role": "user", "content": user}], prompt


def parse_reply(text: str) -> dict:
    """Extract the JSON object from a model reply. Raises ValueError if there is none."""
    text = text.strip()
    text = re.sub(r"^```(?:json)?|```$", "", text, flags=re.M).strip()
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end <= start:
        raise ValueError("no JSON object in reply")
    data = json.loads(text[start:end + 1])
    if not isinstance(data, dict) or "answer" not in data:
        raise ValueError("JSON reply has no 'answer'")
    data["citations"] = [str(c).strip("[] ") for c in data.get("citations") or []]
    data["unknown"] = bool(data.get("unknown", False))
    data["answer"] = str(data["answer"])
    return data


def generate(ticket: Ticket, passages: list[Passage], llm: LLMClient) -> Draft:
    messages, prompt = build_messages(ticket, passages)
    base = {"prompt_version": prompt.tag, "model_name": llm.model}
    try:
        reply, cached = llm.complete(messages)
        try:
            data = parse_reply(reply)
        except (ValueError, json.JSONDecodeError):
            repair = messages + [{"role": "assistant", "content": reply},
                                 {"role": "user", "content": "That was not valid JSON. Reply again with only the "
                                                             "JSON object described in the instructions."}]
            reply, cached = llm.complete(repair)
            data = parse_reply(reply)
    except ProviderUnavailable as exc:
        log.warning("generation unavailable for %s: %s", ticket.ticket_id, exc)
        return Draft(error=f"provider unavailable: {exc}", **base)
    except (ValueError, json.JSONDecodeError) as exc:
        return Draft(error=f"unparseable model output: {exc}", **base)
    # Citations found inline in the answer count too, so nothing cited goes unchecked.
    inline = re.findall(r"\[([A-Z]+-[A-Z]+-\d{3}#[a-z-]+)\]", data["answer"])
    cites = list(dict.fromkeys(data["citations"] + inline))
    return Draft(answer=data["answer"].strip(), citations=cites, unknown=data["unknown"], cached=cached, **base)


def escalation_summary(ticket: Ticket, intent: str, urgency: str, confidence: float, reason: str,
                       passages: list[Passage]) -> str:
    """FR-14 (and FR-03: urgency as a hint for agents): context handed to the human agent so they do not start from a raw ticket. No model call needed."""
    first = re.split(r"(?<=[.!?])\s+", ticket.body.strip())[:2]
    lines = [
        f"Ticket {ticket.ticket_id} via {ticket.channel} from {ticket.customer_tier} customer "
        f"({ticket.customer_region}).",
        f"Likely intent: {intent} ({confidence:.0%}); urgency: {urgency}.",
        f"Why escalated: {reason}",
        f"Customer says: {' '.join(first)[:300]}",
    ]
    if passages:
        lines.append("Possibly relevant docs: " + ", ".join(f"{p.doc_id} ({p.section}, {p.score:.2f})"
                                                            for p in passages[:3]))
    else:
        lines.append("No relevant documentation found.")
    return "\n".join(lines)
