# Form & Analyze: anonymous forms with live analysis

A small web app for building an anonymous form, sharing it with a link, and watching the answers
and an automatic statistical analysis update live. It is used here to answer one research question
on a public survey dataset:

> **Which habits and background factors are linked to students' final grade?**

The app gives every form two links:

- a **fill link** to share with the people answering (no login, no name, no email);
- a private **results link** with a live dashboard: charts for every question, summary statistics,
  a tool that tests whether two questions are related, the answers table and a CSV download.

There is no database and no external service. Each form is a folder with a `form.json` (questions)
and a `responses.csv` (one row per answer).

## Data

The analysis uses the **Student Performance** dataset from the UCI Machine Learning Repository:
a questionnaire answered by 649 Portuguese secondary-school students (Portuguese language course),
with their final grade from 0 to 20.

- Source: P. Cortez and A. Silva (2008), *Using Data Mining to Predict Secondary School Student
  Performance*. UCI Machine Learning Repository, [doi:10.24432/C5TG7T](https://doi.org/10.24432/C5TG7T).
- Licence: [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
- The file is committed as [`data/student-por.csv`](data/student-por.csv) (93 KB), so nothing has to
  be downloaded. To fetch it again: `python src/download_data.py`.

[`src/build_demo.py`](src/build_demo.py) imports 21 of its columns into the app as a demo form, turning
each coded column into a readable question (for example `studytime = 2` becomes "Weekly study time:
2 to 5 hours"). Each student becomes one anonymous response.

## How to run

You need Python 3.11 or newer (tested with 3.14). From this folder (`Omar_Badri/`):

```bash
python -m venv .venv
# Windows (PowerShell):    .venv\Scripts\Activate.ps1
# Windows (Git Bash):      source .venv/Scripts/activate
# macOS / Linux:           source .venv/bin/activate
pip install -r requirements.txt
```

Keep the virtual environment activated for the steps below.

### 1. Reproduce the analysis

```bash
jupyter nbconvert --to notebook --execute --inplace notebooks/analysis.ipynb
```

or open `notebooks/analysis.ipynb` in Jupyter and use **Restart & Run All**. The notebook rebuilds the
demo form from `data/student-por.csv` in a temporary folder, so it always gives the same results, and
writes its figures and tables to `results/`.

### 2. Run the app

```bash
uvicorn app.main:app
```

Then open:

- <http://127.0.0.1:8000> to create a new form;
- <http://127.0.0.1:8000/r/demo-results> for the demo dashboard built from the dataset
  (its fill link is <http://127.0.0.1:8000/f/demo-fill>).

To let other people on the same network (for example a classroom Wi-Fi) answer a form, start it with
`uvicorn app.main:app --host 0.0.0.0` and share the fill link using your computer's local IP address
instead of `127.0.0.1`.

### 3. Run the tests

```bash
python -m pytest
```

### Other commands

- Rebuild the demo form (for example after submitting test answers to it): `python src/build_demo.py`
- Import any CSV file as a new form: `python src/import_csv.py file.csv --title "My data"`
  (the question type of each column is guessed).

## Results

Full analysis: [`notebooks/analysis.ipynb`](notebooks/analysis.ipynb). Each of the other 20 questions
was compared with the final grade (group averages with a t-test or ANOVA for choice questions, Spearman
correlation for numbers and scales), with a Bonferroni correction because 20 tests were run.

![Evidence of a link between each factor and the final grade](results/factor_evidence.png)

- **Past class failures** have by far the strongest link: students with no past failures average 12.5,
  those with three or more 8.1.
- **Wanting to go on to higher education** (12.3 vs 8.8), **weekly study time** (10.8 for under 2 hours,
  rising to 13.2 for 5 to 10 hours, then levelling off) and **mother's education** (13.1 with higher
  education vs 10.8 with primary) are also clearly linked.
- **Alcohol use** (school days rho = -0.21, weekends -0.17), **absences** (-0.16) and **free time** (-0.13)
  have weak negative links with the grade.
- Smaller gaps of about one point: urban vs rural home, internet at home, and sex (girls 12.3, boys 11.4).
- Health, going out, relationships, age, paid classes, activities and family help show **no clear link**.
- 15 students have a final grade of 0, most likely because they missed the exam. Removing them changes one
  conclusion: students who get extra school support then score lower, probably because support goes to
  students who are already struggling.

![Final grade by the four most strongly linked choice questions](results/grade_by_top_factors.png)

These are associations from self-reported answers at two Portuguese schools in 2005–2006, not causes.

| File | Contents |
|---|---|
| [`results/factor_tests.csv`](results/factor_tests.csv) | Test, effect and p-values for every factor |
| [`results/factor_tests_without_zero_grades.csv`](results/factor_tests_without_zero_grades.csv) | Same tests without the grade-0 students |
| [`results/grade_distribution.png`](results/grade_distribution.png) | Distribution of final grades |
| [`results/correlation_heatmap.png`](results/correlation_heatmap.png) | Correlations between number and scale questions |

## Project structure

```
Omar_Badri/
├── app/
│   ├── main.py          # web routes: builder, fill page, results dashboard, JSON API
│   ├── models.py        # questions, forms and answer validation
│   ├── storage.py       # one folder per form: form.json + responses.csv, with file locking
│   ├── analysis.py      # statistics shared by the dashboard and the notebook
│   ├── importer.py      # turn a CSV file into a form with responses
│   ├── templates/       # HTML pages
│   └── static/          # CSS and JavaScript (charts use Chart.js from a CDN)
├── data/                # the public dataset
├── notebooks/           # the analysis notebook
├── results/             # figures and tables produced by the notebook
├── src/                 # scripts: download data, build the demo form, import a CSV
├── storage/forms/       # forms created in the app (only the demo form is committed)
└── tests/               # automated tests
```

## Notes

- **Privacy:** forms collect no names, emails or logins. Anyone with a results link can see that form's
  answers, so keep it private. Forms you create are ignored by git, so real answers are never committed.
- **Charts** on the dashboard load Chart.js from a CDN, so the dashboard needs an internet connection to draw
  them. The notebook does not.
