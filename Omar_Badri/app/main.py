"""FastAPI app: build a form, share the fill link, watch live results.

Run from the Omar_Badri folder:
    uvicorn app.main:app --reload
then open http://127.0.0.1:8000
"""

from __future__ import annotations

import io
from pathlib import Path

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import HTMLResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import ValidationError

from . import analysis, storage
from .models import FormDef, NewForm, validate_answers

APP_DIR = Path(__file__).resolve().parent
DEMO_RESULTS_TOKEN = "demo-results"

app = FastAPI(title="Form & Analyze")
app.mount("/static", StaticFiles(directory=APP_DIR / "static"), name="static")
templates = Jinja2Templates(directory=APP_DIR / "templates")


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _form_or_404(token: str, kind: str) -> FormDef:
    form = storage.find_form_by_token(token, kind)
    if form is None:
        raise HTTPException(status_code=404, detail="This link is not valid. Check that you copied all of it.")
    return form


def _links(request: Request, form: FormDef) -> dict:
    base = str(request.base_url).rstrip("/")
    return {
        "fill_url": f"{base}/f/{form.fill_token}",
        "results_url": f"{base}/r/{form.results_token}",
    }


def _validation_messages(exc: ValidationError) -> list[str]:
    messages = []
    for err in exc.errors():
        msg = err.get("msg", "Invalid value").removeprefix("Value error, ")
        loc = [str(p) for p in err.get("loc", [])]
        if len(loc) >= 2 and loc[0] == "questions" and loc[1].isdigit() and not msg.startswith('"'):
            msg = f"Question {int(loc[1]) + 1}: {msg}"
        elif loc and loc[0] == "title":
            msg = "Please give the form a title."
        messages.append(msg)
    return messages


@app.exception_handler(HTTPException)
async def _http_error(request: Request, exc: HTTPException):
    if request.url.path.startswith("/api/"):
        return JSONResponse({"detail": exc.detail}, status_code=exc.status_code)
    return templates.TemplateResponse(
        request, "error.html", {"message": exc.detail, "status": exc.status_code}, status_code=exc.status_code
    )


# ---------------------------------------------------------------------------
# Builder
# ---------------------------------------------------------------------------

@app.get("/", response_class=HTMLResponse)
def builder(request: Request):
    demo = storage.find_form_by_token(DEMO_RESULTS_TOKEN, "results")
    return templates.TemplateResponse(request, "builder.html", {"demo": demo})


@app.post("/api/forms")
async def create_form(request: Request):
    try:
        new = NewForm.model_validate(await request.json())
    except ValidationError as exc:
        return JSONResponse({"errors": _validation_messages(exc)}, status_code=422)
    except ValueError:
        return JSONResponse({"errors": ["The form data could not be read."]}, status_code=400)
    form = storage.create_form(new)
    return {"id": form.id, **_links(request, form), "results_path": f"/r/{form.results_token}"}


# ---------------------------------------------------------------------------
# Filling in a form
# ---------------------------------------------------------------------------

@app.get("/f/{token}", response_class=HTMLResponse)
def fill_page(request: Request, token: str):
    form = _form_or_404(token, "fill")
    return templates.TemplateResponse(request, "fill.html", {"form": form, "values": {}, "errors": {}})


@app.post("/f/{token}", response_class=HTMLResponse)
async def submit(request: Request, token: str):
    form = _form_or_404(token, "fill")
    data = await request.form()
    raw = {q.id: [str(v) for v in data.getlist(q.id)] for q in form.questions}
    answers, errors = validate_answers(form, raw)
    if errors:
        return templates.TemplateResponse(
            request, "fill.html", {"form": form, "values": raw, "errors": errors}, status_code=400
        )
    storage.add_response(form, answers)
    return templates.TemplateResponse(request, "thanks.html", {"form": form})


# ---------------------------------------------------------------------------
# Results dashboard
# ---------------------------------------------------------------------------

@app.get("/r/{token}", response_class=HTMLResponse)
def results_page(request: Request, token: str, new: int = 0):
    form = _form_or_404(token, "results")
    return templates.TemplateResponse(
        request,
        "results.html",
        {
            "form": form,
            "links": _links(request, form),
            "is_new": bool(new),
            "comparable": analysis.comparable_questions(form),
            "is_demo": token == DEMO_RESULTS_TOKEN,
        },
    )


@app.get("/api/r/{token}/stats")
def stats(token: str):
    form = _form_or_404(token, "results")
    df = storage.load_responses(form)
    return {
        "overview": analysis.overview(form, df),
        "questions": analysis.summarize_all(form, df),
    }


@app.get("/api/r/{token}/compare")
def compare(token: str, a: str = Query(...), b: str = Query(...)):
    form = _form_or_404(token, "results")
    df = storage.load_responses(form)
    try:
        return analysis.compare(form, df, a, b)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.get("/api/r/{token}/responses")
def responses(token: str, limit: int = Query(50, ge=1, le=500)):
    form = _form_or_404(token, "results")
    df = storage.load_responses(form)
    latest = df.iloc[::-1].head(limit)
    return {
        "total": len(df),
        "columns": [{"id": "submitted_at", "text": "Submitted"}]
        + [{"id": q.id, "text": q.text} for q in form.questions],
        "rows": latest[["submitted_at"] + [q.id for q in form.questions]].values.tolist(),
    }


def _safe_cell(value: str) -> str:
    """Stop spreadsheet apps from running answers as formulas (CSV injection)."""
    if value and value[0] in "=+-@\t\r":
        try:
            float(value)
            return value  # a negative number is fine
        except ValueError:
            return "'" + value
    return value


@app.get("/r/{token}/responses.csv")
def download_csv(token: str):
    form = _form_or_404(token, "results")
    df = storage.load_responses(form)
    out = df.copy()
    for q in form.questions:
        out[q.id] = out[q.id].map(_safe_cell)
    out = out.rename(columns={q.id: q.text for q in form.questions})
    buffer = io.StringIO()
    out.to_csv(buffer, index=False)
    filename = f"{form.id}-responses.csv"
    return StreamingResponse(
        iter([buffer.getvalue().encode("utf-8-sig")]),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )

