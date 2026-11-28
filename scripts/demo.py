"""Live demonstration: runs the demo tickets one by one and prints what happened and why.

    python -m scripts.demo                     # data/demo_tickets.json
    python -m scripts.demo --input other.json  # any ticket file
"""
from __future__ import annotations

import argparse
import json
import logging
import sys
import textwrap
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src import config  # noqa: E402

COLOURS = {"auto_respond": "\033[32m", "escalate": "\033[33m", "block": "\033[31m"}
RESET = "\033[0m"


def show(r) -> None:
    c = COLOURS.get(r.action, "")
    print("=" * 88)
    print(f"{r.ticket_id}  [{r.channel}]   {c}{r.action.upper()}{RESET}   ({r.latency_seconds:.2f}s)")
    print(f"intent: {r.intent} ({r.intent_confidence:.0%})   urgency: {r.urgency}")
    print("why:   " + textwrap.fill(r.reason, 80, subsequent_indent="       "))
    if r.response:
        print("\nREPLY SENT TO CUSTOMER:")
        print(textwrap.indent(textwrap.fill(r.response, 84), "  "))
        print("sources: " + ", ".join(f"{c['chunk_id']} ({c['title']})" for c in r.citations))
    else:
        print("\nHANDED TO AGENT:")
        print(textwrap.indent(r.escalation_summary, "  "))
    for g in r.guardrails:
        mark = "pass" if g.passed else "BLOCK"
        print(f"  guardrail {g.name:<22} {mark:<6} {g.detail[:60]}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", type=Path, default=config.DATA_DIR / "demo_tickets.json")
    args = ap.parse_args()
    logging.basicConfig(level="ERROR")
    from src.pipeline import SupportPipeline
    pipe = SupportPipeline(run_id="DEMO")
    print(f"model: {config.MODEL_NAME}   key configured: {bool(config.LLM_API_KEY)}   "
          f"auto-respond enabled: {config.auto_respond_enabled()}")
    for record in json.loads(args.input.read_text(encoding="utf-8")):
        show(pipe.process(record))
    print("=" * 88)
    print("All decisions for this demo are in storage/decisions.db (run_id = 'DEMO').")


if __name__ == "__main__":
    main()
