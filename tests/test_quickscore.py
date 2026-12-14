"""Eq 90: the daily Quick score (engine/pipeline/quickscore.py and its use in the nightly run). Synthetic, clearly
fake test data only."""
import math

import numpy as np
import pandas as pd
import pytest

from engine import config
from engine.pipeline import models as M
from engine.pipeline import panel as P
from engine.pipeline import quick as QK
from engine.pipeline import quickscore as QS


def short_model(live1, live3, t1=2.0, t3=4.0, n=150):
    return {"live_date": "2026-12-11", "horizons": {
        "1": {"ic": {"n": n, "t_nw": t1}, "live": live1},
        "3": {"ic": {"n": n, "t_nw": t3}, "live": live3},
        "5": {"ic": {"n": 0, "t_nw": None}, "live": {k: 0.0 for k in live1}},
    }}


def test_percentile_ranks_share_ties_and_centre_on_one_half():
    p = QS.pct_rank({"a": 1.0, "b": 2.0, "c": 2.0, "d": 3.0, "e": float("nan")})
    assert p == {"a": 0.125, "b": 0.5, "c": 0.5, "d": 0.875}


def test_weights_follow_out_of_sample_reliability():
    ids = [f"X{i}" for i in range(20)]
    live = {i: k / 100 for k, i in enumerate(ids)}
    sm = short_model(live, live, t1=-1.0, t3=3.3)
    w = QS.horizon_weights(sm)
    assert w == {"1": 0.0, "3": 3.3, "5": 0.0}                   # negative t, no test and no spread all get 0
    flat = short_model({i: 0.0 for i in ids}, {i: 0.0 for i in ids})
    assert QS.horizon_weights(flat) == {"1": 0.0, "3": 0.0, "5": 0.0}
    assert QS.compute(flat, {}, ids)["scores"] == {}               # no reliable horizon: no score at all


def test_score_blends_horizons_by_weight_and_explains_itself():
    ids = [f"X{i}" for i in range(40)]
    live1 = {i: -k for k, i in enumerate(ids)}                     # next-day model: the reverse order
    live3 = {i: k for k, i in enumerate(ids)}                      # 3-day model: X39 best
    sm = short_model(live1, live3, t1=1.0, t3=4.0)                 # the 3-day model proved 4x as reliable
    z = {i: [k / 39 - 0.5] for k, i in enumerate(ids)}             # its one signal ranks the same way
    raw = {i: [-math.log(1 - k / 200)] for k, i in enumerate(ids)} # rev_1w: X39 fell most last week
    inputs = {"3": {"selected": ["rev_1w"], "live_z": z, "live_raw": raw, "signs": {"rev_1w": 1.0}}}
    q = QS.compute(sm, inputs, ids)
    s = q["scores"]
    assert s["X39"]["score"] > s["X20"]["score"] > s["X0"]["score"]
    assert s["X39"]["by_h"] == {"1": 1, "3": 99}
    assert all(0 <= v["score"] <= 100 for v in s.values())
    d = s["X39"]["drivers"][0]
    assert d["f"] == "rev_1w" and d["up"] and d["text"] == "moved -19.5% over the last week"
    assert s["X0"]["drivers"] == [] or not s["X0"]["drivers"][0]["up"]


def test_describe_turns_signals_into_plain_words():
    assert QS.describe("rev_1d", -math.log(1.031)) == "moved +3.1% on the last trading day"
    assert QS.describe("high_52w", 0.92) == "8.0% below its 52-week high"
    assert QS.describe("abn_volume", math.log(1.8)) == "trading volume 1.8x its usual level this week"
    assert QS.describe("results_soon", 1.0) == "results expected within 2 weeks"
    assert QS.describe("rev_1d", None) == "rev_1d"


def test_archive_change_and_history(tmp_path):
    for k, day in enumerate(["2026-12-09", "2026-12-10", "2026-12-11"]):
        QS.write_archive(tmp_path, "US", day, {"A": {"score": 50 + 10 * k}, "B": {"score": 40}},
                         {"1": {"A": 0.001, "B": float("nan")}})
    assert QS.archived_days(tmp_path, "US") == ["2026-12-09", "2026-12-10", "2026-12-11"]
    assert QS.read_archive(tmp_path, "US", "2026-12-10")["A"] == [60, {"1": 0.001}]
    ch = QS.change_and_history(tmp_path, "US", "2026-12-14", {"A": {"score": 85}, "C": {"score": 10}})
    assert ch["A"]["change"] == 15 and [h[1] for h in ch["A"]["history"]] == [50, 60, 70, 85]
    assert ch["C"]["change"] is None and ch["C"]["history"] == [["2026-12-14", 10]]
    # a rerun for the same day replaces that day's file and does not count it as "yesterday"
    ch2 = QS.change_and_history(tmp_path, "US", "2026-12-11", {"A": {"score": 75}})
    assert ch2["A"]["change"] == 15 and ch2["A"]["history"][-1] == ["2026-12-11", 75]


