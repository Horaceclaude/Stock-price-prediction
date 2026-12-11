"""The daytime YouTube & news refresh: reuses the last nightly stock pages, keeps the nightly track record, and the
two jobs that write the archive never lose each other's rows."""
import gzip
import json
import subprocess
import sys
from pathlib import Path

import pandas as pd

from engine import news_update as NU


def _site(tmp: Path) -> Path:
    data = tmp / "site_data"
    (data / "stocks").mkdir(parents=True)
    (data / "stocks" / "US_NVDA.json").write_text(json.dumps({
        "id": "US:NVDA", "symbol": "NVDA", "name": "NVIDIA", "market": "US", "price": 180.0, "currency": "USD",
        "market_cap": 4.4e12, "is_etf": False, "scorecard": {"rating": "Hold", "score": 50}, "history": [1, 2, 3]}))
    (data / "stocks" / "broken.json").write_text("{not json")
    (data / "experts.json").write_text(json.dumps({"generated": "2026-12-11T01:55+00:00",
                                                   "track_record": {"All YouTube channels": {"n": 12}}}))
    return data


def test_refresh_reuses_stock_pages_and_keeps_the_nightly_track_record(tmp_path, monkeypatch):
    data = _site(tmp_path)
    seen = {}

    def fake_run(http, results, adj, idx, store):
        seen["results"] = results
        return {"generated": "2026-12-11T11:41+00:00", "channels": [{"name": "MarketWatch", "source": "news", "ok": True}],
                "securities": {"US:NVDA": {}}, "track_record": {}, "recent_days": 30}

    monkeypatch.setattr(NU.EXP, "run", fake_run)
    assert NU.main(["--store", str(tmp_path), "--data", str(data)]) == 0
    assert seen["results"] == [{"id": "US:NVDA", "symbol": "NVDA", "name": "NVIDIA", "market": "US", "price": 180.0,
                                "currency": "USD", "market_cap": 4.4e12, "is_etf": False,
                                "scorecard": {"rating": "Hold", "score": 50}, "scorecard_growth": None}]
    out = json.loads((data / "experts.json").read_text())
    assert out["generated"] == "2026-12-11T11:41+00:00"
    assert out["track_record"] == {"All YouTube channels": {"n": 12}}          # needs full price histories: nightly only
    assert out["track_record_from"] == "2026-12-11T01:55+00:00"


def test_archives_are_united_without_losing_rows(tmp_path):
    cols = ["video_id", "id", "published", "tone"]
    ours = tmp_path / "ours.csv.gz"
    theirs = tmp_path / "theirs.csv.gz"
    pd.DataFrame([["v1", "US:NVDA", "2026-12-10", "positive"], ["v2", "US:AVGO", "2026-12-11", "negative"]],
                 columns=cols).to_csv(ours, index=False, compression="gzip")
    pd.DataFrame([["v1", "US:NVDA", "2026-12-10", "neutral"], ["n3", "US:MU", "2026-12-11", "positive"]],
                 columns=cols).to_csv(theirs, index=False, compression="gzip")
    script = Path(__file__).resolve().parents[1] / "scripts" / "merge_mentions.py"
    subprocess.run([sys.executable, str(script), str(ours), str(theirs)], check=True, capture_output=True)
    m = pd.read_csv(ours)
    assert sorted(zip(m.video_id, m.id)) == [("n3", "US:MU"), ("v1", "US:NVDA"), ("v2", "US:AVGO")]
    assert m.set_index("video_id").loc["v1", "tone"] == "positive"              # on a clash the job's own reading wins
    with gzip.open(ours) as f:
        assert f.read(10)                                                         # still gzip-compressed
