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
    # the page says where the closing price comes from
    assert res["price_source"] == "Yahoo Finance" and A.analyze({**bundles[0], "meta": {**bundles[0]["meta"], "price_source": "x"}}, ctx)["price_source"] == "x"
    assert res["forecast"]["price_quantiles"]["0.1"] < res["price"] * 1.5
    # the website's "When to sell" accuracy check gets the out-of-sample variance forecasts and the days they are for
    oos = res["short_term"]["sim"]["oos"]             # 12 years of prices: the out-of-sample test always runs
    days = [int((d - pd.Timestamp("1970-01-01")).days) for d in bundles[0]["prices"].index]
    assert len(oos["t"]) == len(oos["v"]) == A.VOL_TEST_DAYS // 2 and set(oos["t"]) <= set(days) and oos["t"] == sorted(oos["t"])
    assert oos["t"][-1] == days[-1] and all(v > 0 for v in oos["v"])
    assert 0 <= res["forecast"]["prob_price_up"] <= 1
    assert len(res["equations"]) >= 60
    # DuPont: the three parts multiply to the ROE that the whole site uses (averages of two year-ends), not to a second one
    d9 = res["equations"]["9"]["detail"]
    assert d9["dupont_average_assets"] and d9["dupont_average_equity"] and d9["dupont_roe"] == pytest.approx(d9["roe_avg_equity"])
    assert d9["dupont_net_margin"] * d9["dupont_asset_turnover"] * d9["dupont_equity_multiplier"] == pytest.approx(d9["roe_avg_equity"])
    sc = SC.scorecard(res, mm)
    assert 0 <= sc["score"] <= 100 and sc["rating"] in ("Strong Buy", "Buy", "Hold", "Reduce", "Avoid")
    assert sum(s["max"] for s in sc["sections"]) == 100
    # two value methods: the growth-friendly one exists whenever the cautious one does, and only moves the value points
    if res.get("fair_value"):
        fg = res["fair_value_growth"]
        assert fg["method"] == "growth" and (fg["value"] is None or fg["value"] > 0)
        sg = SC.scorecard(res, mm, "fair_value_growth")
        assert abs(sg["score"] - sc["score"]) <= 10.0 + 1e-9
        assert [s["score"] for s in sg["sections"][1:]] == [s["score"] for s in sc["sections"][1:]]
    # the discount rate never falls below risk-free + 2%, whatever the debt
    assert res["equations"]["5"]["value"] is None or res["equations"]["5"]["value"] >= 0.04 + A.MIN_WACC_SPREAD - 1e-12
    # an insurer: the bankruptcy (Altman Z) and manipulation (Beneish) formulas never apply, even with full data
    ins = dict(bundles[0], meta=dict(bundles[0]["meta"], name="TEST LIFE INSURANCE CO"))
    r2 = A.analyze(ins, ctx)
    assert r2["financial"] and r2["equations"]["12"]["status"] == "not applicable"
    assert r2["equations"]["13"]["status"] == "not applicable"
    assert not any("Altman" in f or "Beneish" in f for f in SC.scorecard(r2, mm)["red_flags"])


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
    assert set(st) == {"1", "3", "5", "10", "21"}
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
    # ETFs: a separate universe; leveraged / inverse funds never suggested
    etfs = []
    for k, b in enumerate(bundles[12:16]):
        eb = dict(b, fund=pd.DataFrame(), texts=[])
        eb["meta"] = dict(b["meta"], is_etf=True, etf_category="US large companies (S&P 500)" if k < 3 else "S&P 500, 3x daily",
                          leverage=1.0 if k < 3 else 3.0, leveraged_inverse=k >= 3, sector="ETF")
        r = A.analyze(eb, ctx)
        r["scorecard"] = SC.scorecard(r, mm)
        r["scorecard"]["rating"] = "Buy"
        r["sizing_inputs"]["adv_value"] = 1e9
        etfs.append(r)
    pf = allocate.build(results + etfs, {b["meta"]["id"]: b["prices"]["adjclose"] for b in bundles}, "US")
    assert set(pf["universes"]) == {"stocks", "etfs", "both"}
    leveraged = {r["id"] for r in etfs if r["etf"]["leveraged_inverse"]}
    for u, uv in pf["universes"].items():
        for h, hv in uv["horizons"].items():
            for prof, p in hv["profiles"].items():
                for q in (p, p.get("forced") or {}):
                    ids = {x["id"] for x in q.get("positions", [])}
                    assert not ids & leveraged
                    if u == "stocks":
                        assert not any(x["is_etf"] for x in q.get("positions", []))
                    if u == "etfs":
                        assert all(x["is_etf"] for x in q.get("positions", []))
                    for x in q.get("positions", []):
                        assert x["weight"] <= x["cap"] + 1e-6


