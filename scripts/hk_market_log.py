"""The archive of the whole Hong Kong market: one line per listed share and fund and trading day, from the exchange's daily file.

    python scripts/hk_market_log.py cache store        (last step of the full update)

The full update reads the exchange's file (about 20 MB a day) to check its own 560 prices and keeps the parsed table in
<cache>/hk_quotes/<yyyymmdd>.json.gz (engine/data/hkex.py). This adds every day found there that isn't archived yet to
<store>/hk_market/<year-month>.csv.gz, so nothing is downloaded for it. A day that is there is never changed, and a month without a
new day is not written again. Later tests can use it without survivorship bias: a share that is taken off the exchange stays in it.
An empty field is not known: no trade that day (high, low, volume, turnover), or a day read before Dec 24, 2026 (name, turnover).
suspended is 1 for a share that was not allowed to trade. Standard library only."""
import csv
import gzip
import io
import json
import re
import sys
from pathlib import Path

FIELDS = {"name": "n", "currency": "ccy", "prev": "p", "open": "o", "high": "h", "low": "l", "close": "c", "volume": "v", "turnover": "t", "suspended": "x"}
COLUMNS = ["date", "code", *FIELDS]
short = lambda x: "" if x is None else int(x) if isinstance(x, float) and x.is_integer() else x      # noqa: E731


def add(cache: Path, store: Path) -> dict[str, int]:
    """the days of the cache that aren't archived yet; returns {day: lines added}"""
    months: dict[str, dict[str, Path]] = {}
    for f in sorted((cache / "hk_quotes").glob("*.json.gz")):
        if m := re.fullmatch(r"(\d{4})(\d\d)(\d\d)\.json\.gz", f.name):
            months.setdefault(f"{m[1]}-{m[2]}", {})["-".join(m.groups())] = f
    added = {}
    for month, days in months.items():
        path = store / "hk_market" / f"{month}.csv.gz"
        old = gzip.decompress(path.read_bytes()).decode() if path.exists() else ",".join(COLUMNS) + "\n"
        have, out = {line[:10] for line in old.splitlines()[1:]}, io.StringIO()
        for day in sorted(set(days) - have):
            try:
                q = json.loads(gzip.decompress(days[day].read_bytes()))
            except (OSError, EOFError, ValueError) as exc:                  # one broken file must not cost the other days
                print(f"{day} could not be read: {exc}")
                continue
            rows = [[day, code, *(short(r.get(k)) for k in FIELDS.values())] for code, r in sorted(q.items(), key=lambda x: int(x[0]))]
            csv.writer(out, lineterminator="\n").writerows(rows)
            added[day] = len(rows)
        if out.tell():
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = path.with_suffix(".tmp")
            tmp.write_bytes(gzip.compress((old + out.getvalue()).encode(), mtime=0))
            tmp.replace(path)
    return added


if __name__ == "__main__":
    print("archive of the Hong Kong market, lines added:", add(Path(sys.argv[1]), Path(sys.argv[2])) or "none")
