"""Quick trades ranking file: one compact row per security with the same short-term numbers as its own page."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

from engine.pipeline import quick


def _sec(i, e1, sigma1, lev=False):
    return {"id": f"US:T{i}", "symbol": f"T{i}", "name": f"Test {i}", "market": "US", "currency": "USD", "price": 10.0 + i,
            "scorecard": {"rating": "Hold"}, "is_etf": lev, "stale_days": 0,
            "etf": {"leveraged_inverse": lev, "leverage": 2 if lev else None, "covered_call": False},
            "short_term": {"round_trip_cost": 0.0004, "horizons": {
                "1": {"expected_net": e1, "prob_net_gain": 0.51, "sigma": sigma1, "var_95": 0.03, "includes_results": False},
                "5": {"expected_net": 2 * e1, "prob_net_gain": 0.52, "sigma": 2.2 * sigma1, "var_95": 0.06, "includes_results": True},
                "21": {"expected_net": 0.01, "sigma": 0.08}}}}


def test_rows_keep_the_short_term_numbers_and_skip_broken_ones():
    res = [_sec(1, 0.001, 0.02), _sec(2, -0.0005, 0.01, lev=True), _sec(3, float("nan"), 0.02),
           {"id": "US:X", "short_term": {}}]
    rows = quick.rows(res)
    ids = [r["id"] for r in rows]
    assert ids == ["US:T1", "US:T2"]            # no usable horizon -> left out
    a, b = rows
    assert a["h"]["1"] == [0.001, 0.51, 0.02, 0.03, 0] and a["h"]["5"][4] == 1
    assert "21" not in a["h"] and "3" not in a["h"]  # only the quick horizons that exist
    assert a["t"] == "S" and not a["li"] and a["lv"] is None and a["rc"] == 0.0004
    assert b["t"] == "ETF" and b["li"] and b["lv"] == 2


def test_accuracy_and_file_are_plain_json():
    markets = {"US": {"short": {"horizons": {"1": {"direction_hit_rate": 0.506, "calibration_slope": 0.33, "test_years": "2024-2026"},
                                             "21": {"direction_hit_rate": 0.55}}}},
               "HK": {}}
    d = quick.build([_sec(1, 0.001, 0.02)], markets, "2026-12-10T22:00+00:00")
    assert d["accuracy"]["US"]["1"] == {"direction": 0.506, "weight": 0.33, "years": "2024-2026"}
    assert "21" not in d["accuracy"]["US"] and d["accuracy"]["HK"] == {}
    assert set(d["horizons"]) == {"1", "3", "5"}
    json.dumps(d, allow_nan=False)               # no NaN can reach the website


def test_rebuild_from_published_folder(tmp_path):
    (tmp_path / "stocks").mkdir()
    (tmp_path / "markets").mkdir()
    (tmp_path / "stocks" / "US_T1.json").write_text(json.dumps(_sec(1, 0.001, 0.02)))
    (tmp_path / "markets" / "US.json").write_text(json.dumps({"short": {"horizons": {"1": {"direction_hit_rate": 0.5}}}}))
    (tmp_path / "meta.json").write_text(json.dumps({"generated_utc": "2026-12-10T22:00"}))
    d = quick.from_site_data(tmp_path)
    assert d["generated"] == "2026-12-10T22:00" and len(d["rows"]) == 1 and d["accuracy"]["US"]["1"]["direction"] == 0.5


@pytest.mark.skipif(shutil.which("node") is None, reason="node not installed")
def test_nothing_is_listed_as_a_big_rise_when_no_score_moved():
    """On a day without trading "Biggest rise in score today" showed AAPL, GOOGL, MSFT with no word that nothing had moved."""
    code = """global.window = global; const s = %s; require(s + "/lang.js"); window.METRICS = require(s + "/metrics.js"); window.LIVESCORE = require(s + "/livescore.js"); window.PAGECORE = require(s + "/pagecore.js"); window.SITE = {}; require(s + "/quick.js");
    const Q = window.QUICK, g = (id, now, cl) => ({ id, g3: { g: now, raw: now, ev: { net: 0 }, lv: cl === undefined ? undefined : { cl, hi: [[600, now]] } } });
    const still = [g("a", 40), g("b", 70), g("c", 55)], day = [g("a", 40, 60), g("b", 70), g("c", 55, 50), g("d", 65, 50)];
    console.log(JSON.stringify([["up", still], ["down", still], ["up", day], ["down", day], ["score", still]].map(([k, r]) => [Q.inOrder(r, k).map((x) => x.id).join(""), Q.quiet(r, k)])));"""
    r = subprocess.run(["node", "-e", code % json.dumps(str(Path(__file__).resolve().parents[1] / "site"))], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr[-600:]
    up0, down0, up, down, score = json.loads(r.stdout)
    assert up0[0] == down0[0] == score[0] == "bca" and up[0] == "dcba" and down[0].startswith("ab")
    assert "No score in this list has gone up" in up0[1] and "No score in this list has gone down" in down0[1] and up[1] == down[1] == score[1] == ""
