"""Runs the specification (PR-04) and review (PR-03) prompts and saves their output to docs/prompt_runs/.

    python -m scripts.run_design_prompts spec FR-11
    python -m scripts.run_design_prompts review src/guardrails.py FR-11 NFR-04

These prompts help the student design and review; they never run inside the support pipeline.
The output is a draft to be triaged, and the triage is recorded in the Stage 3 workbook.
"""
from __future__ import annotations

import argparse
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src import config, prompts  # noqa: E402
from src.llm import LLMClient  # noqa: E402

REQUIREMENTS = {
    "FR-01": ("Accept tickets from email, live chat, documentation comments and the community forum and normalise "
              "them into one representation, keeping the original text and channel.",
              "Four channels behave differently; chat has no subject; a channel quirk must not break later stages."),
    "FR-05": ("Answer automatically only when intent confidence and a calibrated answerability estimate both meet "
              "thresholds chosen from development data; otherwise escalate with a reason a manager can read.",
              "Head of support: 'I would rather it said nothing than said something wrong.' 49% of escalations "
              "were answerable from docs."),
    "FR-11": ("Every draft must pass checks for private data, grounding, instruction manipulation and commitments "
              "before release; any failure blocks the reply and escalates.",
              "Engineers screenshot wrong answers; billing commitments become contractual; another customer's data "
              "must never appear."),
    "NFR-04": ("No customer's private data in any sent reply (zero occurrences).",
               "Every ticket carries a customer name and ID; the system serves 200+ corporate customers."),
}


def main() -> None:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("spec")
    s.add_argument("req_id")
    r = sub.add_parser("review")
    r.add_argument("file")
    r.add_argument("req_ids", nargs="+")
    a = ap.parse_args()
    llm = LLMClient()
    out_dir = config.ROOT / "docs" / "prompt_runs"
    out_dir.mkdir(parents=True, exist_ok=True)

    if a.cmd == "spec":
        p = prompts.load("PR-04_requirement_to_spec.md", folder="specification")
        req, ev = REQUIREMENTS[a.req_id]
        user = p.user.replace("{req_id}", a.req_id).replace("{requirement}", req).replace("{evidence}", ev)
        name = f"{date.today()}_{p.id}_{a.req_id}.md"
    else:
        p = prompts.load("PR-03_component_review.md", folder="review")
        code = (config.ROOT / a.file).read_text(encoding="utf-8")
        reqs = "\n".join(f"- {rid}: {REQUIREMENTS[rid][0]}" for rid in a.req_ids)
        user = p.user.replace("{requirements}", reqs).replace("{filename}", a.file).replace("{code}", code)
        name = f"{date.today()}_{p.id}_{Path(a.file).stem}.md"
    text, _ = llm.complete([{"role": "system", "content": p.system}, {"role": "user", "content": user}],
                           max_tokens=1200)
    out = out_dir / name
    out.write_text(f"<!-- {p.tag}, model {llm.model}, {date.today()} -->\n\n{text}\n", encoding="utf-8")
    print(text)
    print(f"\nsaved {out}")


if __name__ == "__main__":
    main()