def test_live_record_measures_the_top_tenth_against_the_average(tmp_path):
    days = pd.bdate_range("2026-11-02", periods=30)
    closes, scores = {}, {}
    for k in range(50):
        drift = 0.002 if k >= 45 else 0.0                          # the top-scored five rise 0.2% a day more
        closes[f"S{k}"] = pd.Series(100 * np.exp(drift * np.arange(30)), index=days)
        scores[f"S{k}"] = {"score": k * 2}
    for d in days[:10]:
        QS.write_archive(tmp_path, "HK", str(d.date()), scores)
    rec = QS.live_record(tmp_path, "HK", closes, {f"S{k}": 0.001 for k in range(50)})
    h1 = rec["horizons"]["1"]
    assert rec["days_archived"] == 10 and h1["days"] == 10
    assert abs(h1["gross_mean"] - (0.002 - 0.0002)) < 1e-9          # top 5 beat the average of 50 by 0.18% a day
    assert abs(h1["net_mean"] - (h1["gross_mean"] - 0.001)) < 1e-12 and h1["gross_hit_rate"] == 1.0
    assert abs(rec["horizons"]["5"]["gross_mean"] - 5 * 0.0018) < 1e-9


def _reverting_bundle(i, rng, n=252 * 7):
    """A fake stock whose weekly moves partly reverse (a planted short-term reversal), so the models find a signal."""
    idx = pd.bdate_range("2019-01-01", periods=n)
    e = rng.normal(0, 0.015, n)
    r = e.copy()
    r[5:] -= 0.12 * np.convolve(e, np.ones(5), "full")[:n - 5]
    close = 40 * np.exp(np.cumsum(r))
    px = pd.DataFrame({"open": close, "high": close * 1.005, "low": close * 0.995, "close": close, "adjclose": close,
                       "volume": rng.integers(1e5, 1e6, n).astype(float), "dividend": 0.0}, index=idx)
    meta = {"id": f"US:R{i:03d}", "market": "US", "symbol": f"R{i:03d}", "name": f"TEST REVERTER {i}"}
    return {"meta": meta, "prices": px, "fund": pd.DataFrame(), "texts": [], "report_info": {}}


@pytest.fixture(scope="module")
def reverting_market():
    rng = np.random.default_rng(11)
    bundles = [_reverting_bundle(i, rng) for i in range(60)]
    idx = pd.Series(0.0, index=bundles[0]["prices"].index)
    sp = pd.concat([P.short_panel(b, idx) for b in bundles], ignore_index=True)
    costs = {b["meta"]["id"]: 0.001 for b in bundles}
    return bundles, M.run_short_market(sp, "US", costs), costs


def test_short_model_hands_over_signal_values_and_buyer_only_tests(reverting_market):
    _, sm, _ = reverting_market
    h = sm["horizons"]["3"]
    assert "rev_1w" in h["selected"] or "rev_1d" in h["selected"]
    assert len(h["live_z"]) == 60 and len(next(iter(h["live_z"].values()))) == len(h["selected"])
    assert set(h["signs"]) == set(h["selected"])
    td = h["top_decile"]
    assert td["periods"] > 20 and td["net_mean"] == pytest.approx(td["gross_mean"] - 0.001)


def test_nightly_quick_scores_attach_archive_and_export(reverting_market, tmp_path, monkeypatch):
    from engine import run as RUN
    bundles, sm, costs = reverting_market
    monkeypatch.setattr(config, "STORE", tmp_path)
    sm = {**sm, "horizons": {h: dict(v) for h, v in sm["horizons"].items()}}
    inputs = {h: {"selected": v.get("selected") or [], "live_z": v.pop("live_z", {}), "live_raw": v.pop("live_raw", {}),
                  "signs": v.pop("signs", {})} for h, v in sm["horizons"].items()}
    ok = [{"id": b["meta"]["id"], "market": "US", "symbol": b["meta"]["symbol"], "name": b["meta"]["name"],
           "price": float(b["prices"]["close"].iloc[-1]), "currency": "USD", "equations": {},
           "short_term": {"round_trip_cost": 0.001, "horizons": {"1": {"expected_net": 0.0, "sigma": 0.02}}}}
          for b in bundles]
    adj = {b["meta"]["id"]: b["prices"]["adjclose"] for b in bundles}
    out = RUN.quick_scores(ok, "US", sm, inputs, adj, costs)
    assert out["status"] == "ok" and out["n_scored"] == 60 and max(out["weights"].values()) > 0
    q = ok[0]["short_term"]["quick_score"]
    assert 0 <= q["score"] <= 100 and q["change"] is None and q["history"][-1][0] == sm["live_date"]
    assert ok[0]["equations"]["90"]["status"] == "used"
    assert QS.archived_days(tmp_path / "quick_scores", "US") == [sm["live_date"]]
    rows = QK.build(ok, {"US": {"short": {}, "quick_score": out}})
    assert {"q", "dq", "qh", "qd"} <= set(rows["rows"][0]) and rows["quick"]["US"]["status"] == "ok"
