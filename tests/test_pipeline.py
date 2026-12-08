"""Offline integration test: synthetic stocks (clearly fake test fixtures) run through panel -> models ->
analysis -> scorecard, to catch wiring bugs without any network access."""
import numpy as np
import pandas as pd
import pytest

from engine.pipeline import analyze as A
from engine.pipeline import models as M
from engine.pipeline import panel as P
from engine.pipeline import score as SC


def fake_bundle(i: int, market: str, rng) -> dict:
    n = 252 * 12
    idx = pd.bdate_range("2014-01-01", periods=n)
    r = rng.normal(0.0004, 0.018, n)
    close = 50 * np.exp(np.cumsum(r))
    o = close * np.exp(rng.normal(0, 0.004, n))
    h = np.maximum(o, close) * np.exp(np.abs(rng.normal(0, 0.006, n)))
    lo = np.minimum(o, close) * np.exp(-np.abs(rng.normal(0, 0.006, n)))
    px = pd.DataFrame({"open": o, "high": h, "low": lo, "close": close, "adjclose": close,
                       "volume": rng.integers(1e5, 1e6, n).astype(float), "dividend": 0.0}, index=idx)
    rows = []
    for k, y in enumerate(range(2014, 2026)):
        rev = 1e9 * (1.05 ** k) * (1 + 0.1 * i / 60)
        rows.append({"period_end": pd.Timestamp(f"{y}-12-31"), "ptype": "FY", "months": "12M",
                     "available": pd.Timestamp(f"{y + 1}-03-15"), "currency": "USD", "source": "test",
                     "revenue": rev, "cogs": 0.6 * rev, "gross_profit": 0.4 * rev, "sga": 0.1 * rev,
                     "operating_income": 0.15 * rev, "interest_expense": 0.01 * rev, "pretax_income": 0.14 * rev,
                     "income_tax": 0.03 * rev, "net_income": 0.11 * rev, "eps_diluted": 0.11 * rev / 1e8,
                     "eps_basic": 0.11 * rev / 1e8, "da": 0.04 * rev, "cfo": 0.13 * rev, "capex": 0.05 * rev,
                     "dividends_paid": 0.03 * rev, "buybacks": 0.0, "total_assets": 2 * rev, "current_assets": 0.6 * rev,
                     "current_liabilities": 0.4 * rev, "total_liabilities": 1.1 * rev, "equity": 0.9 * rev,
                     "retained_earnings": 0.5 * rev, "cash": 0.2 * rev, "receivables": 0.15 * rev, "ppe": 0.8 * rev,
                     "total_debt": 0.5 * rev, "shares_outstanding": 1e8})
        for half in (6,):
            rows.append({**rows[-1], "period_end": pd.Timestamp(f"{y}-0{half}-30"), "ptype": "I", "months": "6M",
                         "available": pd.Timestamp(f"{y}-08-20"), "eps_diluted": 0.05 * rev / 1e8 * rng.uniform(0.9, 1.1)})
    fund = pd.DataFrame(rows)
    meta = {"id": f"{market}:T{i:03d}", "market": market, "symbol": f"T{i:03d}", "yahoo": f"T{i:03d}",
            "name": f"TEST CO {i}", "board_lot": 100 if market == "HK" else 1, "price_currency": "USD",
            "trading_currency": "USD", "hk_code": i, "cik": None, "stale_days": 0}
    texts = [{"date": pd.Timestamp("2025-03-10"), "kind": "final", "tone": 0.1, "n_words": 5000, "similarity": 0.9,
              "lexicon": "test"}]
    return {"meta": meta, "prices": px, "fund": fund, "texts": texts, "report_info": {}}


@pytest.fixture(scope="module")
def world():
    rng = np.random.default_rng(3)
    bundles = [fake_bundle(i, "US", rng) for i in range(60)]
    idx = pd.Series(rng.normal(0.0003, 0.01, len(bundles[0]["prices"])), index=bundles[0]["prices"].index)
    rf = pd.Series(0.03, index=pd.date_range("2010-01-31", "2030-12-31", freq="ME"))
    panel = pd.concat([P.stock_panel(b, idx, rf, None, None, None) for b in bundles], ignore_index=True)
    return bundles, idx, panel


def test_panel_has_features_and_targets(world):
    _, _, panel = world
    assert set(P.FEATURES) <= set(panel.columns)
    latest = panel[panel["date"] == panel["date"].max()]
    assert latest["bm"].notna().mean() > 0.9 and latest["fv_gap"].notna().mean() > 0.9
    assert panel["fwd_12m"].notna().sum() > 1000


