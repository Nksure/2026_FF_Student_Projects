from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)

NEW_FORM = {
    "title": "Class feedback",
    "questions": [
        {"text": "How was the class?", "type": "scale", "required": True},
        {"text": "Favourite part", "type": "single", "options": ["Lecture", "Lab"]},
        {"text": "Comments", "type": "text"},
    ],
}


def _create():
    res = client.post("/api/forms", json=NEW_FORM)
    assert res.status_code == 200
    body = res.json()
    return body["fill_url"].rsplit("/", 1)[1], body["results_url"].rsplit("/", 1)[1]


def test_builder_page_loads():
    assert client.get("/").status_code == 200


def test_create_fill_and_see_results():
    fill, results = _create()

    page = client.get(f"/f/{fill}")
    assert page.status_code == 200 and "How was the class?" in page.text

    res = client.post(f"/f/{fill}", data={"q1": "4", "q2": "Lab", "q3": "Great <b>class</b>"})
    assert res.status_code == 200 and "Thank you" in res.text

    stats = client.get(f"/api/r/{results}/stats").json()
    assert stats["overview"]["total"] == 1
    assert stats["questions"][0]["mean"] == 4

    rows = client.get(f"/api/r/{results}/responses").json()["rows"]
    assert rows[0][3] == "Great <b>class</b>"  # stored as typed; the page escapes it when showing it

    assert client.get(f"/r/{results}").status_code == 200
    csv = client.get(f"/r/{results}/responses.csv")
    assert csv.status_code == 200 and "How was the class?" in csv.text


def test_missing_required_answer_is_shown_again():
    fill, results = _create()
    res = client.post(f"/f/{fill}", data={"q2": "Lab"})
    assert res.status_code == 400 and "This question is required." in res.text
    assert 'value="Lab" checked' in res.text
    assert client.get(f"/api/r/{results}/stats").json()["overview"]["total"] == 0


def test_tokens_are_not_interchangeable():
    fill, results = _create()
    assert client.get(f"/r/{fill}").status_code == 404
    assert client.get(f"/f/{results}").status_code == 404
    assert client.get("/api/r/nope/stats").status_code == 404


def test_invalid_form_is_rejected():
    res = client.post("/api/forms", json={"title": "", "questions": []})
    assert res.status_code == 422 and res.json()["errors"]
    bad = {"title": "x", "questions": [{"text": "Pick", "type": "single", "options": ["one"]}]}
    assert client.post("/api/forms", json=bad).status_code == 422


def test_csv_download_blocks_formulas():
    fill, results = _create()
    client.post(f"/f/{fill}", data={"q1": "3", "q3": "=HYPERLINK(\"http://x\")"})
    csv = client.get(f"/r/{results}/responses.csv").text
    assert "'=HYPERLINK" in csv


def test_compare_endpoint():
    fill, results = _create()
    for score, part in [("5", "Lab"), ("4", "Lab"), ("2", "Lecture"), ("1", "Lecture")]:
        client.post(f"/f/{fill}", data={"q1": score, "q2": part})
    res = client.get(f"/api/r/{results}/compare", params={"a": "q2", "b": "q1"})
    assert res.status_code == 200 and res.json()["kind"] == "groups"
    assert client.get(f"/api/r/{results}/compare", params={"a": "q1", "b": "q3"}).status_code == 400
