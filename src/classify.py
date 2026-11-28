"""Classify: intent and urgency, each with a calibrated confidence.

Requirement: FR-02. Acceptance criterion: A3.

Design choice: a local TF-IDF + logistic regression model, calibrated with
CalibratedClassifierCV, trained on the development tickets. It is deterministic,
costs nothing per ticket, cannot be rate limited, and its probabilities are
calibrated so the routing threshold means something (Evaluation Framework, tier 3).
"""
from __future__ import annotations

import json
import logging
from pathlib import Path

import joblib
from sklearn.calibration import CalibratedClassifierCV
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import FeatureUnion, Pipeline

from . import config
from .models import Classification, Scored, Ticket

log = logging.getLogger(__name__)

MODEL_FILE = config.MODELS_DIR / "classifier.joblib"
FALLBACK_INTENT = "unclear_request"
FALLBACK_URGENCY = "medium"


def _features() -> FeatureUnion:
    return FeatureUnion([
        ("word", TfidfVectorizer(ngram_range=(1, 2), min_df=1, sublinear_tf=True, strip_accents="unicode")),
        ("char", TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), min_df=2, sublinear_tf=True)),
    ])


def _model(cv: int = 3) -> Pipeline:
    # Isotonic calibration: on 5-fold CV over the development set its expected calibration error was
    # 1.1% (intent) and 2.6% (answerability), against 19.4% and 8.2% for sigmoid (docs/decisions.md D-03).
    base = LogisticRegression(C=8.0, max_iter=3000, class_weight="balanced")
    return Pipeline([
        ("features", _features()),
        ("clf", CalibratedClassifierCV(base, method="isotonic", cv=cv)),
    ])


def ticket_text(record: dict) -> str:
    return f"{record.get('subject') or ''}\n{record.get('body') or ''}".strip()


def train(tickets_path: Path = config.DEV_TICKETS_PATH, out: Path = MODEL_FILE) -> dict:
    tickets = json.loads(Path(tickets_path).read_text(encoding="utf-8"))
    texts = [ticket_text(t) for t in tickets]
    intent = _model().fit(texts, [t["labels"]["intent"] for t in tickets])
    urgency = _model().fit(texts, [t["labels"]["urgency"] for t in tickets])
    # Answerability: probability that answering automatically is the right call (labels.expected_route).
    # Discovery showed routing depends on whether the docs resolve the issue, not on intent alone.
    answerability = _model().fit(texts, [t["labels"]["expected_route"] for t in tickets])
    bundle = {"intent": intent, "urgency": urgency, "answerability": answerability,
              "version": f"tfidf-lr-iso-{len(tickets)}"}
    out.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(bundle, out)
    log.info("trained classifier on %d tickets -> %s", len(tickets), out)
    return bundle


class Classifier:
    def __init__(self, model_file: Path = MODEL_FILE):
        if not model_file.exists():
            log.warning("classifier model missing; training it now")
            self.bundle = train(out=model_file)
        else:
            # Safe: this file is only ever produced locally by train() during setup and is
            # never committed or downloaded (models/ is gitignored). Do not point it at untrusted files.
            self.bundle = joblib.load(model_file)
        self.version = self.bundle["version"]

    @staticmethod
    def _ranked(model: Pipeline, text: str, k: int = 3) -> list[Scored]:
        probs = model.predict_proba([text])[0]
        order = probs.argsort()[::-1][:k]
        return [Scored(value=str(model.classes_[i]), confidence=round(float(probs[i]), 4)) for i in order]

    def classify(self, ticket: Ticket) -> Classification:
        """Returns a defined fallback instead of raising when the ticket cannot be classified."""
        text = ticket.text.strip()
        if not text:
            return self._fallback("empty ticket text")
        try:
            intents = self._ranked(self.bundle["intent"], text)
            urgencies = self._ranked(self.bundle["urgency"], text)
            ans = self.bundle["answerability"]
            p_auto = float(ans.predict_proba([text])[0][list(ans.classes_).index("auto_respond")])
        except Exception as exc:  # noqa: BLE001 - classification must never stop the pipeline
            log.exception("classification failed for %s", ticket.ticket_id)
            return self._fallback(f"classifier error: {exc}")
        return Classification(
            intent=intents[0], urgency=urgencies[0],
            intent_alternatives=intents[1:], urgency_alternatives=urgencies[1:],
            answerability=round(p_auto, 4), model_version=self.version,
        )

    def _fallback(self, why: str) -> Classification:
        log.info("classification fallback: %s", why)
        return Classification(
            intent=Scored(value=FALLBACK_INTENT, confidence=0.0),
            urgency=Scored(value=FALLBACK_URGENCY, confidence=0.0),
            fallback_used=True, model_version=self.version,
        )
