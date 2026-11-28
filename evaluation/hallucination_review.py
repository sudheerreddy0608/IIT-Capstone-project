"""Hallucination and citation review: two assessors over a sample of sent answers.

Step 1, build the review sheet (assessor A is the PR-02 model judge; it is skipped if no key is set):
    python -m evaluation.hallucination_review prepare --results evaluation/results/validation/results.jsonl \
        --out evaluation/review/review_sheet.csv --sample 50
Step 2, a person fills in the columns  human_verdict (supported / unsupported)  and  human_citations_ok (yes / no).
Step 3, score it:
    python -m evaluation.hallucination_review score --sheet evaluation/review/review_sheet.csv

The score step reports the hallucination rate and citation accuracy from the human verdicts, and the
agreement rate between the two assessors (Evaluation Framework, tier 2).
"""
from __future__ import annotations

import argparse
import csv
import json
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src import config, prompts  # noqa: E402
from src.generate import parse_reply  # noqa: E402
from src.llm import LLMClient, ProviderUnavailable  # noqa: E402
from src.retrieve import Retriever  # noqa: E402

FIELDS = ["ticket_id", "ticket_text", "answer", "cited_passages", "judge_verdict", "judge_unsupported_claims",
          "judge_citations_ok", "human_verdict", "human_citations_ok", "human_notes"]


def prepare(results_path: Path, out: Path, sample: int, seed: int) -> None:
    rows = [json.loads(line) for line in results_path.read_text(encoding="utf-8").splitlines() if line.strip()]
    sent = [r for r in rows if r["action"] == "auto_respond"]
    random.Random(seed).shuffle(sent)
    picked = sent[:sample]
    retriever = Retriever()
    chunks = retriever.col.get(include=["documents"])
    text_by_id = dict(zip(chunks["ids"], chunks["documents"]))
    tickets = {}
    for p in config.DATA_DIR.glob("*tickets*.json"):
        tickets.update({t["ticket_id"]: t for t in json.loads(p.read_text(encoding="utf-8"))})
    judge = prompts.load("PR-02_grounding_judge.md", folder="evaluation")
    llm = LLMClient()
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, FIELDS)
        w.writeheader()
        for r in picked:
            cited = "\n\n".join(f"[{c['chunk_id']}] {text_by_id.get(c['chunk_id'], '')}" for c in r["citations"])
            row = {"ticket_id": r["ticket_id"], "answer": r["response"], "cited_passages": cited,
                   "ticket_text": (tickets.get(r["ticket_id"], {}).get("body") or "")[:500]}
            # judge the answer itself: the fixed disclosure footer (FR-13) is not a claim
            answer = r["response"].split("\n\n(This reply was prepared automatically")[0]
            # every section of the cited article(s), since answers may restate a sibling section
            docs = {c["doc_id"] for c in r["citations"]}
            context = "\n\n".join(f"[{cid}] {txt}" for cid, txt in text_by_id.items() if cid.split("#")[0] in docs)
            row["answer"] = answer
            try:
                reply, _ = llm.complete([
                    {"role": "system", "content": judge.system},
                    {"role": "user", "content": judge.user.replace("{passages}", context).replace("{answer}", answer)},
                ], max_tokens=1500)
                data = json.loads(reply[reply.find("{"): reply.rfind("}") + 1])
                row.update(judge_verdict=data.get("verdict", ""),
                           judge_unsupported_claims="; ".join(data.get("unsupported_claims", [])),
                           judge_citations_ok="yes" if data.get("citations_correct") else "no")
            except (ProviderUnavailable, ValueError) as exc:
                row.update(judge_verdict=f"not judged ({exc})"[:80])
            w.writerow(row)
    print(f"wrote {len(picked)} answers to {out} (of {len(sent)} sent). Fill in human_verdict and human_citations_ok.")


def score(sheet: Path) -> None:
    rows = list(csv.DictReader(open(sheet, encoding="utf-8")))
    done = [r for r in rows if r["human_verdict"].strip().lower() in ("supported", "unsupported")]
    if not done:
        sys.exit("no human verdicts filled in yet")
    unsupported = sum(r["human_verdict"].strip().lower() == "unsupported" for r in done)
    cites = [r for r in done if r["human_citations_ok"].strip().lower() in ("yes", "no")]
    both = [r for r in done if r["judge_verdict"] in ("supported", "unsupported")]
    agree = sum(r["judge_verdict"] == r["human_verdict"].strip().lower() for r in both)
    result = {
        "answers_reviewed": len(done),
        "hallucination_rate_pct": round(100 * unsupported / len(done), 1),
        "citation_accuracy_pct": round(100 * sum(r["human_citations_ok"].strip().lower() == "yes" for r in cites)
                                       / len(cites), 1) if cites else None,
        "assessor_agreement_pct": round(100 * agree / len(both), 1) if both else None,
        "answers_judged_by_both": len(both),
    }
    out = sheet.with_suffix(".summary.json")
    out.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps(result, indent=2))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("prepare")
    p.add_argument("--results", type=Path, required=True)
    p.add_argument("--out", type=Path, default=Path("evaluation/review/review_sheet.csv"))
    p.add_argument("--sample", type=int, default=50)
    p.add_argument("--seed", type=int, default=13)
    s = sub.add_parser("score")
    s.add_argument("--sheet", type=Path, required=True)
    a = ap.parse_args()
    prepare(a.results, a.out, a.sample, a.seed) if a.cmd == "prepare" else score(a.sheet)


if __name__ == "__main__":
    main()
