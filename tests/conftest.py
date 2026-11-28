"""Shared fixtures. Tests never call the real model provider: a fake transport stands in for it."""
from __future__ import annotations

import json
import re

import pytest

from src import config
from src.classify import Classifier
from src.llm import LLMClient, ResponseCache
from src.logging_store import DecisionLog
from src.pipeline import SupportPipeline
from src.retrieve import Retriever


@pytest.fixture(scope="session")
def dev_tickets() -> list[dict]:
    return json.loads(config.DEV_TICKETS_PATH.read_text(encoding="utf-8"))


@pytest.fixture(scope="session")
def classifier() -> Classifier:
    return Classifier()


@pytest.fixture(scope="session")
def retriever() -> Retriever:
    return Retriever()


def grounded_transport(payload: dict) -> str:
    """Behaves like a well-behaved model: answers from the first passage and cites it."""
    user = payload["messages"][-1]["content"]
    if "That was not valid JSON" in user:
        user = payload["messages"][1]["content"]
    m = re.search(r"\[([A-Z]+-[A-Z]+-\d{3}#[a-z-]+)\] [^\n]*\n(.*?)(?:\n\n\[|\n\n<<<)", user, re.S)
    if not m:
        return json.dumps({"answer": "", "citations": [], "unknown": True})
    cid, text = m.group(1), m.group(2)
    lines = [ln.strip("-0123456789. ") for ln in text.splitlines() if len(ln.split()) > 5 and not ln.startswith("#")]
    answer = f"Thanks for getting in touch. {lines[0]} [{cid}]" if lines else f"Please see the guide [{cid}]."
    return json.dumps({"answer": answer, "citations": [cid], "unknown": False})


def make_llm(tmp_path, transport=grounded_transport) -> LLMClient:
    return LLMClient(api_key="test", model="fake-model", cache=ResponseCache(tmp_path / "cache.db"),
                     transport=transport)


@pytest.fixture
def pipeline_factory(tmp_path, classifier, retriever):
    def build(transport=grounded_transport, **kw) -> SupportPipeline:
        return SupportPipeline(classifier=classifier, retriever=retriever, llm=make_llm(tmp_path, transport),
                               decision_log=DecisionLog(tmp_path / "decisions.db"), run_id="TEST", **kw)
    return build


@pytest.fixture(autouse=True)
def no_kill_switch(monkeypatch, tmp_path):
    """Isolate the kill switch so a stray file on the developer's machine cannot affect the tests."""
    monkeypatch.setattr(config, "KILL_SWITCH_FILE", tmp_path / "KILL_SWITCH")
    monkeypatch.setenv("AUTO_RESPOND_ENABLED", "true")
    monkeypatch.setattr(config, "LLM_MIN_INTERVAL_SECONDS", 0.0)
