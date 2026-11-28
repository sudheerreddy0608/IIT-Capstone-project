"""Unattended evaluation run over any ticket file.

    python -m evaluation.harness --input data/validation_tickets.json --output evaluation/results/validation

Processes every ticket, never stops on a bad one, and writes to the output directory:
    results.jsonl       one line per ticket (written as it goes)
    metrics.json        every figure in the metrics report
    metrics_report.md   the same, readable
    decision_log.csv    the decision-log rows for this run (also kept in storage/decisions.db)
Every run is appended to evaluation/run_registry.jsonl (date, input hash, counts), which is how the
report states when, and how many times, an evaluation set was run.
Requirement: FR-12. Acceptance criteria: A9, A10.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import logging
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from evaluation import metrics as M  # noqa: E402
from src import config  # noqa: E402

REGISTRY = config.ROOT / "evaluation" / "run_registry.jsonl"
log = logging.getLogger("harness")


def load_tickets(path: Path) -> list:
    """Accepts a JSON list, an object with a 'tickets' list, or JSON Lines."""
    raw = path.read_bytes().decode("utf-8-sig", errors="replace").strip()
    if not raw:
        return []
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        data = []
        for i, line in enumerate(raw.splitlines(), 1):
            line = line.strip()
            if not line:
                continue
            try:
                data.append(json.loads(line))
            except json.JSONDecodeError:
                log.warning("line %d is not valid JSON; it is processed as raw text", i)
                data.append({"ticket_id": f"LINE-{i}", "body": line})
    if isinstance(data, dict):
        data = data.get("tickets") or data.get("data") or [data]
    return data if isinstance(data, list) else [data]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--input", required=True, type=Path, help="ticket file (same schema as the pack's ticket files)")
    ap.add_argument("--output", required=True, type=Path, help="directory for results and the metrics report")
    ap.add_argument("--limit", type=int, default=None, help="process only the first N tickets (for quick checks)")
    ap.add_argument("--metrics-port", type=int, default=None,
                    help="expose Prometheus metrics on this port during the run (e.g. 8001)")
    args = ap.parse_args(argv)

    logging.basicConfig(level=config.LOG_LEVEL, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    for noisy in ("httpx", "sentence_transformers", "chromadb"):
        logging.getLogger(noisy).setLevel(logging.WARNING)

    if not args.input.exists():
        print(f"input file not found: {args.input}", file=sys.stderr)
        return 2
    tickets = load_tickets(args.input)
    if args.limit:
        tickets = tickets[: args.limit]
    args.output.mkdir(parents=True, exist_ok=True)
    input_hash = hashlib.sha256(args.input.read_bytes()).hexdigest()

    if args.metrics_port:
        try:
            from prometheus_client import start_http_server
            start_http_server(args.metrics_port)
            print(f"Prometheus metrics at http://localhost:{args.metrics_port}/metrics")
        except OSError as exc:
            print(f"could not open metrics port {args.metrics_port}: {exc} (continuing without it)")

    from src.pipeline import SupportPipeline  # imported late so --help is fast

    run_id = f"RUN-{datetime.now().strftime('%Y%m%d-%H%M%S')}"
    started = datetime.now(timezone.utc)
    t0 = time.perf_counter()
    print(f"{run_id}: {len(tickets)} tickets from {args.input}  (key configured: {bool(config.LLM_API_KEY)}, "
          f"auto-respond enabled: {config.auto_respond_enabled()})")
    pipe = SupportPipeline(run_id=run_id)

    results = []
    with open(args.output / "results.jsonl", "w", encoding="utf-8") as out:
        for i, record in enumerate(tickets, 1):
            # pipeline.process never raises; it always returns a Result and logs a final decision
            r = pipe.process(record).model_dump()
            results.append(r)
            out.write(json.dumps(r, ensure_ascii=False) + "\n")
            out.flush()
            if i % 10 == 0 or i == len(tickets):
                counts = {a: sum(x["action"] == a for x in results) for a in ("auto_respond", "escalate", "block")}
                print(f"  {i}/{len(tickets)}  auto {counts['auto_respond']}  escalate {counts['escalate']}  "
                      f"block {counts['block']}  ({time.perf_counter() - t0:.0f}s)", flush=True)

    rows = pipe.log.query("SELECT stage, COUNT(*) FROM decisions WHERE run_id = ? GROUP BY stage", (run_id,))
    log_counts = {stage: n for stage, n in rows}
    final_logged = log_counts.get("final", 0)
    gt = {}
    if config.GROUND_TRUTH_PATH.exists():
        gt = {g["ticket_id"]: g for g in json.loads(config.GROUND_TRUTH_PATH.read_text(encoding="utf-8"))}
    report = M.compute(results, [t for t in tickets if isinstance(t, dict)], log_counts, final_logged, gt)

    # Every decision-log row for this run, exported next to the results so the two can be reconciled.
    cols = [c[1] for c in pipe.log.query("PRAGMA table_info(decisions)")]
    with open(args.output / "decision_log.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(cols)
        w.writerows(pipe.log.query("SELECT * FROM decisions WHERE run_id = ? ORDER BY created_at", (run_id,)))

    previous = 0
    if REGISTRY.exists():
        previous = sum(1 for line in REGISTRY.read_text(encoding="utf-8").splitlines()
                       if line.strip() and json.loads(line).get("input_sha256") == input_hash)
    meta = {
        "run_id": run_id, "input": str(args.input), "input_sha256": input_hash, "output": str(args.output),
        "started_at": started.isoformat(timespec="seconds"),
        "finished_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "duration_seconds": round(time.perf_counter() - t0, 1), "system_version": config.SYSTEM_VERSION,
        "model": config.MODEL_NAME, "confidence_threshold": config.CONFIDENCE_THRESHOLD,
        "answerability_threshold": config.ANSWERABILITY_THRESHOLD, "retrieval_min_score": config.RETRIEVAL_MIN_SCORE,
        "provider_key_configured": bool(config.LLM_API_KEY), "limit": args.limit,
        "runs_against_this_input": previous + 1,
    }
    (args.output / "metrics.json").write_text(json.dumps({"run": meta, **report}, indent=2), encoding="utf-8")
    (args.output / "metrics_report.md").write_text(M.to_markdown(report, meta), encoding="utf-8")
    with open(REGISTRY, "a", encoding="utf-8") as f:
        f.write(json.dumps({**meta, "processed": len(results), "auto": report["volume"]["answered_automatically"],
                            "escalated": report["volume"]["escalated"],
                            "blocked": report["volume"]["blocked_by_guardrails"]}) + "\n")

    v, g = report["volume"], report["governance"]
    print(f"done: {v['tickets_processed']}/{len(tickets)} processed, {v['answered_automatically']} auto, "
          f"{v['escalated']} escalated, {v['blocked_by_guardrails']} blocked; decision log "
          f"{'reconciles' if g['decision_log_reconciles'] else 'DOES NOT reconcile'}")
    print(f"report: {args.output / 'metrics_report.md'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
