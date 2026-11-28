"""Retrieve: ranked documentation passages with scores, or nothing.

Requirement: FR-04. Acceptance criterion: A4.

Chunking: every article has the same sections (Symptoms, Common causes, Resolution,
Notes). The default strategy keeps each article's sections together but splits on
"## " headings, prepending the title so a chunk is meaningful alone. The resolution
steps are never split mid-sequence. The alternative (whole-article chunks) is
compared in analysis/chunking_experiment.py; the decision is in docs/decisions.md.
"""
from __future__ import annotations

import json
import logging
import os
import re
from functools import lru_cache
from pathlib import Path

os.environ.setdefault("ANONYMIZED_TELEMETRY", "False")
os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")
# chromadb 0.5's telemetry client logs harmless errors even when telemetry is disabled
logging.getLogger("chromadb.telemetry.product.posthog").setLevel(logging.CRITICAL)

import chromadb  # noqa: E402
from chromadb.config import Settings  # noqa: E402

from . import config  # noqa: E402
from .models import Passage  # noqa: E402

log = logging.getLogger(__name__)
COLLECTION = "cloudserve_docs"


@lru_cache(maxsize=1)
def embedder():
    from sentence_transformers import SentenceTransformer

    return SentenceTransformer(config.EMBEDDING_MODEL, device="cpu")


def embed(texts: list[str]) -> list[list[float]]:
    return embedder().encode(texts, normalize_embeddings=True, show_progress_bar=False).tolist()


def load_docs(path: Path = config.DOCS_PATH) -> list[dict]:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def chunk_doc(doc: dict, strategy: str = "section") -> list[dict]:
    """Split one article. strategy: 'section' (default) or 'whole'."""
    content = doc["content"].strip()
    title = doc["title"]
    if strategy == "whole":
        return [{"chunk_id": f"{doc['doc_id']}#all", "section": "all", "text": content}]
    parts = re.split(r"(?m)^## ", content)
    header, sections = parts[0].strip(), parts[1:]
    chunks = []
    for sec in sections:
        name, _, body = sec.partition("\n")
        name = name.strip()
        slug = re.sub(r"[^a-z]+", "-", name.lower()).strip("-")
        # Symptoms and causes are short; attach them to the header so each chunk has context.
        chunks.append({
            "chunk_id": f"{doc['doc_id']}#{slug}",
            "section": name,
            "text": f"{title}\n{header if name.lower() == 'symptoms' else ''}\n## {name}\n{body.strip()}".strip(),
        })
    return chunks or [{"chunk_id": f"{doc['doc_id']}#all", "section": "all", "text": content}]


def _client(path: Path):
    path.mkdir(parents=True, exist_ok=True)
    return chromadb.PersistentClient(path=str(path), settings=Settings(anonymized_telemetry=False))


def build_index(strategy: str = "section", path: Path = config.CHROMA_PATH) -> int:
    docs = load_docs()
    client = _client(path)
    try:
        client.delete_collection(COLLECTION)
    except Exception:  # noqa: BLE001 - collection may not exist yet
        pass
    col = client.create_collection(COLLECTION, metadata={"hnsw:space": "cosine", "strategy": strategy})
    ids, texts, metas = [], [], []
    for doc in docs:
        for ch in chunk_doc(doc, strategy):
            ids.append(ch["chunk_id"])
            texts.append(ch["text"])
            metas.append({"doc_id": doc["doc_id"], "title": doc["title"], "section": ch["section"],
                          "category": doc.get("category", "")})
    col.add(ids=ids, documents=texts, metadatas=metas, embeddings=embed(texts))
    log.info("indexed %d chunks from %d docs (%s)", len(ids), len(docs), strategy)
    return len(ids)


class Retriever:
    def __init__(self, path: Path = config.CHROMA_PATH, min_score: float = config.RETRIEVAL_MIN_SCORE,
                 top_k: int = config.RETRIEVAL_TOP_K):
        self.min_score = min_score
        self.top_k = top_k
        client = _client(path)
        try:
            self.col = client.get_collection(COLLECTION)
            if self.col.count() == 0:
                raise ValueError("empty collection")
        except Exception:  # noqa: BLE001
            log.warning("vector index missing; building it now")
            build_index(path=path)
            self.col = _client(path).get_collection(COLLECTION)
        self.known_chunks = set(self.col.get(include=[])["ids"])
        self.prior = load_prior()

    def search(self, query: str, top_k: int | None = None, min_score: float | None = None,
               intent: str | None = None) -> list[Passage]:
        """Ranked passages above the relevance threshold. An empty list is a valid answer.

        The relevance floor applies to the semantic score alone. When the intent is known, the ranking adds
        a bonus for articles that answer that intent in the development data (decisions.md D-12)."""
        query = (query or "").strip()
        if not query:
            return []
        k = top_k or self.top_k
        floor = self.min_score if min_score is None else min_score
        res = self.col.query(query_embeddings=embed([query[:2000]]), n_results=max(k, 12),
                             include=["documents", "metadatas", "distances"])
        prior = self.prior.get(intent or "", {})
        scored = []
        for cid, text, meta, dist in zip(res["ids"][0], res["documents"][0], res["metadatas"][0],
                                         res["distances"][0]):
            score = round(1.0 - float(dist), 4)
            if score >= floor:
                rank = score + config.RERANK_PRIOR_WEIGHT * prior.get(meta["doc_id"], 0.0)
                scored.append((rank, Passage(chunk_id=cid, doc_id=meta["doc_id"], title=meta["title"],
                                             section=meta["section"], text=text, score=score)))
        scored.sort(key=lambda x: -x[0])
        return [p for _, p in scored[:k]]

    def article(self, doc_id: str, score: float = 0.0) -> list[Passage]:
        """Every section of one article, in document order: the context the generator answers from."""
        got = self.col.get(where={"doc_id": doc_id}, include=["documents", "metadatas"])
        order = {"symptoms": 0, "common causes": 1, "resolution": 2, "notes": 3}
        rows = sorted(zip(got["ids"], got["documents"], got["metadatas"]),
                      key=lambda r: order.get(r[2]["section"].lower(), 9))
        return [Passage(chunk_id=cid, doc_id=doc_id, title=m["title"], section=m["section"], text=t, score=score)
                for cid, t, m in rows]


def build_prior(tickets: list[dict], path: Path | None = None) -> dict[str, dict[str, float]]:
    """P(article | intent) from the development labels: how often each article answers each intent."""
    counts: dict[str, dict[str, int]] = {}
    for t in tickets:
        for doc in t["labels"].get("expected_doc_ids") or []:
            counts.setdefault(t["labels"]["intent"], {}).setdefault(doc, 0)
            counts[t["labels"]["intent"]][doc] += 1
    prior = {i: {d: round(n / sum(c.values()), 4) for d, n in c.items()} for i, c in counts.items()}
    path = path or config.MODELS_DIR / "intent_doc_prior.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(prior, indent=1, sort_keys=True), encoding="utf-8")
    return prior


def load_prior() -> dict[str, dict[str, float]]:
    path = config.MODELS_DIR / "intent_doc_prior.json"
    if not path.exists():
        return build_prior(json.loads(config.DEV_TICKETS_PATH.read_text(encoding="utf-8")))
    return json.loads(path.read_text(encoding="utf-8"))
