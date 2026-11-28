"""FastAPI service. Start with:  python -m src.api   (docs at http://localhost:8000/docs)

POST /tickets            process one ticket (any channel)
GET  /health             liveness, provider and kill-switch state
GET  /kill-switch        current state;  POST /kill-switch {"enabled": false} to stop auto answers
GET  /metrics            Prometheus metrics
"""
from __future__ import annotations

import logging
import os
from typing import Any

import uvicorn
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, PlainTextResponse
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from pydantic import BaseModel

from . import config
from .pipeline import SupportPipeline

logging.basicConfig(level=config.LOG_LEVEL, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
app = FastAPI(title="CloudServe Customer Support System", version=config.SYSTEM_VERSION)
_pipeline: SupportPipeline | None = None


def pipeline() -> SupportPipeline:
    global _pipeline
    if _pipeline is None:
        _pipeline = SupportPipeline(run_id="API")
    return _pipeline


class KillSwitch(BaseModel):
    enabled: bool


@app.post("/tickets")
async def submit_ticket(request: Request) -> JSONResponse:
    try:
        record: Any = await request.json()
    except Exception:  # noqa: BLE001 - malformed input is a ticket too; it gets escalated
        record = {"body": (await request.body()).decode("utf-8", "replace")}
    result = pipeline().process(record)
    return JSONResponse(result.model_dump())


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "version": config.SYSTEM_VERSION, "model": config.MODEL_NAME,
            "provider_key_configured": bool(config.LLM_API_KEY),
            "auto_respond_enabled": config.auto_respond_enabled()}


@app.get("/kill-switch")
def kill_switch_state() -> dict:
    return {"auto_respond_enabled": config.auto_respond_enabled()}


@app.post("/kill-switch")
def set_kill_switch(body: KillSwitch) -> dict:
    """Takes effect on the next ticket. The file also survives restarts."""
    config.STORAGE_DIR.mkdir(parents=True, exist_ok=True)
    if body.enabled:
        config.KILL_SWITCH_FILE.unlink(missing_ok=True)
    else:
        config.KILL_SWITCH_FILE.write_text("automatic answers disabled\n", encoding="utf-8")
    return {"auto_respond_enabled": config.auto_respond_enabled()}


@app.get("/metrics")
def metrics() -> PlainTextResponse:
    return PlainTextResponse(generate_latest(), media_type=CONTENT_TYPE_LATEST)


def main() -> None:
    uvicorn.run(app, host=os.getenv("API_HOST", "127.0.0.1"), port=int(os.getenv("API_PORT", "8000")))


if __name__ == "__main__":
    main()
