"""Research data for the quick-trade score, not the website: every US company's official news filings (8-K with item
codes, 6-K, quarterly and annual reports, offerings, late-filing notices) from the SEC filing lists the nightly run saved.
Nothing is downloaded: only lists already in the cache are read.

    python scripts/research/export_filings.py --cache cache --out DIR/filings
"""
from __future__ import annotations

import argparse
import json
import pickle
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from engine.data.http import Http                         # noqa: E402

FORMS = ("8-K", "6-K", "10-Q", "10-K", "20-F", "40-F", "424B", "S-3", "S-1", "F-3", "SC TO", "SC 13D", "SCHEDULE 13D", "DEFM14A",
         "NT 10", "425", "15-12", "25-NSE")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cache", default="cache")
    ap.add_argument("--out", default="filings")
    a = ap.parse_args()
    http = Http(Path(a.cache))
    out, missing = {}, []
    for f in sorted((Path(a.cache) / "bundles").glob("*.pkl")):
        try:
            with open(f, "rb") as fh:
                m = pickle.load(fh)["meta"]
        except Exception:
            continue
        if m.get("market") != "US" or not m.get("cik") or m.get("is_etf"):
            continue
        url = f"https://data.sec.gov/submissions/CIK{int(m['cik']):010d}.json"
        p = http._key(url, None)
        if not p.exists():
            missing.append(m["id"])
            continue
        j = http.get_json(url, max_age=None)
        r = ((j or {}).get("filings") or {}).get("recent") or {}
        rows = [[d, (t or "")[11:16], fm, it or ""] for d, t, fm, it in
                zip(r.get("filingDate", []), r.get("acceptanceDateTime", []), r.get("form", []), r.get("items", []))
                if any(str(fm).startswith(x) for x in FORMS)]
        out[m["id"]] = {"first": min(r.get("filingDate") or [""]), "sic": m.get("sic_description"), "rows": rows}
    Path(a.out).mkdir(parents=True, exist_ok=True)
    (Path(a.out) / "us_filings.json").write_text(json.dumps(out, separators=(",", ":")))
    print(len(out), "companies,", sum(len(x["rows"]) for x in out.values()), "filings; no saved list for", len(missing), missing[:20])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
