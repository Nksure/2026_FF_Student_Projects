"""File storage: one folder per form, holding form.json and responses.csv.

storage/forms/<form_id>/
    form.json       form title, questions and the two secret link tokens
    responses.csv   one row per submitted response, one column per question

No database is needed. Writes to a form are protected by a lock file so two
people submitting at the same moment cannot corrupt the CSV.
"""

from __future__ import annotations

import csv
import json
import os
import re
import secrets
import uuid
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
from filelock import FileLock

from .models import FormDef, NewForm, Question

BASE_DIR = Path(__file__).resolve().parent.parent
DEFAULT_FORMS_DIR = BASE_DIR / "storage" / "forms"

META_COLUMNS = ["response_id", "submitted_at"]


def forms_dir() -> Path:
    """Folder holding all forms. Can be changed with the FORMS_DIR environment variable."""
    path = Path(os.environ.get("FORMS_DIR", DEFAULT_FORMS_DIR))
    path.mkdir(parents=True, exist_ok=True)
    return path


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _slug(text: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return slug[:40] or "form"


def _form_folder(form_id: str) -> Path:
    if not re.fullmatch(r"[a-z0-9-]+", form_id):
        raise ValueError("Invalid form id")
    return forms_dir() / form_id


def _lock(folder: Path) -> FileLock:
    return FileLock(str(folder / ".lock"), timeout=10)


def create_form(
    new: NewForm,
    *,
    form_id: str | None = None,
    fill_token: str | None = None,
    results_token: str | None = None,
    source: str = "",
) -> FormDef:
    """Save a new form and an empty responses file. Returns the saved form."""
    questions = []
    for i, q in enumerate(new.questions, start=1):
        questions.append(q.model_copy(update={"id": f"q{i}"}))

    form = FormDef(
        id=form_id or f"{_slug(new.title)}-{uuid.uuid4().hex[:6]}",
        title=new.title,
        description=new.description,
        created_at=_now(),
        fill_token=fill_token or secrets.token_urlsafe(12),
        results_token=results_token or secrets.token_urlsafe(18),
        questions=questions,
        source=source,
    )

    folder = _form_folder(form.id)
    folder.mkdir(parents=True, exist_ok=False)
    with _lock(folder):
        (folder / "form.json").write_text(form.model_dump_json(indent=2), encoding="utf-8")
        with open(folder / "responses.csv", "w", newline="", encoding="utf-8") as f:
            csv.writer(f).writerow(META_COLUMNS + [q.id for q in questions])
    return form


def load_form(form_id: str) -> FormDef:
    folder = _form_folder(form_id)
    return FormDef.model_validate_json((folder / "form.json").read_text(encoding="utf-8"))


def list_forms() -> list[FormDef]:
    forms = []
    for folder in sorted(forms_dir().iterdir()):
        if (folder / "form.json").is_file():
            try:
                forms.append(load_form(folder.name))
            except (ValueError, OSError):
                continue  # skip broken or foreign folders
    return forms


def find_form_by_token(token: str, kind: str) -> FormDef | None:
    """Find the form whose fill or results token matches. kind is "fill" or "results"."""
    attr = "fill_token" if kind == "fill" else "results_token"
    for form in list_forms():
        if secrets.compare_digest(getattr(form, attr), token):
            return form
    return None


def add_response(form: FormDef, answers: dict[str, str], *, submitted_at: str | None = None) -> str:
    """Append one response row. `answers` maps question id -> value as text."""
    folder = _form_folder(form.id)
    response_id = uuid.uuid4().hex[:12]
    row = [response_id, submitted_at or _now()] + [answers.get(q.id, "") for q in form.questions]
    with _lock(folder):
        with open(folder / "responses.csv", "a", newline="", encoding="utf-8") as f:
            csv.writer(f).writerow(row)
    return response_id


def add_responses_bulk(form: FormDef, rows: list[dict[str, str]], *, submitted_at: list[str] | None = None) -> int:
    """Append many responses at once (used when importing a dataset)."""
    folder = _form_folder(form.id)
    with _lock(folder):
        with open(folder / "responses.csv", "a", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            for i, answers in enumerate(rows):
                when = submitted_at[i] if submitted_at else _now()
                writer.writerow(
                    [uuid.uuid4().hex[:12], when] + [answers.get(q.id, "") for q in form.questions]
                )
    return len(rows)


def responses_path(form: FormDef) -> Path:
    return _form_folder(form.id) / "responses.csv"


def load_responses(form: FormDef) -> pd.DataFrame:
    """All responses as a table of text values (empty answers are empty strings)."""
    folder = _form_folder(form.id)
    with _lock(folder):
        df = pd.read_csv(folder / "responses.csv", dtype=str, keep_default_na=False, encoding="utf-8")
    expected = META_COLUMNS + [q.id for q in form.questions]
    for col in expected:
        if col not in df.columns:
            df[col] = ""
    return df[expected]


def question_by_id(form: FormDef, qid: str) -> Question | None:
    return next((q for q in form.questions if q.id == qid), None)
