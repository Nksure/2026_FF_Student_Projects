"""Download the UCI Student Performance dataset into data/.

Source: P. Cortez and A. Silva, "Using Data Mining to Predict Secondary School
Student Performance", 2008. UCI Machine Learning Repository,
https://doi.org/10.24432/C5TG7T. Licence: CC BY 4.0.

The CSV is already committed in data/, so you only need this script to fetch
it again. Run from the Omar_Badri folder:
    python src/download_data.py
"""

from __future__ import annotations

import io
import urllib.request
import zipfile
from pathlib import Path

URL = "https://archive.ics.uci.edu/static/public/320/student+performance.zip"
WANTED = "student-por.csv"  # Portuguese language course, 649 students
DATA_DIR = Path(__file__).resolve().parent.parent / "data"


def _find_csv(archive: zipfile.ZipFile) -> bytes | None:
    """The UCI download is a zip that contains another zip with the CSV files."""
    for name in archive.namelist():
        if Path(name).name == WANTED:
            return archive.read(name)
        if name.endswith(".zip"):
            found = _find_csv(zipfile.ZipFile(io.BytesIO(archive.read(name))))
            if found:
                return found
    return None


def main() -> None:
    DATA_DIR.mkdir(exist_ok=True)
    print(f"Downloading {URL} ...")
    with urllib.request.urlopen(URL, timeout=60) as response:
        payload = response.read()
    content = _find_csv(zipfile.ZipFile(io.BytesIO(payload)))
    if content is None:
        raise SystemExit(f"{WANTED} was not found in the download.")
    target = DATA_DIR / WANTED
    target.write_bytes(content)
    print(f"Saved {target} ({len(content):,} bytes)")


if __name__ == "__main__":
    main()
