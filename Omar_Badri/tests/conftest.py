import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


@pytest.fixture(autouse=True)
def temp_forms_dir(tmp_path, monkeypatch):
    """Every test gets its own empty storage folder, so real forms are never touched."""
    monkeypatch.setenv("FORMS_DIR", str(tmp_path / "forms"))
    return tmp_path / "forms"


@pytest.fixture
def sample_form():
    from app import storage
    from app.models import NewForm, Question

    return storage.create_form(
        NewForm(
            title="Study habits",
            questions=[
                Question(text="Year", type="single", options=["First", "Second"], required=True),
                Question(text="Hours of study per week", type="number"),
                Question(text="Stress level", type="scale", scale_min_label="Low", scale_max_label="High"),
                Question(text="Tools you use", type="multi", options=["Notes", "Flashcards", "Videos"]),
                Question(text="Any comments?", type="text"),
            ],
        )
    )
