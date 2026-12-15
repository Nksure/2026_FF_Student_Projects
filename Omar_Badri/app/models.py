"""Form, question and answer definitions, plus answer validation."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

QuestionType = Literal["text", "number", "single", "multi", "scale"]

# Separator used to store several choices of a "multi" question in one CSV cell.
MULTI_SEP = " | "

MAX_QUESTIONS = 50
MAX_OPTIONS = 30
MAX_TEXT_ANSWER = 2000


class Question(BaseModel):
    id: str = ""
    text: str = Field(min_length=1, max_length=300)
    type: QuestionType
    required: bool = False
    options: list[str] = Field(default_factory=list)
    # Scale questions: lowest and highest value (e.g. 1 to 5).
    scale_min: int = 1
    scale_max: int = 5
    # Optional labels shown under the ends of a scale ("Never", "Always").
    scale_min_label: str = ""
    scale_max_label: str = ""

    @field_validator("text", "scale_min_label", "scale_max_label")
    @classmethod
    def _strip(cls, v: str) -> str:
        return v.strip()

    @field_validator("options")
    @classmethod
    def _clean_options(cls, v: list[str]) -> list[str]:
        cleaned: list[str] = []
        for opt in v:
            opt = opt.strip()
            if opt and opt not in cleaned:
                cleaned.append(opt)
        return cleaned

    @model_validator(mode="after")
    def _check_type_settings(self) -> "Question":
        if not self.text:
            raise ValueError("Question text cannot be empty.")
        if self.type in ("single", "multi"):
            if len(self.options) < 2:
                raise ValueError(f'"{self.text}": choice questions need at least 2 options.')
            if len(self.options) > MAX_OPTIONS:
                raise ValueError(f'"{self.text}": at most {MAX_OPTIONS} options.')
            if any(MULTI_SEP.strip() in o for o in self.options):
                raise ValueError(f'"{self.text}": options cannot contain the "|" character.')
        else:
            self.options = []
        if self.type == "scale":
            if not (0 <= self.scale_min < self.scale_max <= 10):
                raise ValueError(f'"{self.text}": scale must go from a lower to a higher number between 0 and 10.')
        return self


class FormDef(BaseModel):
    id: str
    title: str = Field(min_length=1, max_length=200)
    description: str = Field(default="", max_length=2000)
    created_at: str
    fill_token: str
    results_token: str
    questions: list[Question]
    # Where the data came from, shown on the results page (e.g. for imported datasets).
    source: str = ""


class NewForm(BaseModel):
    """What the builder page sends when a form is created."""

    title: str = Field(min_length=1, max_length=200)
    description: str = Field(default="", max_length=2000)
    questions: list[Question] = Field(min_length=1, max_length=MAX_QUESTIONS)

    @field_validator("title", "description")
    @classmethod
    def _strip(cls, v: str) -> str:
        return v.strip()


def validate_answers(form: FormDef, raw: dict[str, list[str]]) -> tuple[dict[str, str], dict[str, str]]:
    """Check submitted answers against the form.

    `raw` maps question id -> list of submitted values (a list because a
    "multi" question sends several). Returns (clean answers as CSV strings,
    errors by question id).
    """
    answers: dict[str, str] = {}
    errors: dict[str, str] = {}

    for q in form.questions:
        values = [v.strip() for v in raw.get(q.id, []) if v and v.strip()]

        if not values:
            if q.required:
                errors[q.id] = "This question is required."
            answers[q.id] = ""
            continue

        if q.type == "text":
            value = values[0]
            if len(value) > MAX_TEXT_ANSWER:
                errors[q.id] = f"Please keep the answer under {MAX_TEXT_ANSWER} characters."
            answers[q.id] = value

        elif q.type == "number":
            try:
                number = float(values[0].replace(",", "."))
            except ValueError:
                errors[q.id] = "Please enter a number."
                answers[q.id] = ""
                continue
            if number != number or number in (float("inf"), float("-inf")):
                errors[q.id] = "Please enter a number."
                answers[q.id] = ""
                continue
            answers[q.id] = str(int(number)) if number.is_integer() else str(number)

        elif q.type == "scale":
            try:
                number = int(values[0])
            except ValueError:
                errors[q.id] = "Please pick a value on the scale."
                answers[q.id] = ""
                continue
            if not (q.scale_min <= number <= q.scale_max):
                errors[q.id] = "Please pick a value on the scale."
            answers[q.id] = str(number)

        elif q.type == "single":
            if values[0] not in q.options:
                errors[q.id] = "Please pick one of the options."
            answers[q.id] = values[0]

        elif q.type == "multi":
            picked = [v for v in q.options if v in values]  # keep the form's option order
            if len(picked) != len(set(values)):
                errors[q.id] = "Please pick from the listed options."
            answers[q.id] = MULTI_SEP.join(picked)

    return answers, errors
