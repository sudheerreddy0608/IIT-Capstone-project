"""One-time setup: train the classifier, build the vector index, create the decision log.

Run from the project root:  python -m scripts.setup
Safe to re-run; it rebuilds everything from the files in data/.
"""
from __future__ import annotations

import json
import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src import config  # noqa: E402
from src.classify import train  # noqa: E402
from src.logging_store import DecisionLog  # noqa: E402
from src.retrieve import build_index, build_prior  # noqa: E402


def main() -> None:
    logging.basicConfig(level="INFO", format="%(levelname)s %(message)s")
    for p in (config.DOCS_PATH, config.DEV_TICKETS_PATH):
        if not p.exists():
            sys.exit(f"missing data file: {p}")
    print("1/3 training classifier on development tickets ...")
    train()
    build_prior(json.loads(config.DEV_TICKETS_PATH.read_text(encoding="utf-8")))
    print("2/3 embedding documentation into Chroma (first run downloads the embedding model, ~90 MB) ...")
    n = build_index()
    print(f"    {n} passages indexed")
    print("3/3 creating decision log ...")
    DecisionLog().close()
    print(f"setup complete. key configured: {bool(config.LLM_API_KEY)}")


if __name__ == "__main__":
    main()
