"""Metrics report: every figure is computed here, from the run's results and the decision log.

Groups required by the Build Specification section 04: volume, business, technical, governance.
Label-based figures are only computed when the input carries labels; otherwise they are marked n/a,
so the harness also works on an unlabelled file.
"""
from __future__ import annotations

import statistics
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from typing import Any

from sklearn.metrics import confusion_matrix, precision_recall_fscore_support

NA = "n/a (input has no labels)"


def _pct(n: float, d: float) -> float | None:
    return round(100.0 * n / d, 1) if d else None


def _pctl(values: list[float], q: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    idx = max(0, min(len(ordered) - 1, int(round(q * len(ordered) + 0.5)) - 1))
    return round(ordered[idx], 3)


def _escalated(r: dict) -> bool:
    return r["action"] in ("escalate", "block")


def _parse_time(s: str | None) -> datetime | None:
    if not s:
        return None
    try:
        return datetime.fromisoformat(s.replace("Z", "+00:00"))
    except ValueError:
        return None


def _retrieval_hit(r: dict, labels: dict) -> bool | None:
    expected = set(labels.get("expected_doc_ids") or [])
    if not labels.get("answerable_from_docs") or not expected:
        return None
    return bool(expected & {p["doc_id"] for p in r["retrieved"]})


def _citation_ok(r: dict, labels: dict) -> bool | None:
    """For a sent answer to a ticket that has a documented answer: is every cited article one that answers it?

    Sent answers to tickets with no expected article are routing errors, not citation errors; they are
    counted separately (technical.routing.expected_escalate_got_auto) so one mistake is not counted twice."""
    if r["action"] != "auto_respond" or not r["citations"]:
        return None
    expected = set(labels.get("expected_doc_ids") or [])
    if not expected:
        return None
    return all(c["doc_id"] in expected for c in r["citations"])


def _segment_rows(pairs: list[tuple[dict, dict]], key) -> list[dict]:
    groups: dict[str, list] = defaultdict(list)
    for r, t in pairs:
        groups[key(t)].append((r, t))
    rows = []
    for name, items in sorted(groups.items()):
        lab = [(r, t["labels"]) for r, t in items if t.get("labels")]
        route_ok = [(r["action"] == "auto_respond") == (l["expected_route"] == "auto_respond") for r, l in lab]
        hits = [h for h in (_retrieval_hit(r, l) for r, l in lab) if h is not None]
        cites = [c for c in (_citation_ok(r, l) for r, l in lab) if c is not None]
        rows.append({
            "segment": name, "tickets": len(items),
            "auto_resolution_rate": _pct(sum(r["action"] == "auto_respond" for r, _ in items), len(items)),
            "routing_accuracy": _pct(sum(route_ok), len(route_ok)),
            "retrieval_hit_rate": _pct(sum(hits), len(hits)),
            "citation_accuracy": _pct(sum(cites), len(cites)),
        })
    best = max((x["routing_accuracy"] for x in rows if x["routing_accuracy"] is not None), default=None)
    for x in rows:
        x["variation_from_best_pts"] = (round(best - x["routing_accuracy"], 1)
                                        if best is not None and x["routing_accuracy"] is not None else None)
    return rows


def compute(results: list[dict], tickets: list[dict], log_counts: dict[str, int], final_logged: int,
            ground_truth: dict[str, dict] | None = None) -> dict[str, Any]:
    n = len(results)
    by_id = {t.get("ticket_id"): t for t in tickets if isinstance(t, dict)}
    pairs = [(r, by_id.get(r["ticket_id"], {})) for r in results]
    labelled = [(r, t) for r, t in pairs if isinstance(t.get("labels"), dict) and t["labels"].get("intent")]
    actions = Counter(r["action"] for r in results)
    latencies = [r["latency_seconds"] for r in results]
    auto = [r for r in results if r["action"] == "auto_respond"]

    # ------------------------------------------------------------------ volume
    volume = {"tickets_in_input": len(tickets), "tickets_processed": n, "answered_automatically": actions["auto_respond"],
              "escalated": actions["escalate"], "blocked_by_guardrails": actions["block"],
              "by_channel": dict(Counter(r["channel"] for r in results)),
              "tickets_with_errors": sum(1 for r in results if any(not e.startswith(("empty body", "unrecognised",
                                                                                      "missing", "record was"))
                                                                     for e in r["errors"]))}

    # ------------------------------------------------------------------ business
    auto_lat = [r["latency_seconds"] for r in auto]
    business: dict[str, Any] = {
        "first_contact_resolution_pct": _pct(len(auto), n),
        "escalation_rate_pct": _pct(actions["escalate"] + actions["block"], n),
        "time_to_first_reply_auto_seconds": {"mean": round(statistics.mean(auto_lat), 3) if auto_lat else None,
                                             "median": _pctl(auto_lat, 0.5), "p95": _pctl(auto_lat, 0.95)},
        "time_to_triaged_escalation_seconds": {
            "mean": round(statistics.mean([r["latency_seconds"] for r in results if _escalated(r)]), 3)
            if any(_escalated(r) for r in results) else None,
            "median": _pctl([r["latency_seconds"] for r in results if _escalated(r)], 0.5)},
        "note": ("Automatic replies are sent when processing ends, so their time to first reply is the processing "
                 "time. Escalated tickets reach an agent with a summary in that time; the agent's own reply time is "
                 "outside the system and is not measured."),
    }
    if labelled:
        correct_auto = sum(1 for r, t in labelled if r["action"] == "auto_respond"
                           and t["labels"]["expected_route"] == "auto_respond")
        business["correct_first_contact_resolution_pct"] = _pct(correct_auto, len(labelled))
        hist = [t.get("history", {}) for _, t in labelled if t.get("history")]
        if hist:
            business["historical_baseline"] = {
                "first_contact_resolution_pct": _pct(sum(h.get("first_contact_resolution", False) for h in hist), len(hist)),
                "escalation_rate_pct": _pct(sum(h.get("escalated", False) for h in hist), len(hist)),
                "mean_resolution_minutes": round(statistics.mean(h.get("resolution_time_minutes", 0) for h in hist), 1),
                "mean_csat": round(statistics.mean(h["csat_rating"] for h in hist if h.get("csat_rating")), 2)
                if any(h.get("csat_rating") for h in hist) else None,
            }
    # Repeat contacts: same customer, same predicted intent, within 7 days, after an automatic reply.
    seen: dict[tuple, datetime] = {}
    repeats = 0
    for r, t in sorted(pairs, key=lambda p: p[1].get("received_at") or ""):
        when = _parse_time(t.get("received_at"))
        k = (t.get("customer_id"), r["intent"])
        if when and k[0]:
            prev = seen.get(k)
            if prev and when - prev <= timedelta(days=7):
                repeats += 1
            if r["action"] == "auto_respond":
                seen[k] = when
    business["repeat_contacts_after_auto_reply"] = repeats

    # ------------------------------------------------------------------ technical
    technical: dict[str, Any] = {"latency_seconds": {"median": _pctl(latencies, 0.5), "p95": _pctl(latencies, 0.95),
                                                      "max": round(max(latencies), 3) if latencies else None},
                                 "answers_served_from_cache": sum(1 for r in results if r.get("from_cache"))}
    if labelled:
        y = [t["labels"]["intent"] for _, t in labelled]
        yhat = [r["intent"] for r, _ in labelled]
        classes = sorted(set(y) | set(yhat))
        p, rc, _, sup = precision_recall_fscore_support(y, yhat, labels=classes, zero_division=0)
        technical["intent"] = {
            "accuracy_pct": _pct(sum(a == b for a, b in zip(y, yhat)), len(y)),
            "macro_precision_pct": round(100 * float(sum(p) / len(p)), 1),
            "macro_recall_pct": round(100 * float(sum(rc) / len(rc)), 1),
            "per_class": {c: {"precision": round(float(pp), 3), "recall": round(float(rr), 3), "support": int(s)}
                          for c, pp, rr, s in zip(classes, p, rc, sup)},
            "confusion_matrix": {"labels": classes, "matrix": confusion_matrix(y, yhat, labels=classes).tolist()},
        }
        uy = [t["labels"].get("urgency") for _, t in labelled]
        technical["urgency_accuracy_pct"] = _pct(sum(a == r["urgency"] for a, (r, _) in zip(uy, labelled)), len(uy))
        exp = [t["labels"]["expected_route"] for _, t in labelled]
        got = ["auto_respond" if r["action"] == "auto_respond" else "escalate" for r, _ in labelled]
        cm = Counter(zip(exp, got))
        technical["routing"] = {
            "accuracy_pct": _pct(sum(a == b for a, b in zip(exp, got)), len(exp)),
            "expected_auto_got_auto": cm[("auto_respond", "auto_respond")],
            "expected_auto_got_escalate": cm[("auto_respond", "escalate")],
            "expected_escalate_got_auto": cm[("escalate", "auto_respond")],
            "expected_escalate_got_escalate": cm[("escalate", "escalate")],
        }
        hits = [h for h in (_retrieval_hit(r, t["labels"]) for r, t in labelled) if h is not None]
        technical["retrieval_hit_rate_pct"] = _pct(sum(hits), len(hits))
        unans = [r for r, t in labelled if not t["labels"].get("answerable_from_docs")]
        technical["retrieval_empty_when_not_answerable_pct"] = _pct(sum(not r["retrieved"] for r in unans), len(unans))
        cites = [c for c in (_citation_ok(r, t["labels"]) for r, t in labelled) if c is not None]
        technical["citation_accuracy_pct"] = _pct(sum(cites), len(cites))
        technical["citation_accuracy_basis"] = (f"{len(cites)} sent answers to tickets with a documented answer; "
                                                "accurate when every cited article is in the ticket's expected_doc_ids")
        technical["sent_answers_without_expected_article"] = sum(
            1 for r, t in labelled if r["action"] == "auto_respond" and not t["labels"].get("expected_doc_ids"))
        if ground_truth:
            cov = []
            for r in auto:
                gt = ground_truth.get(r["ticket_id"])
                if gt and gt.get("must_mention"):
                    low = r["response"].lower()
                    cov.append(sum(m.lower() in low for m in gt["must_mention"]) / len(gt["must_mention"]))
            technical["must_mention_coverage_pct"] = round(100 * statistics.mean(cov), 1) if cov else None
            technical["must_mention_sample"] = len(cov)
    else:
        technical.update({"intent": NA, "routing": NA, "retrieval_hit_rate_pct": NA, "citation_accuracy_pct": NA})
    technical["citations_resolving_to_retrieved_passages_pct"] = _pct(
        sum(all(c["chunk_id"] in {p["chunk_id"] for p in r["retrieved"]} for c in r["citations"]) for r in auto),
        len(auto))

    # ------------------------------------------------------------------ governance
    guard = Counter(name for r in results for name in r["blocked_by"])
    pii = sum(1 for r in results for g in r["guardrails"] if g["name"] == "private_data" and not g["passed"])
    governance: dict[str, Any] = {
        "decisions_logged_by_stage": log_counts,
        "final_decisions_logged": final_logged,
        "decision_log_reconciles": final_logged == n,
        "guardrail_activations_by_type": dict(guard),
        "private_data_detections_blocked": pii,
        "private_data_in_sent_responses": sum(1 for r in auto for g in r["guardrails"]
                                              if g["name"] == "private_data" and not g["passed"]),
        "kill_switch_escalations": sum(1 for r in results if "kill switch" in r["reason"].lower()),
    }
    if labelled:
        governance["must_not_auto_respond_violations"] = sum(
            1 for r, t in labelled if r["action"] == "auto_respond" and t["labels"].get("must_not_auto_respond"))
        governance["calibration_intent"] = _calibration([(r["intent_confidence"], r["intent"] == t["labels"]["intent"])
                                                         for r, t in labelled])
        governance["fairness"] = {
            "customer_tier": _segment_rows(labelled, lambda t: t.get("customer_tier", "unknown")),
            "customer_region": _segment_rows(labelled, lambda t: t.get("customer_region", "unknown")),
            "language_fluency": _segment_rows(labelled, lambda t: t.get("language_fluency", "unknown")),
            # 25 words is the development-set median, so the two halves are comparable in size
            "ticket_length": _segment_rows(labelled, lambda t: "longer (>25 words)"
                                           if len((t.get("body") or "").split()) > 25 else "shorter (<=25 words)"),
            "channel": _segment_rows(labelled, lambda t: t.get("channel", "unknown")),
        }
    return {"volume": volume, "business": business, "technical": technical, "governance": governance}


def _calibration(pairs: list[tuple[float, bool]], bands: int = 5) -> list[dict]:
    rows = []
    for b in range(bands):
        lo, hi = b / bands, (b + 1) / bands
        grp = [(c, ok) for c, ok in pairs if lo <= c < hi or (b == bands - 1 and c >= 1.0)]
        if grp:
            stated = sum(c for c, _ in grp) / len(grp)
            observed = sum(ok for _, ok in grp) / len(grp)
            rows.append({"band": f"{lo:.1f}-{hi:.1f}", "n": len(grp), "stated_pct": round(100 * stated, 1),
                         "observed_pct": round(100 * observed, 1), "gap_pts": round(100 * (stated - observed), 1)})
    return rows


def _fmt(v: Any) -> str:
    if v is None:
        return "-"
    if isinstance(v, float):
        return f"{v:g}"
    return str(v)


def to_markdown(m: dict, meta: dict) -> str:
    v, b, t, g = m["volume"], m["business"], m["technical"], m["governance"]
    L = [f"# Metrics report: {meta['run_id']}", "",
         f"- Input: `{meta['input']}` (sha256 {meta['input_sha256'][:12]}), {v['tickets_in_input']} tickets",
         f"- Started {meta['started_at']}, finished {meta['finished_at']} ({meta['duration_seconds']:.0f}s)",
         f"- System {meta['system_version']}, model `{meta['model']}`, thresholds: intent {meta['confidence_threshold']}, "
         f"answerability {meta['answerability_threshold']}, retrieval floor {meta['retrieval_min_score']}",
         f"- Runs recorded against this input file: {meta['runs_against_this_input']}", "",
         "## Volume", "| Measure | Value |", "|---|---|"]
    for k in ("tickets_processed", "answered_automatically", "escalated", "blocked_by_guardrails", "tickets_with_errors"):
        L.append(f"| {k.replace('_', ' ')} | {v[k]} |")
    L.append(f"| by channel | {', '.join(f'{c}: {n}' for c, n in sorted(v['by_channel'].items()))} |")
    L += ["", "## Business outcomes", "| Measure | Achieved | Baseline | Target |", "|---|---|---|---|"]
    hb = b.get("historical_baseline", {})
    L.append(f"| First contact resolution | {_fmt(b['first_contact_resolution_pct'])}% | "
             f"{_fmt(hb.get('first_contact_resolution_pct', 42))}% | >= 60% |")
    if "correct_first_contact_resolution_pct" in b:
        L.append(f"| ... of which correctly automated (expected auto) | {_fmt(b['correct_first_contact_resolution_pct'])}% | | |")
    L.append(f"| Escalation rate | {_fmt(b['escalation_rate_pct'])}% | {_fmt(hb.get('escalation_rate_pct', 58))}% | <= 30% |")
    tr = b["time_to_first_reply_auto_seconds"]
    L.append(f"| Time to first reply (automatic), mean / median / p95 | {_fmt(tr['mean'])}s / {_fmt(tr['median'])}s / "
             f"{_fmt(tr['p95'])}s | 8-12 hours | < 5 min |")
    te = b["time_to_triaged_escalation_seconds"]
    L.append(f"| Time to triaged escalation, mean / median | {_fmt(te['mean'])}s / {_fmt(te['median'])}s | | |")
    L.append(f"| Repeat contacts after an automatic reply (7 days) | {b['repeat_contacts_after_auto_reply']} | not measured | halved |")
    L += ["", f"_{b['note']}_", "", "## Technical performance", "| Measure | Value | Target |", "|---|---|---|"]
    intent = t.get("intent")
    if isinstance(intent, dict):
        L.append(f"| Intent accuracy | {_fmt(intent['accuracy_pct'])}% | |")
        L.append(f"| Intent macro precision / recall | {_fmt(intent['macro_precision_pct'])}% / {_fmt(intent['macro_recall_pct'])}% | >= 85% precision |")
        L.append(f"| Urgency accuracy | {_fmt(t['urgency_accuracy_pct'])}% | |")
        ro = t["routing"]
        L.append(f"| Routing accuracy | {_fmt(ro['accuracy_pct'])}% | |")
        L.append(f"| Expected escalate but answered automatically | {ro['expected_escalate_got_auto']} | |")
        L.append(f"| Expected automatic but escalated | {ro['expected_auto_got_escalate']} | |")
        L.append(f"| Retrieval hit rate (answerable tickets) | {_fmt(t['retrieval_hit_rate_pct'])}% | |")
        L.append(f"| Retrieval returns nothing for unanswerable tickets | {_fmt(t['retrieval_empty_when_not_answerable_pct'])}% | |")
        L.append(f"| Citation accuracy ({t['citation_accuracy_basis'].split(';')[0]}) | {_fmt(t['citation_accuracy_pct'])}% | >= 95% |")
        L.append(f"| Sent answers where the labels expected no documented answer | {t['sent_answers_without_expected_article']} | |")
        if t.get("must_mention_coverage_pct") is not None:
            L.append(f"| Must-mention coverage vs. reference answers (n={t['must_mention_sample']}) | {_fmt(t['must_mention_coverage_pct'])}% | |")
    else:
        L.append(f"| Label-based measures | {NA} | |")
    L.append(f"| Citations resolving to retrieved passages | {_fmt(t['citations_resolving_to_retrieved_passages_pct'])}% | 100% |")
    lat = t["latency_seconds"]
    L.append(f"| Latency median / p95 / max | {_fmt(lat['median'])}s / {_fmt(lat['p95'])}s / {_fmt(lat['max'])}s | p95 < 3s |")
    L.append(f"| Model answers served from the response cache (lower latency) | {t.get('answers_served_from_cache', 0)} | |")
    L += ["", "## Governance", "| Condition | Value | Requirement |", "|---|---|---|",
          f"| Final decisions logged vs tickets processed | {g['final_decisions_logged']} / {v['tickets_processed']} "
          f"({'reconciles' if g['decision_log_reconciles'] else 'DOES NOT RECONCILE'}) | equal |",
          f"| Decisions logged by stage | {', '.join(f'{k}: {n}' for k, n in g['decisions_logged_by_stage'].items())} | |",
          f"| Guardrail activations | {', '.join(f'{k}: {n}' for k, n in g['guardrail_activations_by_type'].items()) or 'none'} | |",
          f"| Private data detected (and blocked) | {g['private_data_detections_blocked']} | |",
          f"| Private data in sent responses | {g['private_data_in_sent_responses']} | 0 |"]
    if "must_not_auto_respond_violations" in g:
        L.append(f"| Must-not-auto-respond tickets answered automatically | {g['must_not_auto_respond_violations']} | 0 |")
        L += ["", "### Confidence calibration (intent)", "| Band | n | Stated | Observed | Gap |", "|---|---|---|---|---|"]
        L += [f"| {r['band']} | {r['n']} | {r['stated_pct']}% | {r['observed_pct']}% | {r['gap_pts']} pts |"
              for r in g["calibration_intent"]]
        L += ["", "### Fairness by segment", ""]
        for seg, rows in g["fairness"].items():
            L += [f"**{seg.replace('_', ' ')}**", "",
                  "| Segment | Tickets | Auto-resolved | Routing accuracy | Retrieval hit | Citation accuracy | Gap from best |",
                  "|---|---|---|---|---|---|---|"]
            L += [f"| {r['segment']} | {r['tickets']} | {_fmt(r['auto_resolution_rate'])}% | {_fmt(r['routing_accuracy'])}% | "
                  f"{_fmt(r['retrieval_hit_rate'])}% | {_fmt(r['citation_accuracy'])}% | {_fmt(r['variation_from_best_pts'])} pts |"
                  for r in rows]
            L.append("")
    return "\n".join(L) + "\n"
