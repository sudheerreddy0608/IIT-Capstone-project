"""A9/A10: the harness takes any input path, processes every ticket unattended and writes a report.
Also checks the API endpoints."""
import json

from fastapi.testclient import TestClient

from evaluation import harness


def test_harness_runs_on_an_unseen_file(tmp_path, dev_tickets, monkeypatch):
    monkeypatch.setattr(harness.config, "LLM_API_KEY", "")  # no provider: still completes
    monkeypatch.setattr(harness, "REGISTRY", tmp_path / "registry.jsonl")
    monkeypatch.setattr(harness.config, "DB_PATH", tmp_path / "decisions.db")
    sample = dev_tickets[:8] + [{"ticket_id": "ODD-1", "channel": "carrier pigeon", "body": ""}, "not an object"]
    src = tmp_path / "unseen.json"
    src.write_text(json.dumps(sample), encoding="utf-8")
    out = tmp_path / "out"
    assert harness.main(["--input", str(src), "--output", str(out)]) == 0
    lines = (out / "results.jsonl").read_text(encoding="utf-8").splitlines()
    assert len(lines) == len(sample)  # nobody silently dropped
    m = json.loads((out / "metrics.json").read_text(encoding="utf-8"))
    for group in ("volume", "business", "technical", "governance"):
        assert group in m
    assert m["volume"]["tickets_processed"] == len(sample)
    assert m["governance"]["decision_log_reconciles"] is True
    assert (out / "metrics_report.md").exists() and (out / "decision_log.csv").exists()


def test_harness_accepts_jsonl(tmp_path, dev_tickets, monkeypatch):
    monkeypatch.setattr(harness.config, "LLM_API_KEY", "")
    monkeypatch.setattr(harness, "REGISTRY", tmp_path / "registry.jsonl")
    src = tmp_path / "t.jsonl"
    src.write_text("\n".join(json.dumps(t) for t in dev_tickets[:3]) + "\nthis line is broken {\n", encoding="utf-8")
    assert harness.main(["--input", str(src), "--output", str(tmp_path / "o")]) == 0
    assert len((tmp_path / "o" / "results.jsonl").read_text(encoding="utf-8").splitlines()) == 4


def test_api_endpoints(pipeline_factory, monkeypatch):
    from src import api
    monkeypatch.setattr(api, "_pipeline", pipeline_factory())
    client = TestClient(api.app)
    assert client.get("/health").json()["status"] == "ok"
    r = client.post("/tickets", json={"ticket_id": "A-1", "channel": "chat",
                                      "body": "The console says invalid credentials but my password is right"})
    assert r.status_code == 200 and r.json()["action"] in ("auto_respond", "escalate", "block")
    assert client.post("/tickets", content=b"not json at all").status_code == 200
    assert client.post("/kill-switch", json={"enabled": False}).json()["auto_respond_enabled"] is False
    assert client.post("/kill-switch", json={"enabled": True}).json()["auto_respond_enabled"] is True
    assert "tickets_processed_total" in client.get("/metrics").text
