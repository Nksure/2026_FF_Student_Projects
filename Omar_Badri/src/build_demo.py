"""Build the demo form from the UCI Student Performance dataset.

Each selected column of data/student-por.csv becomes a survey question with a
readable wording, and each student becomes one anonymous response. The result
is saved as storage/forms/demo-student-performance/ and can be opened at
http://127.0.0.1:8000/r/demo-results once the app is running.

Run from the Omar_Badri folder (rebuilds the demo from scratch):
    python src/build_demo.py
"""

from __future__ import annotations

import shutil
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app import storage  # noqa: E402
from app.importer import import_dataframe  # noqa: E402
from app.models import Question  # noqa: E402

DATA_FILE = ROOT / "data" / "student-por.csv"
DEMO_ID = "demo-student-performance"
DEMO_FILL_TOKEN = "demo-fill"
DEMO_RESULTS_TOKEN = "demo-results"

YES_NO = {"yes": "Yes", "no": "No"}
FIVE_LOW_HIGH = ("Very low", "Very high")

# column -> (question, how to turn the dataset's codes into readable answers)
QUESTIONS: list[tuple[str, Question, dict | None]] = [
    ("sex", Question(text="Sex", type="single", options=["Female", "Male"]), {"F": "Female", "M": "Male"}),
    ("age", Question(text="Age", type="number"), None),
    ("address", Question(text="Where do you live?", type="single", options=["Urban area", "Rural area"]), {"U": "Urban area", "R": "Rural area"}),
    (
        "Medu",
        Question(
            text="Mother's education",
            type="single",
            options=["None", "Primary (up to 4th grade)", "5th to 9th grade", "Secondary", "Higher education"],
        ),
        {0: "None", 1: "Primary (up to 4th grade)", 2: "5th to 9th grade", 3: "Secondary", 4: "Higher education"},
    ),
    (
        "studytime",
        Question(text="Weekly study time", type="single", options=["Under 2 hours", "2 to 5 hours", "5 to 10 hours", "Over 10 hours"]),
        {1: "Under 2 hours", 2: "2 to 5 hours", 3: "5 to 10 hours", 4: "Over 10 hours"},
    ),
    (
        "failures",
        Question(text="How many classes have you failed before?", type="single", options=["0", "1", "2", "3 or more"]),
        {0: "0", 1: "1", 2: "2", 3: "3 or more"},
    ),
    ("schoolsup", Question(text="Do you get extra educational support from school?", type="single", options=["Yes", "No"]), YES_NO),
    ("famsup", Question(text="Does your family help you with studying?", type="single", options=["Yes", "No"]), YES_NO),
    ("paid", Question(text="Do you take extra paid classes in this subject?", type="single", options=["Yes", "No"]), YES_NO),
    ("activities", Question(text="Do you do extra-curricular activities?", type="single", options=["Yes", "No"]), YES_NO),
    ("higher", Question(text="Do you want to go on to higher education?", type="single", options=["Yes", "No"]), YES_NO),
    ("internet", Question(text="Do you have internet access at home?", type="single", options=["Yes", "No"]), YES_NO),
    ("romantic", Question(text="Are you in a romantic relationship?", type="single", options=["Yes", "No"]), YES_NO),
    ("famrel", Question(text="Quality of family relationships", type="scale", scale_min_label="Very bad", scale_max_label="Excellent"), None),
    ("freetime", Question(text="Free time after school", type="scale", scale_min_label=FIVE_LOW_HIGH[0], scale_max_label=FIVE_LOW_HIGH[1]), None),
    ("goout", Question(text="Going out with friends", type="scale", scale_min_label=FIVE_LOW_HIGH[0], scale_max_label=FIVE_LOW_HIGH[1]), None),
    ("Dalc", Question(text="Alcohol consumption on school days", type="scale", scale_min_label=FIVE_LOW_HIGH[0], scale_max_label=FIVE_LOW_HIGH[1]), None),
    ("Walc", Question(text="Alcohol consumption at weekends", type="scale", scale_min_label=FIVE_LOW_HIGH[0], scale_max_label=FIVE_LOW_HIGH[1]), None),
    ("health", Question(text="Current health status", type="scale", scale_min_label="Very bad", scale_max_label="Very good"), None),
    ("absences", Question(text="Number of school absences", type="number"), None),
    ("G3", Question(text="Final grade in Portuguese (0 to 20)", type="number"), None),
]

DESCRIPTION = (
    "Demo built from a real public survey of 649 Portuguese secondary-school students "
    "(Portuguese language course). Each student is shown as one anonymous response."
)
SOURCE = (
    "UCI Machine Learning Repository, Student Performance dataset (Cortez & Silva, 2008), "
    "doi:10.24432/C5TG7T, licence CC BY 4.0"
)


def load_demo_table() -> pd.DataFrame:
    """The dataset's selected columns, converted to readable answers."""
    raw = pd.read_csv(DATA_FILE, sep=";")
    table = pd.DataFrame()
    for col, question, mapping in QUESTIONS:
        values = raw[col]
        if mapping is not None:
            mapped = values.map(mapping)
            if mapped.isna().any():
                bad = sorted(values[mapped.isna()].unique())
                raise ValueError(f"Column {col} has values without a label: {bad}")
            values = mapped
        table[col] = values
    return table


def build() -> None:
    folder = storage.forms_dir() / DEMO_ID
    if folder.exists():
        shutil.rmtree(folder)
    form = import_dataframe(
        load_demo_table(),
        "Student life and grades (demo)",
        description=DESCRIPTION,
        questions=[q for _, q, _ in QUESTIONS],
        source=SOURCE,
        form_id=DEMO_ID,
        fill_token=DEMO_FILL_TOKEN,
        results_token=DEMO_RESULTS_TOKEN,
    )
    count = len(storage.load_responses(form))
    print(f"Built demo form '{form.title}' with {len(form.questions)} questions and {count} responses.")
    print(f"Results: http://127.0.0.1:8000/r/{DEMO_RESULTS_TOKEN}")
    print(f"Fill:    http://127.0.0.1:8000/f/{DEMO_FILL_TOKEN}")


if __name__ == "__main__":
    build()
