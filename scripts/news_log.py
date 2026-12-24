"""The daily record of the news numbers, so that the weights of the news formula can be tested once a year of real days exists.

    python scripts/news_log.py build/data store        (last step of the full update)

Adds one line per stock and fund and trading day to <store>/news_log/<year-month>.csv.gz: the day of the price, the numbers of the formula
(site/newsmath.js), the news points, the whole score and the closing price. A line that is there is never changed: what the site said that
day stays. Standard library only."""
import csv
import gzip
import io
import json
import sys
from pathlib import Path

NUMBERS = ["v", "last", "month", "p", "n", "of", "up", "down", "raised", "cut", "k", "e", "b", "r", "m"]
COLUMNS = ["day", "id", "at", *NUMBERS, "news", "score", "label", "close"]


def add(grades: dict, store: Path) -> int:
    """the lines of today's scores that aren't there yet; returns how many were added"""
    months = {}
    for sid, g in sorted((grades.get("rows") or {}).items()):
        q = (g.get("nw") or {}).get("eq") or {}
        # "at" is empty when no news list could be read: then P, N and V are unknown, not zero
        row = [g["d"], sid, q.get("at", ""), *(q.get(k, "" if k in ("v", "last", "month") or (k in ("p", "n", "of") and not q.get("at")) else 0) for k in NUMBERS),
               g["pts"]["news"], g["g"], g["v"], g["plan"].get("c") or g["plan"]["e"]]
        months.setdefault(g["d"][:7], []).append(row)
    added = 0
    for month, rows in months.items():
        path = store / "news_log" / f"{month}.csv.gz"
        old = gzip.decompress(path.read_bytes()).decode() if path.exists() else ",".join(COLUMNS) + "\n"
        have = {(r[0], r[1]) for r in csv.reader(io.StringIO(old))}
        new = [r for r in rows if (r[0], r[1]) not in have]
        if not new:
            continue
        out = io.StringIO()
        csv.writer(out, lineterminator="\n").writerows(new)
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_bytes(gzip.compress((old + out.getvalue()).encode(), mtime=0))
        tmp.replace(path)
        added += len(new)
    return added


if __name__ == "__main__":
    data, store = Path(sys.argv[1]), Path(sys.argv[2])
    print("daily record of the news numbers:", add(json.loads((data / "quick_grades.json").read_text()), store), "new lines")
