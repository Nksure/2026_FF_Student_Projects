"""Analysis of form responses.

Shared by the live results dashboard and the analysis notebook, so both always
compute the same numbers. Every function takes the form definition and the
responses table (as returned by storage.load_responses) and returns plain
Python data (dicts and lists) that can be sent as JSON or plotted.
"""

from __future__ import annotations

import math
import re
from collections import Counter

import numpy as np
import pandas as pd
from scipy import stats

from .models import MULTI_SEP, FormDef, Question

SIGNIFICANCE = 0.05
FEW_RESPONSES = 20

NUMERIC_TYPES = ("number", "scale")
CATEGORY_TYPES = ("single",)
COMPARABLE_TYPES = NUMERIC_TYPES + CATEGORY_TYPES

STOPWORDS = set(
    """a an and are as at be but by for from has have i if in into is it its me my no not of on or our
    so than that the their them then there these they this to too very was we were what when which who
    will with you your just also can do does did dont im ive about more most some any all out up""".split()
)


# ---------------------------------------------------------------------------
# Turning the text table into typed values
# ---------------------------------------------------------------------------

def _clean(value):
    """Make numbers JSON-safe (NaN/inf become None, numpy types become Python types)."""
    if isinstance(value, (np.floating, float)):
        value = float(value)
        if math.isnan(value) or math.isinf(value):
            return None
        return round(value, 4)
    if isinstance(value, np.integer):
        return int(value)
    return value


def column(df: pd.DataFrame, q: Question) -> pd.Series:
    """One question's answers with the right type; unanswered values are NaN/None."""
    raw = df[q.id].replace("", np.nan)
    if q.type in NUMERIC_TYPES:
        return pd.to_numeric(raw, errors="coerce")
    if q.type == "multi":
        return raw.map(lambda v: v.split(MULTI_SEP) if isinstance(v, str) else np.nan)
    return raw


def typed_frame(form: FormDef, df: pd.DataFrame, *, labels: bool = False) -> pd.DataFrame:
    """All answers with proper types. With labels=True, columns use the question text."""
    out = pd.DataFrame({q.id: column(df, q) for q in form.questions})
    out.insert(0, "submitted_at", pd.to_datetime(df["submitted_at"], errors="coerce", utc=True))
    for q in form.questions:
        if q.type == "single":
            out[q.id] = pd.Categorical(out[q.id], categories=_category_order(q, out[q.id]))
    if labels:
        out = out.rename(columns={q.id: q.text for q in form.questions})
    return out


def _category_order(q: Question, values: pd.Series) -> list[str]:
    """The form's option order, plus any extra values found in the data (e.g. after an import)."""
    extra = sorted(set(values.dropna()) - set(q.options))
    return list(q.options) + extra


# ---------------------------------------------------------------------------
# Overview and one-question summaries
# ---------------------------------------------------------------------------

def overview(form: FormDef, df: pd.DataFrame) -> dict:
    times = pd.to_datetime(df["submitted_at"], errors="coerce", utc=True).dropna()
    per_day = times.dt.strftime("%Y-%m-%d").value_counts().sort_index()
    answered = {q.id: int((df[q.id] != "").sum()) for q in form.questions}
    total = len(df)
    completion = (
        sum(answered.values()) / (total * len(form.questions)) if total and form.questions else None
    )
    return {
        "total": total,
        "first": times.min().isoformat() if len(times) else None,
        "last": times.max().isoformat() if len(times) else None,
        "per_day": {"labels": list(per_day.index), "counts": [int(c) for c in per_day.values]},
        "completion_rate": _clean(completion),
    }


def summarize_question(q: Question, df: pd.DataFrame) -> dict:
    series = column(df, q)
    answered = int(series.notna().sum())
    base = {
        "id": q.id,
        "text": q.text,
        "type": q.type,
        "answered": answered,
        "skipped": int(len(series) - answered),
    }

    if q.type == "single":
        counts = series.value_counts()
        labels = _category_order(q, series)
        values = [int(counts.get(label, 0)) for label in labels]
        base.update(_bars(labels, values, answered))
        if answered:
            base["most_common"] = labels[int(np.argmax(values))]

    elif q.type == "multi":
        counter: Counter[str] = Counter()
        for picks in series.dropna():
            counter.update(picks)
        labels = list(q.options) + sorted(set(counter) - set(q.options))
        values = [counter.get(label, 0) for label in labels]
        # Percent of people who answered the question that picked each option.
        base.update(_bars(labels, values, answered))
        base["note"] = "Several answers allowed, so percentages can add up to more than 100%."

    elif q.type == "scale":
        values_range = list(range(q.scale_min, q.scale_max + 1))
        counts = series.value_counts()
        labels = [str(v) for v in values_range]
        values = [int(counts.get(v, 0)) for v in values_range]
        base.update(_bars(labels, values, answered))
        base.update(_numbers(series))
        base["scale_min_label"] = q.scale_min_label
        base["scale_max_label"] = q.scale_max_label

    elif q.type == "number":
        base.update(_numbers(series))
        base.update(_histogram(series.dropna()))

    elif q.type == "text":
        texts = series.dropna().astype(str)
        words = Counter(
            w
            for t in texts
            for w in re.findall(r"[^\W\d_]{3,}", t.lower())
            if w not in STOPWORDS
        )
        base["top_words"] = [{"word": w, "count": c} for w, c in words.most_common(15)]
        base["latest"] = list(texts.iloc[::-1].head(10))

    return base


