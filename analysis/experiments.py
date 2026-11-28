"""Design experiments on the DEVELOPMENT set only (validation is never used for tuning).

    python -m analysis.experiments

Produces docs/experiments.md and docs/experiments.json with:
  1. classifier accuracy / per-class precision via 5-fold cross-validation, and calibration
  2. chunking comparison (whole article vs section) and relevance-floor sweep for retrieval
  3. confidence threshold sweep: automation rate vs. wrong automatic answers
"""
from __future__ import annotations

import json
import sys

from pathlib import Path

import numpy as np
from sklearn.metrics import accuracy_score, precision_recall_fscore_support
from sklearn.model_selection import StratifiedKFold

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src import config  # noqa: E402
from src.classify import _model, ticket_text  # noqa: E402
from src.models import Classification, Scored  # noqa: E402
from src.retrieve import Retriever, build_index  # noqa: E402
from src.route import ALWAYS_ESCALATE, decide  # noqa: E402

OUT = config.ROOT / "docs"


def cv_predictions(tickets: list[dict]) -> list[dict]:
    texts = np.array([ticket_text(t) for t in tickets], dtype=object)
    y = np.array([t["labels"]["intent"] for t in tickets])
    preds: list[dict] = [{} for _ in tickets]
    routes = np.array([t["labels"]["expected_route"] for t in tickets])
    for train_idx, test_idx in StratifiedKFold(5, shuffle=True, random_state=7).split(texts, y):
        m = _model().fit(texts[train_idx], y[train_idx])
        a = _model().fit(texts[train_idx], routes[train_idx])
        auto_col = list(a.classes_).index("auto_respond")
        for i, p, pa in zip(test_idx, m.predict_proba(texts[test_idx]), a.predict_proba(texts[test_idx])):
            order = p.argsort()[::-1][:3]
            preds[i] = {"ranked": [(str(m.classes_[j]), float(p[j])) for j in order],
                        "answerability": float(pa[auto_col])}
    return preds


def calibration(preds, tickets, bands=5):
    rows = []
    for b in range(bands):
        lo, hi = b / bands, (b + 1) / bands
        grp = [(p["ranked"][0][1], p["ranked"][0][0] == t["labels"]["intent"]) for p, t in zip(preds, tickets)
               if lo <= p["ranked"][0][1] < hi or (b == bands - 1 and p["ranked"][0][1] == 1.0)]
        if grp:
            stated = sum(c for c, _ in grp) / len(grp)
            observed = sum(ok for _, ok in grp) / len(grp)
            rows.append({"band": f"{lo:.1f}-{hi:.1f}", "n": len(grp), "stated": round(stated, 3),
                         "observed": round(observed, 3), "gap": round(stated - observed, 3)})
    return rows


def retrieval_eval(tickets, retriever, floors):
    answerable = [t for t in tickets if t["labels"]["answerable_from_docs"] and t["labels"]["expected_doc_ids"]]
    not_ans = [t for t in tickets if not t["labels"]["answerable_from_docs"]]
    raw = {t["ticket_id"]: retriever.search(ticket_text(t), top_k=5, min_score=-1) for t in tickets}
    out = []
    for floor in floors:
        def kept(tid):
            return [p for p in raw[tid] if p.score >= floor]
        hit1 = np.mean([bool(kept(t["ticket_id"])) and kept(t["ticket_id"])[0].doc_id in t["labels"]["expected_doc_ids"]
                        for t in answerable])
        hit5 = np.mean([any(p.doc_id in t["labels"]["expected_doc_ids"] for p in kept(t["ticket_id"]))
                        for t in answerable])
        empty_ans = np.mean([not kept(t["ticket_id"]) for t in answerable])
        empty_not = np.mean([not kept(t["ticket_id"]) for t in not_ans])
        out.append({"floor": floor, "hit@1": round(hit1, 3), "hit@5": round(hit5, 3),
                    "empty_when_answerable": round(empty_ans, 3), "empty_when_not_answerable": round(empty_not, 3)})
    return out, raw


