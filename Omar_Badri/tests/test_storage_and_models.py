import threading

import pytest
from pydantic import ValidationError

from app import storage
from app.models import NewForm, Question, validate_answers


def test_create_and_load_form(sample_form):
    loaded = storage.load_form(sample_form.id)
    assert loaded.title == "Study habits"
    assert [q.id for q in loaded.questions] == ["q1", "q2", "q3", "q4", "q5"]
    assert loaded.fill_token != loaded.results_token
    assert storage.find_form_by_token(sample_form.fill_token, "fill").id == sample_form.id
    assert storage.find_form_by_token(sample_form.fill_token, "results") is None
    assert storage.find_form_by_token("wrong", "fill") is None


def test_responses_round_trip(sample_form):
    storage.add_response(sample_form, {"q1": "First", "q2": "10", "q3": "4", "q4": "Notes | Videos", "q5": "a, b \"quoted\"\nnew line"})
    df = storage.load_responses(sample_form)
    assert len(df) == 1
    assert df.loc[0, "q5"] == "a, b \"quoted\"\nnew line"
    assert df.loc[0, "q4"] == "Notes | Videos"


def test_concurrent_writes_are_not_lost(sample_form):
    def submit():
        for _ in range(20):
            storage.add_response(sample_form, {"q1": "Second"})

    threads = [threading.Thread(target=submit) for _ in range(5)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert len(storage.load_responses(sample_form)) == 100


def test_choice_question_needs_two_options():
    with pytest.raises(ValidationError):
        Question(text="Pick", type="single", options=["Only one"])


def test_new_form_needs_a_question():
    with pytest.raises(ValidationError):
        NewForm(title="Empty", questions=[])


def test_validate_answers(sample_form):
    answers, errors = validate_answers(
        sample_form,
        {"q1": ["First"], "q2": ["7,5"], "q3": ["3"], "q4": ["Videos", "Notes"], "q5": ["  hi  "]},
    )
    assert errors == {}
    assert answers == {"q1": "First", "q2": "7.5", "q3": "3", "q4": "Notes | Videos", "q5": "hi"}


def test_validate_answers_errors(sample_form):
    _, errors = validate_answers(
        sample_form,
        {"q1": [], "q2": ["lots"], "q3": ["9"], "q4": ["Hacking"], "q5": ["x" * 3000]},
    )
    assert set(errors) == {"q1", "q2", "q3", "q4", "q5"}


def test_invalid_form_id_is_rejected():
    with pytest.raises(ValueError):
        storage.load_form("../../etc")