def summarize_all(form: FormDef, df: pd.DataFrame) -> list[dict]:
    return [summarize_question(q, df) for q in form.questions]


def _bars(labels: list[str], values: list[int], answered: int) -> dict:
    percents = [_clean(100 * v / answered) if answered else 0 for v in values]
    return {"labels": labels, "counts": values, "percents": percents}


def _numbers(series: pd.Series) -> dict:
    s = series.dropna()
    if s.empty:
        return {"mean": None, "median": None, "std": None, "min": None, "max": None}
    return {
        "mean": _clean(s.mean()),
        "median": _clean(s.median()),
        "std": _clean(s.std()) if len(s) > 1 else None,
        "min": _clean(s.min()),
        "max": _clean(s.max()),
    }


def _histogram(s: pd.Series) -> dict:
    if s.empty:
        return {"labels": [], "counts": []}
    unique = np.sort(s.unique())
    # Few whole-number values (e.g. ages, grades): one bar per value reads better than bins.
    if len(unique) <= 21 and np.all(np.equal(np.mod(unique, 1), 0)):
        counts = s.value_counts()
        labels = list(range(int(unique.min()), int(unique.max()) + 1))
        return {"labels": [str(v) for v in labels], "counts": [int(counts.get(v, 0)) for v in labels]}
    bins = min(12, max(5, int(math.sqrt(len(s)))))
    counts, edges = np.histogram(s, bins=bins)
    labels = [f"{_fmt(edges[i])}–{_fmt(edges[i + 1])}" for i in range(len(counts))]
    return {"labels": labels, "counts": [int(c) for c in counts]}


def _fmt(x: float) -> str:
    return f"{x:.0f}" if abs(x) >= 10 or float(x).is_integer() else f"{x:.2g}"


# ---------------------------------------------------------------------------
# Comparing two questions
# ---------------------------------------------------------------------------

def comparable_questions(form: FormDef) -> list[Question]:
    return [q for q in form.questions if q.type in COMPARABLE_TYPES]


def compare(form: FormDef, df: pd.DataFrame, qid_a: str, qid_b: str) -> dict:
    """How two questions relate. Picks the method from the question types:

    - choice x choice  -> cross-table, chi-square test, Cramer's V
    - number x number  -> scatter, Spearman correlation
    - choice x number  -> group averages, t-test (2 groups) or ANOVA (3+ groups)
    """
    qa = next((q for q in form.questions if q.id == qid_a), None)
    qb = next((q for q in form.questions if q.id == qid_b), None)
    if qa is None or qb is None:
        raise ValueError("Unknown question.")
    if qa.id == qb.id:
        raise ValueError("Pick two different questions.")
    for q in (qa, qb):
        if q.type not in COMPARABLE_TYPES:
            raise ValueError(f'"{q.text}" cannot be compared (only choice, scale and number questions can).')

    a, b = column(df, qa), column(df, qb)
    both = pd.DataFrame({"a": a, "b": b}).dropna()
    n = len(both)

    result = {
        "a": {"id": qa.id, "text": qa.text, "type": qa.type},
        "b": {"id": qb.id, "text": qb.text, "type": qb.type},
        "n": n,
        "warnings": [],
    }
    if n < 3:
        result.update(kind="none", verdict="Not enough answers to both questions yet.", p_value=None)
        return result
    if n < FEW_RESPONSES:
        result["warnings"].append(f"Only {n} people answered both questions, so treat this result with caution.")

    a_num, b_num = qa.type in NUMERIC_TYPES, qb.type in NUMERIC_TYPES
    if a_num and b_num:
        result.update(_numeric_vs_numeric(both))
    elif not a_num and not b_num:
        result.update(_category_vs_category(both, qa, qb))
    else:
        # Put the choice question first so groups are its options.
        if a_num:
            grouped = both.rename(columns={"a": "b", "b": "a"})
            result.update(_category_vs_numeric(grouped, qb))
            result["swapped"] = True
        else:
            result.update(_category_vs_numeric(both, qa))
    result["warnings"] += result.pop("extra_warnings", [])
    result["warnings"].append("A link between two answers does not show that one causes the other.")
    return result


def _pvalue(p) -> float | None:
    """p-values are kept unrounded: very small values matter for corrections and plots."""
    p = float(p)
    return None if math.isnan(p) else p