def threshold_sweep(preds, tickets, raw, floor, thresholds):
    rows = []
    for th in thresholds:
        auto = wrong = unsafe = correct_auto = missed = 0
        for p, t in zip(preds, tickets):
            (iv, ic), *alts = p["ranked"]
            c = Classification(intent=Scored(value=iv, confidence=ic), urgency=Scored(value="medium", confidence=1),
                               intent_alternatives=[Scored(value=a, confidence=b) for a, b in alts],
                               answerability=p["answerability"])
            passages = [x for x in raw[t["ticket_id"]] if x.score >= floor]
            d = decide(c, passages, config.CONFIDENCE_THRESHOLD, answer_threshold=th)
            should = t["labels"]["expected_route"] == "auto_respond"
            if d.action == "auto_respond":
                auto += 1
                ok = should and iv == t["labels"]["intent"]
                correct_auto += ok
                wrong += not ok
                unsafe += t["labels"]["must_not_auto_respond"]
            else:
                missed += should
        n = len(tickets)
        # A wrong automatic answer is weighted 3x an unnecessary escalation: it reaches the customer,
        # creates a complaint and still has to be handled by an agent afterwards.
        rows.append({"answer_threshold": th, "auto_rate": round(auto / n, 3),
                     "wrong_auto_share_of_auto": round(wrong / auto, 3) if auto else 0.0,
                     "correct_auto_rate": round(correct_auto / n, 3), "unnecessary_escalations": missed,
                     "wrong_autos": wrong, "cost_3to1": 3 * wrong + missed, "must_not_auto_violations": unsafe})
    return rows


def answerability_calibration(preds, tickets, bands=5):
    rows = []
    for b in range(bands):
        lo, hi = b / bands, (b + 1) / bands
        grp = [(p["answerability"], t["labels"]["expected_route"] == "auto_respond") for p, t in zip(preds, tickets)
               if lo <= p["answerability"] < hi or (b == bands - 1 and p["answerability"] == 1.0)]
        if grp:
            stated = sum(c for c, _ in grp) / len(grp)
            observed = sum(ok for _, ok in grp) / len(grp)
            rows.append({"band": f"{lo:.1f}-{hi:.1f}", "n": len(grp), "stated": round(stated, 3),
                         "observed": round(observed, 3), "gap": round(stated - observed, 3)})
    return rows


def main():
    tickets = json.loads(config.DEV_TICKETS_PATH.read_text(encoding="utf-8"))
    report: dict = {}

    print("1/3 classifier cross-validation ...")
    preds = cv_predictions(tickets)
    y = [t["labels"]["intent"] for t in tickets]
    yhat = [p["ranked"][0][0] for p in preds]
    pr, rc, f1, sup = precision_recall_fscore_support(y, yhat, zero_division=0)
    labels = sorted(set(y))
    report["classifier"] = {
        "accuracy": round(accuracy_score(y, yhat), 3),
        "macro_precision": round(float(np.mean(pr)), 3), "macro_recall": round(float(np.mean(rc)), 3),
        "must_escalate_recall": round(np.mean([a == b for a, b in zip(y, yhat) if a in ALWAYS_ESCALATE]), 3),
        "per_class": {lab: {"precision": round(float(p), 3), "recall": round(float(r), 3), "n": int(s)}
                      for lab, p, r, s in zip(labels, pr, rc, sup)},
        "calibration": calibration(preds, tickets),
        "answerability_calibration": answerability_calibration(preds, tickets),
    }

    print("2/3 retrieval: chunking comparison ...")
    floors = [0.0, 0.25, 0.3, 0.35, 0.4, 0.45, 0.5]
    report["retrieval"] = {}
    raw_by = {}
    for strategy in ("whole", "section"):
        # Chroma holds file locks on Windows, so experiment indexes live in storage/ rather than temp dirs.
        path = config.STORAGE_DIR / "experiments" / strategy
        build_index(strategy=strategy, path=path)
        r = Retriever(path=path)
        report["retrieval"][strategy], raw_by[strategy] = retrieval_eval(tickets, r, floors)

    print("3/3 threshold sweep ...")
    floor = config.RETRIEVAL_MIN_SCORE
    report["threshold_sweep"] = threshold_sweep(preds, tickets, raw_by["section"], floor,
                                                [0.0, 0.3, 0.4, 0.5, 0.55, 0.6, 0.65, 0.7, 0.75, 0.8, 0.9])
    OUT.mkdir(exist_ok=True)
    (OUT / "experiments.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in report["classifier"].items() if k != "per_class"}, indent=1))
    for s in ("whole", "section"):
        print(s); [print("  ", row) for row in report["retrieval"][s]]
    [print(row) for row in report["threshold_sweep"]]


if __name__ == "__main__":
    main()
