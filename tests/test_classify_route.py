"""A3: class plus numeric confidence. A5: thresholded, deterministic routing."""
from src.ingest import normalise
from src.models import Classification, Passage, Scored
from src.route import ALWAYS_ESCALATE, decide


def test_every_ticket_gets_class_and_confidence(classifier, dev_tickets):
    for record in dev_tickets[:25]:
        c = classifier.classify(normalise(record))
        assert c.intent.value and c.urgency.value
        assert 0.0 <= c.intent.confidence <= 1.0
        assert 0.0 <= c.urgency.confidence <= 1.0
        assert 0.0 <= c.answerability <= 1.0
        assert len(c.intent_alternatives) == 2  # the alternatives considered are recorded


def test_unclassifiable_ticket_gets_defined_fallback(classifier):
    c = classifier.classify(normalise({"ticket_id": "E", "channel": "chat", "body": ""}))
    assert c.fallback_used and c.intent.value == "unclear_request" and c.intent.confidence == 0.0


def _c(intent="authentication_failure", conf=0.9, answerability=0.9, alts=()):
    return Classification(intent=Scored(value=intent, confidence=conf), urgency=Scored(value="low", confidence=0.5),
                          intent_alternatives=[Scored(value=a, confidence=b) for a, b in alts],
                          answerability=answerability)


P = [Passage(chunk_id="DOC-AUTH-001#resolution", doc_id="DOC-AUTH-001", title="t", section="Resolution",
             text="x", score=0.7)]


def test_same_input_same_decision(classifier, retriever, dev_tickets):
    for record in dev_tickets[:15]:
        t = normalise(record)
        first = decide(classifier.classify(t), retriever.search(t.text), 0.55)
        for _ in range(3):
            again = decide(classifier.classify(t), retriever.search(t.text), 0.55)
            assert again.model_dump() == first.model_dump()


def test_confident_documented_ticket_is_answered():
    d = decide(_c(), P, 0.55, answer_threshold=0.55)
    assert d.action == "auto_respond" and d.reason


def test_mandatory_classes_always_escalate():
    for intent in ALWAYS_ESCALATE:
        assert decide(_c(intent=intent, conf=1.0), P, 0.55).action == "escalate"


def test_below_threshold_escalates_with_readable_reason():
    d = decide(_c(conf=0.4), P, 0.55)
    assert d.action == "escalate" and d.rule == "low_confidence" and "threshold" in d.reason


def test_not_answerable_escalates():
    d = decide(_c(answerability=0.2), P, 0.55, answer_threshold=0.55)
    assert d.action == "escalate" and d.rule == "not_answerable"


def test_no_documentation_escalates():
    assert decide(_c(), [], 0.55, answer_threshold=0.55).rule == "no_documentation"


def test_risky_second_choice_escalates():
    d = decide(_c(conf=0.6, alts=[("security_incident", 0.35)]), P, 0.55, answer_threshold=0.55)
    assert d.rule == "risky_alternative"


def test_kill_switch_stops_auto_answers():
    d = decide(_c(), P, 0.55, auto_enabled=False)
    assert d.action == "escalate" and d.rule == "kill_switch"
