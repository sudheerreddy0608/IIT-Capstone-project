"""A2: tickets from all four channels normalise into one representation without breaking."""
from src.ingest import normalise


def test_one_ticket_from_each_channel(dev_tickets):
    for channel in ("email", "chat", "docs_comment", "forum"):
        record = next(t for t in dev_tickets if t["channel"] == channel)
        t = normalise(record)
        assert t.channel == channel
        assert t.ticket_id == record["ticket_id"]
        assert t.body and t.text
        assert t.original == record  # original text and channel preserved
        assert not t.ingest_warnings


def test_chat_has_no_subject_and_still_works(dev_tickets):
    chat = next(t for t in dev_tickets if t["channel"] == "chat")
    assert normalise(chat).subject == ""


def test_channel_aliases():
    assert normalise({"channel": "Live Chat", "body": "hi"}).channel == "chat"
    assert normalise({"channel": "community", "body": "hi"}).channel == "forum"
    assert normalise({"channel": "docs", "body": "hi"}).channel == "docs_comment"


def test_bad_input_never_raises():
    for bad in (None, "plain string", 42, [], {}, {"channel": "pigeon"}, {"body": None, "subject": 7}):
        t = normalise(bad)
        assert t.ticket_id
        assert t.channel in ("email", "chat", "docs_comment", "forum", "unknown")


def test_empty_body_is_flagged():
    t = normalise({"ticket_id": "X", "channel": "email", "body": "   "})
    assert "empty body" in t.ingest_warnings


def test_email_quotes_html_and_odd_characters_are_cleaned():
    body = "<p>Login fails&nbsp;again​</p>\n\nOn Mon, Jan 1, Bob wrote:\n> old message\n> more"
    t = normalise({"ticket_id": "E1", "channel": "email", "subject": "Login", "body": body})
    assert "old message" not in t.body
    assert "<p>" not in t.body
    assert "Login fails" in t.body


def test_unicode_survives():
    t = normalise({"ticket_id": "U1", "channel": "forum", "body": "Déploiement échoue 部署失败 🚀"})
    assert "部署失败" in t.body
