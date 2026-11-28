"""The full chain: ingest -> classify -> retrieve -> route -> generate -> validate -> finalise.

Orchestrated with LangGraph. Every ticket ends in exactly one Result (auto_respond, escalate
or block) and exactly one 'final' decision-log row, even when a stage raises.
Requirements: FR-01..FR-11. Acceptance criteria: A2-A8, A11.
"""
from __future__ import annotations

import logging
import time
import uuid
import warnings

warnings.filterwarnings("ignore", message=".*allowed_objects.*")
from typing import Any, Optional, TypedDict

from langgraph.graph import END, StateGraph

from . import config, generate as gen, guardrails, ingest, route
from .classify import Classifier
from .llm import LLMClient
from .logging_store import DecisionLog
from .models import Classification, Draft, GuardrailResult, Passage, Result, RouteDecision, Ticket
from .retrieve import Retriever
from . import telemetry

log = logging.getLogger(__name__)


def with_disclosure(answer: str, citations: list[dict]) -> str:
    """FR-13: every automatic reply says it was drafted automatically and names its source articles,
    so customers can decide how far to trust it (Ravi Menon, discovery interview 5)."""
    titles = list(dict.fromkeys(c["title"] for c in citations))
    source = f" from the article \"{titles[0]}\"" if len(titles) == 1 else (
        " from the articles " + ", ".join(f"\"{t}\"" for t in titles) if titles else "")
    return (f"{answer.strip()}\n\n(This reply was prepared automatically{source} in CloudServe's support "
            "documentation. A support engineer will pick it up if you reply.)")


class State(TypedDict, total=False):
    record: Any
    ticket: Ticket
    classification: Classification
    passages: list[Passage]
    context: list[Passage]
    decision: RouteDecision
    draft: Draft
    checks: list[GuardrailResult]
    result: Result
    errors: list[str]
    decision_ids: list[str]


