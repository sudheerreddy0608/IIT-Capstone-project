"""Central configuration. Every value can be overridden from the environment or .env."""
from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")


def _path(name: str, default: str) -> Path:
    p = Path(os.getenv(name, default))
    return p if p.is_absolute() else ROOT / p


def _float(name: str, default: float) -> float:
    try:
        return float(os.getenv(name, default))
    except ValueError:
        return default


DATA_DIR = _path("DATA_DIR", "data")
STORAGE_DIR = _path("STORAGE_DIR", "storage")
MODELS_DIR = _path("MODELS_DIR", "models")
PROMPTS_DIR = ROOT / "prompts"

DOCS_PATH = DATA_DIR / "documentation.json"
DEV_TICKETS_PATH = DATA_DIR / "development_tickets.json"
GROUND_TRUTH_PATH = DATA_DIR / "ground_truth_responses.json"

CHROMA_PATH = _path("CHROMA_PATH", "storage/chroma")
DB_PATH = _path("DECISION_DB_PATH", "storage/decisions.db")
CACHE_PATH = _path("LLM_CACHE_PATH", "storage/llm_cache.db")
KILL_SWITCH_FILE = STORAGE_DIR / "KILL_SWITCH"

# Model provider (any OpenAI-compatible chat completions endpoint: OpenRouter or Groq)
LLM_API_KEY = (os.getenv("OPENROUTER_API_KEY") or os.getenv("LLM_API_KEY") or "").strip()
if LLM_API_KEY in {"your_key_here", "changeme", "<your-key>"}:
    LLM_API_KEY = ""  # the .env.example placeholder is not a key
LLM_BASE_URL = os.getenv("LLM_BASE_URL", "https://openrouter.ai/api/v1").rstrip("/")
MODEL_NAME = os.getenv("MODEL_NAME", "meta-llama/llama-3.1-8b-instruct")
LLM_TIMEOUT_SECONDS = _float("LLM_TIMEOUT_SECONDS", 30)
LLM_MAX_RETRIES = int(_float("LLM_MAX_RETRIES", 4))
# Minimum pause between provider calls, to stay under free-tier request-per-minute limits
LLM_MIN_INTERVAL_SECONDS = _float("LLM_MIN_INTERVAL_SECONDS", 0.0)
# OpenRouter only: which host to prefer for the model ("latency", "throughput" or "price"; empty = default)
LLM_PROVIDER_SORT = os.getenv("LLM_PROVIDER_SORT", "latency").strip()

EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", "all-MiniLM-L6-v2")

# Defaults are the values chosen from the development-set analysis (docs/decisions.md).
CONFIDENCE_THRESHOLD = _float("CONFIDENCE_THRESHOLD", 0.55)
ANSWERABILITY_THRESHOLD = _float("ANSWERABILITY_THRESHOLD", 0.55)
RETRIEVAL_MIN_SCORE = _float("RETRIEVAL_MIN_SCORE", 0.35)
RETRIEVAL_TOP_K = int(_float("RETRIEVAL_TOP_K", 5))
RERANK_PRIOR_WEIGHT = _float("RERANK_PRIOR_WEIGHT", 0.3)
GROUNDING_MIN_OVERLAP = _float("GROUNDING_MIN_OVERLAP", 0.35)

LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO")
METRICS_PORT = int(_float("METRICS_PORT", 8001))

SYSTEM_VERSION = "1.1.0"


def auto_respond_enabled() -> bool:
    """Kill switch. Checked on every ticket, so it takes effect immediately with no redeploy."""
    if KILL_SWITCH_FILE.exists():
        return False
    return os.getenv("AUTO_RESPOND_ENABLED", "true").strip().lower() not in {"0", "false", "no", "off"}
