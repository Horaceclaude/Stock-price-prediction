"""Refresh the "YouTube & news" page between nightly runs, with no model run and no AI: read the channels' and
newsrooms' public feeds, find the stocks they name, keep the archive, and write data/experts.json. Then read the official
company news again (SEC filings, HKEXnews announcements: data/filings.json), which the quick-trade score uses.

    python -m engine.news_update --store store --data store/site_data

It reuses the stocks, prices and ratings saved by the last nightly run (store/site_data/stocks/*.json); the
track record (which needs full price histories) is carried over from the last nightly run."""
from __future__ import annotations

import argparse
import json
import logging
from pathlib import Path

from .data import filings as FIL
from .data.http import Http
from .pipeline import experts as EXP

log = logging.getLogger("news_update")
KEEP = ("id", "symbol", "name", "market", "price", "currency", "market_cap", "is_etf", "scorecard", "scorecard_growth")


def load_results(data: Path) -> list[dict]:
    out = []
    for f in sorted((data / "stocks").glob("*.json")):
        try:
            r = json.loads(f.read_text())
        except ValueError:
            continue
        out.append({k: r.get(k) for k in KEEP})
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--store", default="store")
    ap.add_argument("--data", default="store/site_data")
    a = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    data, store = Path(a.data), Path(a.store)
    results = load_results(data)
    if not results:
        log.warning("no saved stock pages in %s: nothing to match the feeds against", data)
        return 0
    prev = {}
    if (data / "experts.json").exists():
        try:
            prev = json.loads((data / "experts.json").read_text())
        except ValueError:
            prev = {}
    http = Http()
    out = EXP.run(http, results, {}, {}, store)
    if not out.get("track_record") and prev.get("track_record"):
        out["track_record"] = prev["track_record"]           # computed nightly from full price histories
        out["track_record_from"] = prev.get("generated")
        EXP.add_consensus(out)                                # weigh tonight's calls with that record
    (data / "experts.json").write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":"), allow_nan=False))
    news = [c for c in out.get("channels", []) if c.get("source") == "news"]
    log.info("YouTube & news refreshed: %d of %d sources read, %d securities mentioned in the last %d days",
             sum(c["ok"] for c in out.get("channels", [])), len(out.get("channels", [])), len(out.get("securities", {})),
             out.get("recent_days", 30))
    log.info("newsrooms read: %d of %d", sum(c["ok"] for c in news), len(news))
    try:
        FIL.refresh(http, data)
    except Exception as exc:  # noqa: BLE001  (the news page is already saved; the last good list stays)
        log.warning("official company news not refreshed: %s", exc)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
