"""Open questions answered by the model from masked case analysis."""

import json
from types import SimpleNamespace

from app.intel import ask_model
from app.intel.ask_model import Masker
from app.library import service as library_service

from test_case_brief import _world
from test_cases import _auth, _token


class FakeModel:
    def __init__(self, reply: str) -> None:
        self.reply = reply
        self.sent: list[list[dict]] = []

    def complete(self, *, messages, **_):
        self.sent.append(messages)
        return SimpleNamespace(text=self.reply)


def _sent_text(model: FakeModel) -> str:
    return json.dumps(model.sent, ensure_ascii=False)


def test_masker_labels_and_restores():
    masker = Masker()
    facts = masker.facts(
        {"id": "x", "name": "Kona Ravi", "phones": ["9000000001"], "note": "Kona Ravi again"}
    )
    assert facts == {"name": "P1", "phones": ["PH1"], "note": "Kona Ravi again"}
    assert masker.text("Is Kona Ravi on 9000000001 or 9123456780?") == "Is P1 on PH1 or PH2?"
    assert (
        masker.restore("P1 used PH1; P9 is unknown") == "Kona Ravi used 9000000001; P9 is unknown"
    )


def test_open_question_about_a_case_goes_to_the_model_masked(db, client, monkeypatch):
    officer, main, *_ = _world(db)
    model = FakeModel("P1 is the key accused; ask about PH1 and V1.")
    monkeypatch.setattr(library_service, "library_model", lambda: model)
    body = client.post(
        "/library/ask",
        json={"question": "any interesting analysis about this case?", "case_id": str(main.id)},
        headers=_auth(_token(client, officer)),
    ).json()
    assert body["kind"] == "analysis"
    assert body["subject"] == {"kind": "case", "id": str(main.id), "label": "50/2026"}
    sent = _sent_text(model)
    for secret in ("Kona Ravi", "Bonu Appa Rao", "9000000001", "AP 05 AB 1234", str(main.id)):
        assert secret not in sent
    assert "50/2026" in sent  # FIR numbers and counts are what the model works from
    labels = {"P1", "PH1", "V1"}
    assert not any(label in body["answer"].split() for label in labels)
    assert "9000000001" in body["answer"] and "AP 05 AB 1234" in body["answer"]


def test_general_question_answers_from_figures(db, client, monkeypatch):
    officer, *_ = _world(db)
    ask_model._overview_cache.clear()
    model = FakeModel("Most cases are ID liquor.")
    monkeypatch.setattr(library_service, "library_model", lambda: model)
    body = client.post(
        "/library/ask",
        json={"question": "which places have the most cases this year?"},
        headers=_auth(_token(client, officer)),
    ).json()
    assert body["kind"] == "analysis" and body["subject"] is None
    stats = json.loads(model.sent[0][1]["content"].removeprefix("STATS:\n"))
    # Four cases in the officer's district; the other district's case is left out.
    assert stats["total_cases"] == 4
    assert "Kona Ravi" not in _sent_text(model)


def test_case_follow_up_without_a_model_gives_the_brief(db, client, monkeypatch):
    officer, main, *_ = _world(db)
    monkeypatch.setattr(library_service, "library_model", lambda: None)
    body = client.post(
        "/library/ask",
        json={"question": "anything interesting here?", "case_id": str(main.id)},
        headers=_auth(_token(client, officer)),
    ).json()
    assert body["kind"] == "case" and body["focus"] == "summary"


def test_law_questions_still_go_to_the_law(db, client, monkeypatch):
    officer, *_ = _world(db)
    model = FakeModel("NOT_FOUND")
    monkeypatch.setattr(library_service, "library_model", lambda: model)
    assert ask_model.is_law_question("what is the punishment under section 34(a)?")
    assert not ask_model.is_law_question("which stations are growing?")
