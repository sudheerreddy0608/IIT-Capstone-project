"""Model provider client: OpenAI-compatible chat completions (OpenRouter by default, or Groq).

Requirements: NFR-02 (availability: degrade, never crash), NFR-07 (cost: free tier, cache). Acceptance criterion: A11.
- Temperature 0 and a SQLite response cache make runs reproducible and save the free allowance.
- 429 / 5xx / timeouts are retried with exponential backoff, honouring Retry-After.
- Anything still failing raises ProviderUnavailable, which the pipeline turns into an escalation.
- After repeated failures a circuit breaker stops calling the provider for a cool-down period,
  so a full outage costs seconds per ticket rather than minutes.
"""
from __future__ import annotations

import hashlib
import json
import logging
import sqlite3
import threading
import time
from pathlib import Path
from typing import Callable, Optional

import requests

from . import config

log = logging.getLogger(__name__)


class ProviderUnavailable(Exception):
    """The model provider could not produce a completion (outage, throttling, auth, bad response)."""


class ResponseCache:
    def __init__(self, path: Path = config.CACHE_PATH):
        path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self.conn = sqlite3.connect(str(path), check_same_thread=False)
        self.conn.execute("CREATE TABLE IF NOT EXISTS cache (key TEXT PRIMARY KEY, model TEXT, response TEXT, "
                          "created_at REAL)")
        self.conn.commit()

    def get(self, key: str) -> Optional[str]:
        with self._lock:
            row = self.conn.execute("SELECT response FROM cache WHERE key = ?", (key,)).fetchone()
        return row[0] if row else None

    def put(self, key: str, model: str, response: str) -> None:
        with self._lock:
            self.conn.execute("INSERT OR REPLACE INTO cache VALUES (?, ?, ?, ?)", (key, model, response, time.time()))
            self.conn.commit()


class LLMClient:
    def __init__(self, api_key: Optional[str] = None, base_url: Optional[str] = None,
                 model: Optional[str] = None, cache: Optional[ResponseCache] = None,
                 transport: Optional[Callable[[dict], str]] = None):
        """transport: optional replacement for the HTTP call (used by tests to simulate the provider)."""
        self.api_key = config.LLM_API_KEY if api_key is None else api_key
        self.base_url = base_url or config.LLM_BASE_URL
        self.model = model or config.MODEL_NAME
        self.cache = cache if cache is not None else ResponseCache()
        self.transport = transport
        self._last_call = 0.0
        self._failures = 0
        self._open_until = 0.0
        self._lock = threading.Lock()

    @staticmethod
    def cache_key(model: str, messages: list[dict]) -> str:
        return hashlib.sha256(json.dumps([model, messages], sort_keys=True).encode()).hexdigest()

    def complete(self, messages: list[dict], max_tokens: int = 400) -> tuple[str, bool]:
        """Returns (text, from_cache). Raises ProviderUnavailable."""
        key = self.cache_key(self.model, messages)
        cached = self.cache.get(key)
        if cached is not None:
            return cached, True
        if self.transport is None and not self.api_key:
            raise ProviderUnavailable("no API key configured (set OPENROUTER_API_KEY in .env)")
        if time.time() < self._open_until:
            raise ProviderUnavailable("provider circuit open after repeated failures")
        payload = {"model": self.model, "messages": messages, "temperature": 0, "max_tokens": max_tokens}
        if "openrouter.ai" in self.base_url and config.LLM_PROVIDER_SORT:
            # OpenRouter serves each model from several hosts; prefer the fastest (latency target: p95 < 3s)
            payload["provider"] = {"sort": config.LLM_PROVIDER_SORT}
        try:
            text = self._call_with_retries(payload)
        except ProviderUnavailable:
            self._failures += 1
            if self._failures >= 3:
                self._open_until = time.time() + 60
                log.error("provider failed %d times in a row; pausing calls for 60s", self._failures)
            raise
        self._failures = 0
        self.cache.put(key, self.model, text)
        return text, False

    def _throttle(self) -> None:
        with self._lock:
            wait = config.LLM_MIN_INTERVAL_SECONDS - (time.time() - self._last_call)
            if wait > 0:
                time.sleep(wait)
            self._last_call = time.time()

    def _call_with_retries(self, payload: dict) -> str:
        last_error = "unknown error"
        for attempt in range(config.LLM_MAX_RETRIES + 1):
            self._throttle()
            try:
                if self.transport is not None:
                    return self.transport(payload)
                return self._http(payload)
            except _Retryable as exc:
                last_error = str(exc)
                delay = exc.retry_after if exc.retry_after else min(2 ** attempt, 20)
                log.warning("provider attempt %d failed (%s); retrying in %.1fs", attempt + 1, exc, delay)
                if attempt < config.LLM_MAX_RETRIES:
                    time.sleep(delay)
        raise ProviderUnavailable(f"gave up after {config.LLM_MAX_RETRIES + 1} attempts: {last_error}")

    def _http(self, payload: dict) -> str:
        try:
            resp = requests.post(
                f"{self.base_url}/chat/completions",
                headers={"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json",
                         "X-Title": "CloudServe Customer Support"},
                json=payload, timeout=config.LLM_TIMEOUT_SECONDS,
            )
        except (requests.Timeout, requests.ConnectionError) as exc:
            raise _Retryable(f"network: {type(exc).__name__}") from exc
        if resp.status_code == 429 or resp.status_code >= 500:
            retry_after = resp.headers.get("Retry-After")
            raise _Retryable(f"HTTP {resp.status_code}", float(retry_after) if retry_after and
                             retry_after.replace(".", "", 1).isdigit() else None)
        if resp.status_code != 200:
            raise ProviderUnavailable(f"HTTP {resp.status_code}: {resp.text[:200]}")
        try:
            body = resp.json()
            if "error" in body:
                raise _Retryable(f"provider error: {str(body['error'])[:200]}")
            return body["choices"][0]["message"]["content"] or ""
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            raise _Retryable(f"malformed provider response: {exc}") from exc


class _Retryable(Exception):
    def __init__(self, message: str, retry_after: Optional[float] = None):
        super().__init__(message)
        self.retry_after = retry_after