def _strength(value: float, cuts=(0.1, 0.3, 0.5)) -> str:
    v = abs(value)
    if v < cuts[0]:
        return "negligible"
    if v < cuts[1]:
        return "weak"
    if v < cuts[2]:
        return "moderate"
    return "strong"


def _verdict(p: float | None, detail: str) -> str:
    if p is None:
        return "Could not run a test on these answers."
    if p < SIGNIFICANCE:
        return f"Likely related: {detail} ({_p(p)})."
    return f"No clear link: {detail} ({_p(p)})."


def _p(p: float) -> str:
    return "p < 0.001" if p < 0.001 else f"p = {p:.3f}"


def _numeric_vs_numeric(both: pd.DataFrame) -> dict:
    out = {"kind": "correlation", "method": "Spearman rank correlation"}
    if both["a"].nunique() < 2 or both["b"].nunique() < 2:
        out.update(statistic=None, p_value=None, verdict="One of the questions has the same answer everywhere, so there is nothing to compare.")
    else:
        rho, p = stats.spearmanr(both["a"], both["b"])
        direction = "higher values go with higher values" if rho > 0 else "higher values go with lower values"
        out.update(
            statistic=_clean(rho),
            statistic_name="rho",
            p_value=_pvalue(p),
            strength=_strength(rho),
            verdict=_verdict(p, f"{_strength(rho)} correlation, {direction}, rho = {rho:.2f}"),
        )
    sample = both.sample(min(len(both), 1500), random_state=0) if len(both) > 1500 else both
    out["points"] = [[_clean(x), _clean(y)] for x, y in zip(sample["a"], sample["b"])]
    return out


def _category_vs_category(both: pd.DataFrame, qa: Question, qb: Question) -> dict:
    rows = [c for c in _category_order(qa, both["a"]) if c in set(both["a"])]
    cols = [c for c in _category_order(qb, both["b"]) if c in set(both["b"])]
    table = pd.crosstab(both["a"], both["b"]).reindex(index=rows, columns=cols, fill_value=0)
    row_pct = table.div(table.sum(axis=1), axis=0) * 100

    out = {
        "kind": "crosstab",
        "method": "Chi-square test of independence",
        "rows": rows,
        "cols": cols,
        "counts": table.values.tolist(),
        "row_percents": [[_clean(v) for v in r] for r in row_pct.values],
    }
    if table.shape[0] < 2 or table.shape[1] < 2:
        out.update(statistic=None, p_value=None, verdict="Each question needs at least two different answers to compare.")
        return out

    chi2, p, dof, expected = stats.chi2_contingency(table.values)
    v = math.sqrt(chi2 / (table.values.sum() * (min(table.shape) - 1)))
    out.update(
        statistic=_clean(chi2),
        statistic_name="chi²",
        dof=int(dof),
        cramers_v=_clean(v),
        p_value=_pvalue(p),
        strength=_strength(v),
        verdict=_verdict(p, f"{_strength(v)} association, Cramér's V = {v:.2f}"),
    )
    if (expected < 5).mean() > 0.2:
        out["extra_warnings"] = ["Some answer combinations are rare, so the chi-square test is less reliable."]
    return out


def _category_vs_numeric(both: pd.DataFrame, q_cat: Question) -> dict:
    order = [c for c in _category_order(q_cat, both["a"]) if c in set(both["a"])]
    groups = []
    samples = []
    for label in order:
        values = both.loc[both["a"] == label, "b"]
        samples.append(values.values)
        groups.append(
            {
                "label": label,
                "n": int(len(values)),
                "mean": _clean(values.mean()),
                "median": _clean(values.median()),
                "std": _clean(values.std()) if len(values) > 1 else None,
            }
        )
    out = {"kind": "groups", "groups": groups}

    testable = [s for s in samples if len(s) >= 2]
    if len(testable) < 2:
        out.update(method=None, statistic=None, p_value=None, verdict="Need at least two groups with two or more answers each.")
        return out

    if all(np.var(s) == 0 for s in testable) and len({float(s[0]) for s in testable}) == 1:
        out.update(method=None, statistic=None, p_value=None, verdict="All groups have exactly the same values.")
        return out

    if len(testable) == 2:
        t, p = stats.ttest_ind(testable[0], testable[1], equal_var=False)
        out.update(method="Welch's t-test", statistic=_clean(t), statistic_name="t", p_value=_pvalue(p))
    else:
        f, p = stats.f_oneway(*testable)
        out.update(method="One-way ANOVA", statistic=_clean(f), statistic_name="F", p_value=_pvalue(p))

    means = [g for g in groups if g["mean"] is not None and g["n"] >= 2]
    hi = max(means, key=lambda g: g["mean"])
    lo = min(means, key=lambda g: g["mean"])
    detail = f'average is highest for "{hi["label"]}" ({hi["mean"]:.2f}) and lowest for "{lo["label"]}" ({lo["mean"]:.2f})'
    out["verdict"] = _verdict(out["p_value"], detail) if out["p_value"] is not None else "Could not run a test on these answers."
    return out