def test_market_model_runs_walk_forward(world):
    _, _, panel = world
    mm = M.run_market(panel, "US", 0.05)
    assert mm["status"] == "ok"
    assert "evaluation" in mm and "band_80" in mm["evaluation"]
    assert len(mm["live"]) == 60


def test_stock_analysis_and_scorecard(world):
    bundles, idx, panel = world
    mm = M.run_market(panel, "US", 0.05)
    ctx = {"rf": 0.04, "erp": 0.05, "crp": {"United States": 0.0}, "home_country": "United States", "home_crp": 0.0,
           "index_ret": idx, "index_name": "test index", "factors": None, "factor_freq": 252, "factor_cols": [],
           "factor_premia": {}, "factor_source": "", "roe_star": {"_market": 0.1}, "hvz": {"ok": False},
           "peer_multiples": {"_market": {"pe": 15.0, "ev_ebitda": 10.0, "pb": 2.0}}, "median_fv_gap": 0.0,
           "fx": 1.0, "hvz_fx": 1.0, "iv": None, "insider_npr": 0.2, "short_ratio": 0.4, "short_note": "test",
           "market_model": mm}
    res = A.analyze(bundles[0], ctx)
    assert res["forecast"]["price_quantiles"]["0.1"] < res["price"] * 1.5
    assert 0 <= res["forecast"]["prob_price_up"] <= 1
    assert len(res["equations"]) >= 60
    sc = SC.scorecard(res, mm)
    assert 0 <= sc["score"] <= 100 and sc["rating"] in ("Strong Buy", "Buy", "Hold", "Reduce", "Avoid")
    assert sum(s["max"] for s in sc["sections"]) == 100


def test_short_horizon_models_and_portfolios(world):
    from engine.pipeline import allocate
    bundles, idx, panel = world
    sp = pd.concat([P.short_panel(b, idx) for b in bundles], ignore_index=True)
    assert sp["is_live"].sum() == 60
    sm = M.run_short_market(sp, "US", {b["meta"]["id"]: 0.001 for b in bundles})
    assert set(sm["horizons"]) == {"1", "3", "5", "21"}
    for h in sm["horizons"].values():
        assert 0 <= h["calibration_slope"] <= 1 and len(h["live"]) == 60
    mm = M.run_market(panel, "US", 0.05)
    ctx = {"rf": 0.04, "erp": 0.05, "crp": {"United States": 0.0}, "home_country": "United States", "home_crp": 0.0,
           "index_ret": idx, "index_name": "test index", "factors": None, "factor_freq": 252, "factor_cols": [],
           "factor_premia": {}, "factor_source": "", "roe_star": {"_market": 0.1}, "hvz": {"ok": False},
           "peer_multiples": {"_market": {"pe": 15.0, "ev_ebitda": 10.0, "pb": 2.0}}, "median_fv_gap": 0.0,
           "fx": 1.0, "hvz_fx": 1.0, "iv": None, "insider_npr": None, "short_ratio": None, "short_note": "",
           "market_model": mm, "short_model": sm}
    results = []
    for b in bundles[:12]:
        b["meta"]["sector"] = ["Financials", "Industrials", "Utilities"][int(b["meta"]["symbol"][1:]) % 3]
        r = A.analyze(b, ctx)
        r["scorecard"] = SC.scorecard(r, mm)
        r["scorecard"]["rating"] = "Buy"  # let every test stock be eligible
        r["sizing_inputs"]["adv_value"] = 1e9
        results.append(r)
    st = results[0]["short_term"]["horizons"]
    assert set(st) == {"1", "3", "5", "21"}
    # short-horizon spread grows with the horizon, roughly like sqrt(days)
    assert st["1"]["sigma"] < st["5"]["sigma"] < st["21"]["sigma"]
    assert results[0]["sizing_by_horizon"]["252"]["mu_excess"] < results[0]["forecast"]["expected_total_return"]
    pf = allocate.build(results, {b["meta"]["id"]: b["prices"]["adjclose"] for b in bundles}, "US")
    for h, hv in pf["horizons"].items():
        for prof, p in hv["profiles"].items():
            assert abs(p["invested"] + p["cash"] - 1) < 1e-9
            assert all(x["weight"] <= 0.15 + 1e-6 for x in p["positions"])
            for sec, w in p["sectors"].items():
                assert w <= 0.35 + 1e-6
