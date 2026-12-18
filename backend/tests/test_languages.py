"""Languages: a didi who chose Kannada gets Kannada (when the AI can translate) and Hindi otherwise, never nothing."""
from fastapi.testclient import TestClient

from app import i18n
from app.db import session as dbs
from app.main import app
from app.nlu import rules
from tests.helpers import buyer, fresh, member, outbox, say

client = TestClient(app)


def test_at_least_28_languages_with_south_indian_ones():
    codes = {o["code"] for o in client.get("/api/languages").json()}
    assert len(codes) >= 28
    assert {"kn", "ta", "te", "ml", "tcy"} <= codes


def test_member_language_is_saved_and_falls_back_to_hindi_without_the_ai(monkeypatch):
    fresh()
    with dbs.session_scope() as s:
        kiran, bid = member(s, "Kiran Devi").id, buyer(s).id
    assert client.patch(f"/api/members/{kiran}", json={"language": "kn"}).json()["language"] == "kn"
    assert client.patch(f"/api/members/{kiran}", json={"language": "xx"}).status_code == 400
    say(f"buyer:{bid}", "500 कपड़े के थैले चाहिए, 10 दिन में")
    with dbs.session_scope() as s:
        last = outbox(s, kiran)[-1]
        assert "₹74" in last.text, "no AI key in tests: the Hindi text still goes out"
        assert any("Hindi" in l for l in last.labels)


def test_translated_text_and_buttons(monkeypatch):
    fresh()
    monkeypatch.setattr(i18n, "translate", lambda text, code: (f"[{code}] {text}", True))
    with dbs.session_scope() as s:
        kiran, bid = member(s, "Kiran Devi").id, buyer(s).id
    client.patch(f"/api/members/{kiran}", json={"language": "ta"})
    say(f"buyer:{bid}", "500 कपड़े के थैले चाहिए, 10 दिन में")
    with dbs.session_scope() as s:
        last = outbox(s, kiran)[-1]
        assert last.text.startswith("[ta]") and last.entities["hi_text"] and last.entities["lang"] == "ta"
        assert all(b["title"].startswith("[ta]") for b in last.buttons)
    say(f"member:{kiran}", "ಹೌದು")  # Kannada "yes" is understood without the AI
    with dbs.session_scope() as s:
        assert any("[ta]" in m.text for m in outbox(s, bid)) is False  # the buyer is still in Hindi


def test_yes_no_words_in_south_indian_languages():
    for w in ["ಹೌದು", "சரி", "అవును", "അതെ"]:
        assert rules.is_yes(rules.normalize(w)), w
    for w in ["ಇಲ್ಲ", "இல்லை", "లేదు", "ഇല്ല"]:
        assert rules.is_no(rules.normalize(w)), w
