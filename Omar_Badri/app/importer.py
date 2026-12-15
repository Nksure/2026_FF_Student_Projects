"""Turn an existing CSV file into a form with responses.

Each column becomes a question. The question type is guessed from the values:
    - whole numbers with few distinct values inside 0..10  -> scale
    - other numbers                                       -> number
    - text with at most 15 distinct values                -> one choice
    - any other text                                      -> free text
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from . import storage
from .models import FormDef, NewForm, Question

MAX_CHOICES = 15
MAX_SCALE_VALUES = 7


def guess_question(name: str, values: pd.Series) -> Question:
    s = values.dropna().astype(str).str.strip()
    s = s[s != ""]
    text = name.replace("_", " ").strip() or "Question"
    numbers = pd.to_numeric(s, errors="coerce")

    if len(s) and numbers.notna().all():
        whole = (numbers % 1 == 0).all()
        lo, hi = numbers.min(), numbers.max()
        if whole and 0 <= lo and hi <= 10 and lo < hi and numbers.nunique() <= MAX_SCALE_VALUES:
            return Question(text=text, type="scale", scale_min=int(lo), scale_max=int(hi))
        return Question(text=text, type="number")

    distinct = s.value_counts()
    if 2 <= len(distinct) <= MAX_CHOICES and not any("|" in v for v in distinct.index):
        return Question(text=text, type="single", options=list(distinct.index))
    return Question(text=text, type="text")


def _as_text(value) -> str:
    if pd.isna(value):
        return ""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value).strip()


def import_dataframe(
    df: pd.DataFrame,
    title: str,
    *,
    description: str = "",
    questions: list[Question] | None = None,
    source: str = "",
    form_id: str | None = None,
    fill_token: str | None = None,
    results_token: str | None = None,
) -> FormDef:
    """Create a form from a table. If `questions` is given it must match the columns in order."""
    if questions is None:
        questions = [guess_question(str(col), df[col]) for col in df.columns]
    if len(questions) != len(df.columns):
        raise ValueError("One question is needed per column.")

    form = storage.create_form(
        NewForm(title=title, description=description, questions=questions),
        form_id=form_id,
        fill_token=fill_token,
        results_token=results_token,
        source=source,
    )
    rows = []
    for record in df.itertuples(index=False):
        rows.append({q.id: _as_text(v) for q, v in zip(form.questions, record)})
    storage.add_responses_bulk(form, rows, submitted_at=[""] * len(rows))
    return form


def import_csv(path: str | Path, title: str, *, sep: str | None = None, **kwargs) -> FormDef:
    df = pd.read_csv(path, sep=sep, engine="python", dtype=str, keep_default_na=True)
    return import_dataframe(df, title, **kwargs)
