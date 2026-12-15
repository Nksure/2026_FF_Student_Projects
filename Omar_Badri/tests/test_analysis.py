import pandas as pd
import pytest

from app import analysis, storage
from app.importer import guess_question, import_dataframe


def _fill(form, rows):
    for r in rows:
        storage.add_response(form, r)
    return storage.load_responses(form)


def test_summaries_by_type(sample_form):
    df = _fill(
        sample_form,
        [
            {"q1": "First", "q2": "10", "q3": "2", "q4": "Notes", "q5": "flashcards help a lot"},
            {"q1": "First", "q2": "20", "q3": "4", "q4": "Notes | Videos", "q5": "videos help"},
            {"q1": "Second", "q2": "", "q3": "5", "q4": "", "q5": ""},
        ],
    )
    s = {q["id"]: q for q in analysis.summarize_all(sample_form, df)}
    assert s["q1"]["counts"] == [2, 1] and s["q1"]["most_common"] == "First"
    assert s["q2"]["mean"] == 15 and s["q2"]["answered"] == 2 and s["q2"]["skipped"] == 1
    assert s["q3"]["labels"] == ["1", "2", "3", "4", "5"] and s["q3"]["counts"] == [0, 1, 0, 1, 1]
    assert s["q4"]["counts"] == [2, 0, 1] and s["q4"]["percents"][0] == 100
    assert {"word": "help", "count": 2} in s["q5"]["top_words"]
    ov = analysis.overview(sample_form, df)
    assert ov["total"] == 3 and len(ov["per_day"]["labels"]) == 1


def test_empty_form_summaries(sample_form):
    df = storage.load_responses(sample_form)
    assert analysis.overview(sample_form, df)["total"] == 0
    assert all(q["answered"] == 0 for q in analysis.summarize_all(sample_form, df))


def test_compare_picks_the_right_method(sample_form):
    rows = []
    for i in range(40):
        first = i % 2 == 0
        rows.append({"q1": "First" if first else "Second", "q2": str(5 + i if first else i), "q3": str(1 + i % 5)})
    df = _fill(sample_form, rows)

    groups = analysis.compare(sample_form, df, "q1", "q2")
    assert groups["kind"] == "groups" and groups["method"] == "Welch's t-test"
    assert groups["p_value"] is not None and groups["verdict"]

    swapped = analysis.compare(sample_form, df, "q2", "q1")
    assert swapped["kind"] == "groups" and swapped["swapped"] is True

    corr = analysis.compare(sample_form, df, "q2", "q3")
    assert corr["kind"] == "correlation" and len(corr["points"]) == 40


def test_compare_rejects_text_and_same_question(sample_form):
    df = storage.load_responses(sample_form)
    with pytest.raises(ValueError):
        analysis.compare(sample_form, df, "q1", "q5")
    with pytest.raises(ValueError):
        analysis.compare(sample_form, df, "q1", "q1")


def test_compare_with_too_few_answers(sample_form):
    df = _fill(sample_form, [{"q1": "First", "q2": "1"}])
    assert analysis.compare(sample_form, df, "q1", "q2")["kind"] == "none"


def test_crosstab():
    df = pd.DataFrame(
        {"group": ["a"] * 30 + ["b"] * 30, "answer": ["yes"] * 25 + ["no"] * 5 + ["yes"] * 5 + ["no"] * 25}
    )
    form = import_dataframe(df, "Crosstab test")
    result = analysis.compare(form, storage.load_responses(form), "q1", "q2")
    assert result["kind"] == "crosstab"
    assert result["p_value"] < 0.05 and result["verdict"].startswith("Likely related")


def test_guess_question_types():
    assert guess_question("score", pd.Series(["1", "3", "5", "2"])).type == "scale"
    assert guess_question("income", pd.Series(["1200", "3400.5", "800"])).type == "number"
    assert guess_question("colour", pd.Series(["red", "blue", "red"])).type == "single"
    assert guess_question("comment", pd.Series([f"text {i}" for i in range(40)])).type == "text"


def test_demo_dataset_builds():
    from src import build_demo

    build_demo.build()
    form = storage.find_form_by_token(build_demo.DEMO_RESULTS_TOKEN, "results")
    df = storage.load_responses(form)
    assert len(df) == 649
    summary = analysis.summarize_question(form.questions[-1], df)
    assert summary["mean"] == pytest.approx(11.906, abs=0.001)
