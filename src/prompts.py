"""Loads versioned prompts from prompts/ so the prompt text never lives inside the code."""
from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache

from . import config


@dataclass(frozen=True)
class Prompt:
    id: str
    version: str
    system: str
    user: str
    requirements: tuple[str, ...]

    @property
    def tag(self) -> str:
        return f"{self.id} v{self.version}"


@lru_cache(maxsize=None)
def load(filename: str, folder: str = "build") -> Prompt:
    raw = (config.PROMPTS_DIR / folder / filename).read_text(encoding="utf-8")
    _, front, body = raw.split("---", 2)
    meta = dict(re.findall(r'(?m)^(\w+):\s*"?([^"\n]*)"?\s*$', front))
    reqs = tuple(re.findall(r"[A-Z]+R?-\d+", re.search(r"requirements:\s*\[(.*?)\]", front).group(1)))
    system = re.search(r"(?s)## system\n(.*?)## user", body).group(1).strip()
    user = re.search(r"(?s)## user\n(.*)", body).group(1).strip()
    return Prompt(id=meta["id"], version=meta["version"], system=system, user=user, requirements=reqs)