def test_etf_analysis_and_leverage_outputs(world):
    bundles, idx, panel = world
    mm = M.run_market(panel, "US", 0.05)
    ctx = {"rf": 0.04, "erp": 0.05, "crp": {"United States": 0.0}, "home_country": "United States", "home_crp": 0.0,
           "index_ret": idx, "index_name": "test index", "factors": None, "factor_freq": 252, "factor_cols": [],
           "factor_premia": {}, "factor_source": "", "roe_star": {"_market": 0.1}, "hvz": {"ok": False},
           "peer_multiples": {"_market": {}}, "median_fv_gap": 0.0, "fx": 1.0, "hvz_fx": 1.0, "iv": None,
           "insider_npr": None, "short_ratio": None, "short_note": "", "market_model": mm}
    b = dict(bundles[20], fund=pd.DataFrame(), texts=[])
    b["meta"] = dict(b["meta"], is_etf=True, etf_category="Nasdaq-100, 3x daily", leverage=3.0, leveraged_inverse=True)
    res = A.analyze(b, ctx)
    eq = res["equations"]
    for n in A.REPORT_EQS + (49, 50, 51, 75, 76, 77):
        assert eq[str(n)]["status"] == "not applicable", n
    assert eq["80"]["status"] == "used" and 0 < eq["80"]["value"] < 1   # daily-reset drag
    assert eq["78"]["status"] == "used" and eq["79"]["status"] == "used"
    sc = SC.scorecard(res, mm)
    assert [s["section"] for s in sc["sections"]] == [s[0] for s in SC.ETF_RUBRIC]
    assert sc["rating"] in ("Hold", "Reduce", "Avoid") and any("Leveraged" in f for f in sc["red_flags"])
    st = res["short_term"]
    assert len(st["lev_grid"]) == len(st["horizons"]["5"]["lev"]["end"])
    for h in ("1", "3", "5", "21"):
        lev = st["horizons"][h]["lev"]
        assert np.all(np.diff(lev["end"]) >= 0) and np.all(np.diff(lev["low"]) >= 0)
        assert all(lo <= 1e-12 for lo in lev["low"])               # a path's low is never above the start
        assert lev["low"][0] <= lev["end"][0] + 1e-9
    rc = st["range_check"]["1"]
    assert rc["ok"] and rc["method"] == "out-of-sample combined model" and 0.6 < rc["inside_rate"] < 0.95
    assert abs(sum(st["vol_weights"].values()) - 1) < 1e-9


def test_margin_call_math():
    from engine.pipeline.shortterm import barrier_probability, margin_call_level
    assert margin_call_level(1.0, 0.25) == 0.0
    assert margin_call_level(2.0, 0.25) == pytest.approx(2 / 3)      # a 33% fall triggers the call at 2x
    assert margin_call_level(3.0, 0.25) == pytest.approx(8 / 9)
    # reflection principle vs a fine-grained simulated Brownian motion
    rng = np.random.default_rng(0)
    mu, sig, T, b = 0.0002, 0.02, 21, np.log(0.9)
    steps = 50 * T
    x = np.cumsum(rng.normal(mu / 50, sig / np.sqrt(50), (20000, steps)), axis=1)
    p_sim = float(np.mean(x.min(axis=1) <= b))
    assert barrier_probability(b, mu, sig, T) == pytest.approx(p_sim, abs=0.012)
    assert barrier_probability(0.01, mu, sig, T) == 1.0


