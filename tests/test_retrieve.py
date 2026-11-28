"""A4: retrieval returns identifiable passages from the real corpus, or nothing."""
import json

from src import config


def _corpus_ids():
    return {d["doc_id"] for d in json.loads(config.DOCS_PATH.read_text(encoding="utf-8"))}


def test_known_question_finds_the_right_article(retriever):
    hits = retriever.search("The console says invalid credentials even though my password is correct")
    assert hits and hits[0].doc_id == "DOC-AUTH-001"
    assert hits == sorted(hits, key=lambda p: -p.score)  # ranked, with scores


def test_returned_ids_resolve_to_the_corpus(retriever, dev_tickets):
    ids = _corpus_ids()
    for t in dev_tickets[:20]:
        for p in retriever.search(t["body"]):
            assert p.doc_id in ids
            assert p.chunk_id.startswith(p.doc_id + "#")
            assert p.chunk_id in retriever.known_chunks
            assert p.score >= retriever.min_score


def test_irrelevant_query_returns_nothing(retriever):
    assert retriever.search("What is a good recipe for banana bread with walnuts?") == []
    assert retriever.search("") == []