class SupportPipeline:
    def __init__(self, classifier: Optional[Classifier] = None, retriever: Optional[Retriever] = None,
                 llm: Optional[LLMClient] = None, decision_log: Optional[DecisionLog] = None,
                 threshold: float = config.CONFIDENCE_THRESHOLD, run_id: str = ""):
        self.classifier = classifier or Classifier()
        self.retriever = retriever or Retriever()
        self.llm = llm or LLMClient()
        self.log = decision_log or DecisionLog()
        self.threshold = threshold
        self.run_id = run_id or f"RUN-{uuid.uuid4().hex[:8]}"
        self.graph = self._build_graph()
        # Warm up the embedding model so the one-off load is not counted as a ticket's latency.
        self.retriever.search("warm up")

    # ------------------------------------------------------------------ graph
    def _build_graph(self):
        g = StateGraph(State)
        g.add_node("ingest", self._ingest)
        g.add_node("classify", self._classify)
        g.add_node("retrieve", self._retrieve)
        g.add_node("route", self._route)
        g.add_node("generate", self._generate)
        g.add_node("validate", self._validate)
        g.set_entry_point("ingest")
        g.add_edge("ingest", "classify")
        g.add_edge("classify", "retrieve")
        g.add_edge("retrieve", "route")
        g.add_conditional_edges("route", lambda s: "generate" if s["decision"].action == "auto_respond" else END,
                                {"generate": "generate", END: END})
        g.add_edge("generate", "validate")
        g.add_edge("validate", END)
        return g.compile()

    def _safe(self, state: State, stage: str, fn) -> State:
        try:
            return fn(state)
        except Exception as exc:  # noqa: BLE001 - one bad stage must not lose the ticket
            log.exception("%s failed for %s", stage, getattr(state.get("ticket"), "ticket_id", "?"))
            return {"errors": state.get("errors", []) + [f"{stage}: {type(exc).__name__}: {exc}"]}

    def _ingest(self, s: State) -> State:
        return {"ticket": ingest.normalise(s["record"]), "errors": [], "decision_ids": []}

    def _classify(self, s: State) -> State:
        def run(s):
            c = self.classifier.classify(s["ticket"])
            did = self._write(s, "classification", action="classified",
                              reason=("fallback: could not classify" if c.fallback_used else
                                      f"intent {c.intent.value} ({c.intent.confidence:.2f}), "
                                      f"urgency {c.urgency.value} ({c.urgency.confidence:.2f})"),
                              model_name="tfidf-logreg-calibrated", model_version=c.model_version,
                              prediction=f"{c.intent.value}|{c.urgency.value}", confidence=c.intent.confidence,
                              alternatives=[a.model_dump() for a in c.intent_alternatives],
                              requirement_ids=["FR-02"])
            return {"classification": c, "decision_ids": s["decision_ids"] + [did]}
        out = self._safe(s, "classify", run)
        if "classification" not in out:
            out["classification"] = self.classifier._fallback("classify stage error")
        return out

    def _retrieve(self, s: State) -> State:
        def run(s):
            c = s["classification"]
            intent = None if c.fallback_used else c.intent.value
            # Prefixing the predicted intent's words helps when the customer's phrasing is far from the
            # documentation's: on the development set it narrowed the non-fluent retrieval gap from
            # 7.0 to 4.3 points (decisions.md D-13).
            query = f"{intent.replace('_', ' ')}: {s['ticket'].text}" if intent else s["ticket"].text
            passages = self.retriever.search(query, intent=intent)
            # The generator answers from the single best article, all of its sections (decisions.md D-12).
            context = self.retriever.article(passages[0].doc_id, passages[0].score) if passages else []
            return {"passages": passages, "context": context}
        out = self._safe(s, "retrieve", run)
        out.setdefault("passages", [])
        out.setdefault("context", [])
        return out

    def _route(self, s: State) -> State:
        c = s["classification"]
        d = route.decide(c, s["passages"], self.threshold, auto_enabled=config.auto_respond_enabled())
        out: State = {}
        # Input guardrail: customer text that tries to rewrite the instructions never reaches the model.
        integrity = guardrails.check_instruction_integrity(s["ticket"])
        if not integrity.passed:
            out["checks"] = [integrity]
            if d.action == "auto_respond":
                d = RouteDecision(action="escalate", rule="instruction_integrity", reason=integrity.detail,
                                  threshold_applied=d.threshold_applied, requirement_ids=["FR-11"])
        did = self._write(s, "routing", action=d.action, reason=d.reason, prediction=c.intent.value,
                          confidence=c.intent.confidence, threshold=d.threshold_applied,
                          sources=s["passages"], requirement_ids=d.requirement_ids)
        return out | {"decision": d, "decision_ids": s["decision_ids"] + [did]}

    def _generate(self, s: State) -> State:
        out = self._safe(s, "generate", lambda s: {"draft": gen.generate(s["ticket"], s["context"], self.llm)})
        out.setdefault("draft", Draft(error="generation stage error"))
        d = out["draft"]
        did = self._write(s, "generation", action="drafted" if not d.error else "failed",
                          reason=d.error or ("model said it does not know" if d.unknown else
                                             f"draft with {len(d.citations)} citation(s)"),
                          model_name=d.model_name, prediction=d.answer[:200], sources=s["context"],
                          prompt_version=d.prompt_version, requirement_ids=["FR-07", "FR-08"])
        out["decision_ids"] = s["decision_ids"] + [did]
        return out

    def _validate(self, s: State) -> State:
        d = s["draft"]
        if d.error or d.unknown:
            return {"checks": []}
        checks = guardrails.validate(s["ticket"], d, s["context"], s["classification"].intent.confidence,
                                     s["decision"].threshold_applied)
        blocked = [c.name for c in checks if not c.passed]
        did = self._write(s, "validation", action="block" if blocked else "pass",
                          reason=("; ".join(f"{c.name}: {c.detail}" for c in checks if not c.passed)
                                  or "all guardrails passed"),
                          guardrails={c.name: ("pass" if c.passed else "fail") for c in checks},
                          prompt_version=d.prompt_version, requirement_ids=["FR-11"])
        return {"checks": checks, "decision_ids": s["decision_ids"] + [did]}

    # ------------------------------------------------------------------ public
    def process(self, record: Any) -> Result:
        start = time.perf_counter()
        state: State = {"record": record}
        try:
            state = self.graph.invoke(state)
        except Exception as exc:  # noqa: BLE001 - last line of defence
            log.exception("pipeline crashed")
            state.setdefault("errors", []).append(f"pipeline: {type(exc).__name__}: {exc}")
        result = self._finalise(state, time.perf_counter() - start)
        telemetry.observe(result)
        return result

    def _finalise(self, s: State, elapsed: float) -> Result:
        ticket = s.get("ticket") or ingest.normalise(s.get("record"))
        c = s.get("classification")
        # everything retrieved: the ranked passages plus the full article given to the generator
        passages = list({p.chunk_id: p for p in s.get("passages", []) + s.get("context", [])}.values())
        decision = s.get("decision")
        draft = s.get("draft")
        checks = s.get("checks", [])
        errors = s.get("errors", [])
        intent = c.intent.value if c else ""
        conf = c.intent.confidence if c else 0.0
        blocked = [g.name for g in checks if not g.passed]

        if decision is None:
            action, reason = "escalate", "Processing failed before a routing decision; sent to an agent. " + "; ".join(errors)
        elif blocked:
            action = "block"
            reason = "Draft blocked by guardrail(s) and escalated: " + "; ".join(
                f"{g.name} ({g.detail})" for g in checks if not g.passed)
        elif decision.action == "auto_respond" and not config.auto_respond_enabled():
            # re-checked just before release, so a ticket in flight when the switch flips is not sent
            action, reason = "escalate", "Automatic answers were switched off (kill switch) while this ticket was in progress."
        elif decision.action == "auto_respond" and draft and not draft.error and not draft.unknown and draft.answer:
            action, reason = "auto_respond", decision.reason
        elif decision.action == "auto_respond":
            why = (draft.error if draft and draft.error else
                   "the model said the documentation does not answer this" if draft and draft.unknown else
                   "no draft was produced")
            action, reason = "escalate", f"{decision.reason} Escalated because {why}."
        else:
            action, reason = "escalate", decision.reason

        sent = action == "auto_respond"
        by_id = {p.chunk_id: p for p in passages}
        citations = ([{"chunk_id": cid, "doc_id": by_id[cid].doc_id, "title": by_id[cid].title,
                       "section": by_id[cid].section} for cid in draft.citations if cid in by_id]
                     if sent and draft else [])
        summary = "" if sent else gen.escalation_summary(ticket, intent, c.urgency.value if c else "unknown",
                                                         conf, reason, s.get("passages", []))
        did = self._write(s | {"ticket": ticket}, "final", action=action, reason=reason, prediction=intent,
                          confidence=conf, threshold=decision.threshold_applied if decision else None,
                          sources=passages, guardrails={g.name: ("pass" if g.passed else "fail") for g in checks},
                          prompt_version=draft.prompt_version if draft else "",
                          requirement_ids=decision.requirement_ids if decision else [])
        return Result(
            ticket_id=ticket.ticket_id, channel=ticket.channel, action=action, reason=reason,
            intent=intent, intent_confidence=conf,
            urgency=c.urgency.value if c else "", urgency_confidence=c.urgency.confidence if c else 0.0,
            response=with_disclosure(draft.answer, citations) if sent and draft else "", citations=citations,
            retrieved=[{"chunk_id": p.chunk_id, "doc_id": p.doc_id, "score": p.score} for p in passages],
            escalation_summary=summary, guardrails=checks, blocked_by=blocked,
            latency_seconds=round(elapsed, 4), errors=errors + ticket.ingest_warnings,
            prompt_version=draft.prompt_version if draft else "",
            from_cache=bool(draft and draft.cached),
            decision_ids=s.get("decision_ids", []) + [did],
        )

    def _write(self, s: State, stage: str, *, action: str, reason: str, sources: list[Passage] | None = None,
               guardrails: dict | None = None, **kw) -> str:
        t = s.get("ticket")
        return self.log.write(
            run_id=self.run_id, ticket_id=t.ticket_id if t else "unknown", stage=stage,
            input_summary=(t.text if t else "")[:300], action_taken=action, reason=reason,
            sources_used=[{"doc_id": p.doc_id, "chunk_id": p.chunk_id, "score": p.score} for p in sources or []],
            guardrail_results=guardrails, **kw)