def test_a_typo_date_in_a_filing_does_not_drop_the_stock(world):
    """A Form 4 with trade date 0025-07-31 (seen in real SEC data) used to stop the whole stock's panel."""
    bundles, idx, _ = world
    rf = pd.Series(0.03, index=pd.date_range("2010-01-31", "2030-12-31", freq="ME"))
    insider = pd.DataFrame({"month": [pd.Timestamp("2024-05-31"), pd.Timestamp("0025-07-31"), pd.Timestamp("2025-01-31")],
                            "buy_shares": [1000.0, 50.0, 0.0], "sell_shares": [0.0, 0.0, 400.0]})
    b = dict(bundles[0], texts=bundles[0]["texts"] + [{"date": "0025-03-10", "kind": "final", "tone": 0.2, "n_words": 10,
                                                       "similarity": 0.5, "lexicon": "test"}])
    out = P.stock_panel(b, idx, rf, None, insider, None)
    assert len(out) > 100 and out["insider_npr"].notna().any()


def test_financial_companies_are_recognised_by_name_or_balance_sheet():
    lender = {"total_assets": 100.0, "total_liabilities": 85.0, "current_assets": 40.0}
    shop = {"total_assets": 100.0, "total_liabilities": 30.0, "current_assets": 40.0}
    hk = lambda name, sector=None: {"name": name, "sector": sector, "market": "HK"}  # noqa: E731
    assert A.is_financial(hk("CICC", "Financials"), lender)            # broker: finance label + lender's balance sheet
    assert not A.is_financial(hk("LI NING", "Financials"), shop)       # the label alone is not enough
    assert not A.is_financial(hk("GEEKPLUS-W", "Financials"), {"total_assets": 100.0, "total_liabilities": 125.0, "current_assets": 50.0})
    assert A.is_financial(hk("GF SEC"), shop) and A.is_financial(hk("CHINA LIFE"), shop) and A.is_financial(hk("PICC P&C"), shop)
    assert not A.is_financial(hk("LIFETECH SCI"), shop)                # "LIFE" only as a whole word
    assert not A.is_financial(hk("CNBM", "Materials"), lender)          # an indebted cement maker stays a company


def test_daily_short_panel_contains_the_weekly_rows_unchanged(world):
    """The Quick trades backtest ranks every day with the weekly-trained models: its daily panel must hold exactly
    the nightly run's weekly rows (same features, same targets) plus the other days."""
    bundles, idx, _ = world
    b = bundles[0]
    wk = P.short_panel(b, idx)
    dy = P.short_panel(b, idx, daily=True)
    assert len(dy) > 4 * len(wk) and dy["is_live"].sum() == 1 and dy["date"].is_monotonic_increasing
    m = wk.merge(dy, on=["id", "date"], suffixes=("", "_d"))
    assert len(m) == len(wk)
    for c in ["rev_1w", "mom_12_1", "vol_1m", "seasonal", "fwd_5d", "rev_growth"]:
        a, d = m[c].to_numpy(float), m[c + "_d"].to_numpy(float)
        assert np.allclose(a, d, equal_nan=True), c


def test_short_features_are_shared_by_the_nightly_model_and_the_backtest(world):
    bundles, idx, _ = world
    sp = pd.concat([P.short_panel(b, idx) for b in bundles[:20]], ignore_index=True)
    f = M.short_features(sp, {bundles[0]["meta"]["id"]: 0.004})
    one = f[f["date"] == f["date"].iloc[100]]
    z = one["z_rev_1w"].dropna()
    assert z.between(-0.5, 0.5).all() and abs(z.mean()) < 0.05           # ranks centered on zero
    assert f.loc[f["id"] == bundles[0]["meta"]["id"], "cost"].eq(0.004).all()
    assert f.loc[f["id"] != bundles[0]["meta"]["id"], "cost"].eq(0.004).all()   # unknown costs: the median


