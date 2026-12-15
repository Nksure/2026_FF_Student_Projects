"""Import any CSV file as a new form, then print its two links.

Run from the Omar_Badri folder:
    python src/import_csv.py path/to/file.csv --title "My data"

The question type of each column is guessed (see app/importer.py).
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.importer import import_csv  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("csv", type=Path, help="CSV file to import")
    parser.add_argument("--title", required=True, help="Form title")
    parser.add_argument("--sep", default=None, help="Column separator (guessed if not given)")
    parser.add_argument("--source", default="", help="Where the data came from, shown on the results page")
    parser.add_argument("--base-url", default="http://127.0.0.1:8000", help="Address the app runs at")
    args = parser.parse_args()

    form = import_csv(args.csv, args.title, sep=args.sep, source=args.source)
    base = args.base_url.rstrip("/")
    print(f"Imported {args.csv} as form '{form.title}' with {len(form.questions)} questions.")
    for q in form.questions:
        print(f"  {q.id:>4}  {q.type:<6}  {q.text}")
    print(f"\nFill link:    {base}/f/{form.fill_token}")
    print(f"Results link: {base}/r/{form.results_token}")


if __name__ == "__main__":
    main()
