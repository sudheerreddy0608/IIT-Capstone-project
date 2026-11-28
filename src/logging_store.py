"""Decision log: every automated decision, persisted with enough context to audit it later.

Requirement: FR-09. Acceptance criterion: A8.
Schema follows the minimum record in the Governance Framework, section 1.
"""
from __future__ import annotations

import json
import sqlite3
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from . import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS decisions (
    decision_id      TEXT PRIMARY KEY,
    run_id           TEXT,
    created_at       TEXT NOT NULL,
    ticket_id        TEXT NOT NULL,
    stage            TEXT NOT NULL,
    input_summary    TEXT,
    model_name       TEXT,
    model_version    TEXT,
    prediction       TEXT,
    confidence       REAL,
    alternatives     TEXT,
    sources_used     TEXT,
    threshold        REAL,
    action_taken     TEXT NOT NULL,
    reason           TEXT NOT NULL,
    guardrail_results TEXT,
    prompt_version   TEXT,
    requirement_ids  TEXT
);
CREATE INDEX IF NOT EXISTS idx_decisions_ticket ON decisions(ticket_id);
CREATE INDEX IF NOT EXISTS idx_decisions_run ON decisions(run_id);
"""


class DecisionLog:
    def __init__(self, path: Path = config.DB_PATH):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path = path
        self._lock = threading.Lock()
        self.conn = sqlite3.connect(str(path), check_same_thread=False)
        self.conn.executescript(SCHEMA)
        self.conn.commit()

    def write(self, *, ticket_id: str, stage: str, action_taken: str, reason: str, run_id: str = "",
              input_summary: str = "", model_name: str = "", model_version: str = "",
              prediction: str | None = None, confidence: float | None = None,
              alternatives: list[dict] | None = None, sources_used: list[dict] | None = None,
              threshold: float | None = None, guardrail_results: dict[str, Any] | None = None,
              prompt_version: str = "", requirement_ids: list[str] | None = None) -> str:
        decision_id = f"DEC-{uuid.uuid4().hex[:12]}"
        row = (
            decision_id, run_id, datetime.now(timezone.utc).isoformat(timespec="seconds"), ticket_id, stage,
            input_summary[:300], model_name, model_version, prediction, confidence,
            json.dumps(alternatives or []), json.dumps(sources_used or []), threshold, action_taken, reason,
            json.dumps(guardrail_results or {}), prompt_version, json.dumps(requirement_ids or []),
        )
        with self._lock:
            self.conn.execute(f"INSERT INTO decisions VALUES ({','.join('?' * len(row))})", row)
            self.conn.commit()
        return decision_id

    def query(self, sql: str, params: tuple = ()) -> list[tuple]:
        with self._lock:
            return self.conn.execute(sql, params).fetchall()

    def final_decisions(self, run_id: str) -> list[dict]:
        rows = self.query("SELECT ticket_id, action_taken, reason, guardrail_results FROM decisions "
                          "WHERE run_id = ? AND stage = 'final'", (run_id,))
        return [{"ticket_id": r[0], "action_taken": r[1], "reason": r[2], "guardrails": json.loads(r[3])}
                for r in rows]

    def close(self) -> None:
        with self._lock:
            self.conn.close()