def test_implied_growth_is_judged_against_the_typical_stock():
    def stock(i, g, cagr, bound=None, years_held=None, key_growth=None):
        dcf = {"implied_growth": g, "implied_growth_bound": bound}
        r = {"market": "US", "financials": {"revenue_cagr": cagr, "latest_change": {"rev_growth": 0.5}},
             "fair_value": {"details": {"dcf": dcf}}}
        r["fair_value_growth"] = {"details": {"dcf": {"implied_growth": key_growth, "implied_growth_bound": None,
                                                      "years_held": years_held}}} if key_growth is not None else \
            {"details": {"dcf": dcf}}                              # growth DCF missing: the cautious details are shared
        return r
    rs = [stock(i, 0.10 + 0.01 * i, 0.05) for i in range(11)] + [stock(99, 1.5, 0.05, bound="above")]
    rs[0]["financials"] = {"revenue_cagr": None, "latest_change": {"rev_growth": 0.02}}
    rs += [stock(50 + i, 0.2, 0.1, years_held=5, key_growth=0.12 + 0.01 * i) for i in range(10)]
    med = A.implied_growth_vs_market(rs, "US")
    gaps = [0.10 - 0.02] + [0.10 + 0.01 * i - 0.05 for i in range(1, 11)] + [0.2 - 0.1] * 10
    assert abs(med["cautious"] - float(np.median(gaps))) < 1e-12
    assert abs(med["growth"] - float(np.median([0.12 + 0.01 * i - 0.1 for i in range(10)]))) < 1e-12
    assert rs[3]["fair_value"]["details"]["dcf"]["implied_excess_market_median"] == med["cautious"]
    assert "implied_excess_market_median" not in rs[11]["fair_value"]["details"]["dcf"]       # a bound, not a growth
    assert rs[12]["fair_value_growth"]["details"]["dcf"]["implied_excess_market_median"] == med["growth"]
    assert A.implied_growth_vs_market(rs[:5], "US") == {"cautious": None, "growth": None}    # too few to say


def test_holding_companies_keep_only_their_own_share_of_the_group():
    rec = lambda pt, tx, ni: {"pretax_income": pt, "income_tax": tx, "net_income": ni}
    # a First Pacific-like holding company: about 45% of the group's profit after tax is its own
    assert abs(A.parent_share([rec(1.9, 0.45, 0.65), rec(1.8, 0.4, 0.62), rec(2.0, 0.5, 0.70)]) - 0.65 / 1.45) < 1e-12
    assert A.parent_share([rec(100, 20, 79), rec(100, 20, 78)]) == 1.0     # 98-99%: one-offs, not minority holders
    assert A.parent_share([rec(100, 20, 4), rec(100, 20, 4.4)]) == 0.2     # floor
    assert A.parent_share([rec(100, 20, 90), rec(100, 20, 88)]) == 1.0     # above 1 (minorities lost money) counts as 1
    assert A.parent_share([rec(-5, 1, 2), {"net_income": 3}]) == 1.0      # nothing usable
    assert A.parent_share([rec(100, 20, 40)]) == 1.0                       # one year is not enough
    # Ericsson-like: a normal year (99%) and a year in which tax swallowed the profit (5%) disagree: not minorities
    assert A.parent_share([rec(25.2, 6.4, 18.7), rec(-26.4, 1.0, -26.1), rec(4.9, 3.9, 0.05)]) == 1.0


def test_reinsurer_short_name_is_financial():
    assert A.is_financial({"name": "CHINA RE"}, {})
    assert A.is_financial({"name": "China Reinsurance (Group) Corporation"}, {})
    assert not A.is_financial({"name": "RE/MAX HOLDINGS"}, {"current_assets": 1.0})
    assert not A.is_financial({"name": "CHINA RESOURCES LAND"}, {"current_assets": 1.0})
