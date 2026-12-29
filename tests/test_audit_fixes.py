"""Fixes from the December 2026 audit, checked end to end:
- Hong Kong interim results: half-year sales and profit read from the HKEX announcement, checked before use, and
  turned into year-on-year growth (the checklist showed "Sales – vs a year earlier" with a green tick);
- no pass mark on a missing figure, "X of Y available checks", Altman Z and Beneish M kept off leasing businesses;
- one total volatility for the simulator, the Short-term outlook and the summaries;
- prices with the decimals of each stock's price step (HK$0.005 steps: 2.205, not 2.21 or 2.20);
- trading costs with a minimum commission, board lots and the exact break-even sell price;
- win rates hidden below 20 results; the backtest's 95% range, after-cost drawdown and Sharpe ratio.
The browser parts run in Node.js (skipped where it is missing)."""
import json
import math

import numpy as np
import pandas as pd
import pytest

from engine.data import fundamentals as F
from engine.data import hkex
from engine.equations import events as EV
from engine.pipeline import analyze as AN
from engine.pipeline import financials as FIN
from engine.pipeline.models import decile_tables, edge_stats
from tests.test_site_js import NODE, js

needs_node = pytest.mark.skipif(NODE is None, reason="Node.js not installed")


# ------------------------------------------------------------------ interim results (engine)
INTERIM = """INTERIM RESULTS ANNOUNCEMENT FOR THE SIX MONTHS ENDED 30 JUNE 2026
\f
Unaudited Consolidated Statement of Profit or Loss
For the six months ended June 30, 2026
(In HK$'000, unless otherwise stated)
Six months ended June 30
Notes 2026 2025
Revenue 3 1,911,234 2,017,965
Cost of sales (180,000) (190,000)
Gross profit 1,731,234 1,827,965
Operating profit 1,087,227 1,167,050
Finance costs (400,000) (420,000)
Profit before taxation 1,400,841 1,288,887
Income tax expense (112,413) (137,730)
Profit for the period 1,288,428 1,151,157
Profit for the period attributable to:
Owners of the Company 1,222,452 1,105,585
Non-controlling interests 65,976 45,572
Earnings per share (HK cents)
– Basic 19.7 17.9
\f
Unaudited Consolidated Statement of Financial Position
At June 30, 2026 At December 31, 2025
Cash and cash equivalents 3,027,414 3,706,672
Total current assets 9,000,000 9,500,000
Total assets 43,049,120 43,192,791
Total current liabilities 1,000,000 1,100,000
Total liabilities 27,153,784 28,058,968
Total equity 15,895,336 15,133,823
Lease receivables 30,000,000 31,000,000
Other line 1 2
Another line 3 4
"""


def _fund(years, interim_rows=True, ccy="HKD"):
    """Yahoo-style statements: full years with sales and profit; half years with the share count only (as Yahoo
    sends them for half-year reporters)."""
    rows = []
    for y, rev, ni in years:
        pe = pd.Timestamp(y)
        rows.append({"period_end": pe, "ptype": "FY", "months": "12M", "available": pe + pd.Timedelta(days=90),
                     "currency": ccy, "source": "Yahoo Finance", "revenue": rev, "net_income": ni, "shares_outstanding": 6.2e9})
    if interim_rows:
        for pe in ("2025-06-30", "2026-06-30"):
            rows.append({"period_end": pd.Timestamp(pe), "ptype": "I", "months": "3M", "available": pd.Timestamp(pe) + pd.Timedelta(days=60),
                         "currency": ccy, "source": "Yahoo Finance", "shares_outstanding": 6.2e9})
    f = pd.DataFrame(rows)
    for c in F.FIELDS:
        if c not in f:
            f[c] = np.nan
    return f


YEARS = [("2023-12-31", 3.626e9, 1.90e9), ("2024-12-31", 4.034e9, 2.11e9), ("2025-12-31", 4.044e9, 1.85e9)]


def _rows(st, pe="2026-06-30", rel="2026-08-24"):
    av = pd.Timestamp(rel) + pd.Timedelta(days=1)
    pe = pd.Timestamp(pe)
    return [{"period_end": pe, "available": av, "currency": st["currency"], "which": "current", **st["current"]},
            {"period_end": pe - pd.DateOffset(years=1), "available": av, "currency": st["currency"], "which": "prior", **st["prior"]}]


def test_interim_statement_is_read_with_an_unaudited_title():
    st = hkex.parse_statements(INTERIM)
    assert st["currency"] == "HKD" and st["unit"] == "000"
    assert st["current"]["revenue"] == pytest.approx(1_911_234_000) and st["prior"]["revenue"] == pytest.approx(2_017_965_000)
    assert st["current"]["net_income"] == pytest.approx(1_222_452_000)     # the owners' share, as earnings per share
    assert st["prior"]["net_income"] == pytest.approx(1_105_585_000)
    assert st["current"]["eps_basic"] == pytest.approx(0.197)               # 19.7 cents


def test_interim_figures_give_year_on_year_growth():
    fund = _fund(YEARS)
    assert FIN.summary(fund, [], None, 1.0)["latest_change"]["rev_growth"] is None      # the bug: nothing to compare
    f2, info = F.merge_hk_interims(fund, _rows(hkex.parse_statements(INTERIM)))
    lc = FIN.summary(f2, [], None, 1.0)["latest_change"]
    assert info["interims_rejected"] == 0 and info["interim_periods_filled"] == 2
    assert lc["period_end"] == "2026-06-30" and lc["type"] == "interim"
    assert lc["rev_growth"] == pytest.approx(1911234 / 2017965 - 1)                      # -5.29%
    assert lc["earn_growth"] == pytest.approx((1222452 - 1105585) / 1105585)             # +10.57%
    assert lc["margin_change"] == pytest.approx(1731234 / 1911234 - 1827965 / 2017965)  # gross margin
    # the share count still comes from Yahoo's half-year rows, and nothing from the balance sheet's comparison
    # column (that column is the last year end, not June 2025) is put on the June 2025 row
    jun25 = f2[(f2["period_end"] == "2025-06-30") & (f2["ptype"] == "I")].iloc[0]
    assert np.isnan(jun25["total_assets"]) and jun25["shares_outstanding"] == 6.2e9 and jun25["months"] == "6M"


def test_interim_rows_are_added_when_yahoo_has_none_and_one_row_per_period():
    f2, info = F.merge_hk_interims(_fund(YEARS, interim_rows=False), _rows(hkex.parse_statements(INTERIM)))
    assert info["interim_periods_added"] == 2
    g = EV.growth_table(f2)
    assert not g.duplicated(["period_end", "ptype"]).any()
    assert FIN.summary(f2, [], None, 1.0)["latest_change"]["rev_growth"] == pytest.approx(1911234 / 2017965 - 1)


def test_growth_table_keeps_one_row_per_period_with_every_figure():
    # Yahoo's half-year row (share count) and a parsed row (sales, profit) for the same period end
    rows = []
    for pe, sh, rev, ni in (("2025-06-30", 100.0, np.nan, np.nan), ("2026-06-30", 101.0, np.nan, np.nan)):
        rows.append({"period_end": pd.Timestamp(pe), "ptype": "I", "months": "3M", "available": pd.Timestamp(pe) + pd.Timedelta(days=60),
                     "shares_outstanding": sh, "revenue": rev, "net_income": ni})
    for pe, rev, ni in (("2025-06-30", 200.0, 10.0), ("2026-06-30", 190.0, 11.0)):
        rows.append({"period_end": pd.Timestamp(pe), "ptype": "I", "months": "6M", "available": pd.Timestamp(pe) + pd.Timedelta(days=60),
                     "shares_outstanding": np.nan, "revenue": rev, "net_income": ni})
    g = EV.growth_table(pd.DataFrame(rows))
    last = g[g["period_end"] == "2026-06-30"]
    assert len(last) == 1
    assert last["rev_growth"].iloc[0] == pytest.approx(-0.05) and last["net_issuance"].iloc[0] == pytest.approx(math.log(1.01))


def test_interim_figures_that_do_not_fit_are_rejected():
    st = hkex.parse_statements(INTERIM)
    # read in the wrong unit (x1000): far from half a year's sales
    bad = {"currency": "HKD", "current": {k: v * 1000 for k, v in st["current"].items()}, "prior": {k: v * 1000 for k, v in st["prior"].items()}}
    f2, info = F.merge_hk_interims(_fund(YEARS), _rows(bad))
    assert info["interims_rejected"] == 2 and FIN.summary(f2, [], None, 1.0)["latest_change"]["rev_growth"] is None
    # another currency than the company reports in
    other = dict(st, currency="CNY")
    _, info = F.merge_hk_interims(_fund(YEARS), _rows(other))
    assert info["interims_rejected"] == 2
    # disagreeing with a half-year figure Yahoo already has (more than 3%)
    fund = _fund(YEARS)
    fund.loc[(fund["period_end"] == "2026-06-30") & (fund["ptype"] == "I"), "revenue"] = 1.5e9
    _, info = F.merge_hk_interims(fund, _rows(st))
    assert info["interims_rejected"] >= 1
    # no full year to compare with and nothing from Yahoo: not used
    _, info = F.merge_hk_interims(_fund([], interim_rows=False), _rows(st))
    assert info["interims_rejected"] == 2


def test_collect_reads_interim_announcements(monkeypatch):
    """The collection step with HKEX stubbed: the interim announcement's figures reach the statements, with its
    leasing words counted (before, interim announcements were only read for their tone)."""
    from datetime import datetime
    from engine.pipeline import collect as COL
    lease_words = " Our ship leasing business: finance lease receivables. " * 6
    anns = [{"released": datetime(2026, 8, 24, 19, 37), "title": "INTERIM RESULTS ANNOUNCEMENT FOR THE SIX MONTHS ENDED 30 JUNE 2026",
             "url": "x", "kind": "interim", "news_id": "test-interim-2026", "period_end": pd.Timestamp("2026-06-30").date()}]
    monkeypatch.setattr(hkex, "stock_id", lambda http, code: 1)
    monkeypatch.setattr(hkex, "results_announcements", lambda http, sid: anns)
    monkeypatch.setattr(hkex, "pdf_text", lambda http, url, nid=None: INTERIM + lease_words)
    fund, texts, info = COL._hk_reports(None, 3877, _fund(YEARS), 4, {"name": "TEST SHIPPING"})
    assert info["interims_parsed"] == 1 and info["interims_rejected"] == 0 and info["leasing_mentions"] == 13
    assert len(texts) == 1 and texts[0]["kind"] == "interim"
    lc = FIN.summary(fund, [], None, 1.0)["latest_change"]
    assert lc["rev_growth"] == pytest.approx(1911234 / 2017965 - 1) and lc["earn_growth"] == pytest.approx((1222452 - 1105585) / 1105585)
    # the half year is usable from the day after its release
    row = fund[(fund["period_end"] == "2026-06-30") & (fund["ptype"] == "I")].iloc[0]
    assert pd.Timestamp(row["available"]) == pd.Timestamp("2026-08-25")


def test_leasing_businesses_are_recognised():
    assert hkex.leasing_mentions(INTERIM) == 1
    lessor_text = "Our ship leasing business grew. Finance lease receivables rose. " * 6
    assert hkex.leasing_mentions(lessor_text) == 12
    lessee_text = "Lease liabilities and right-of-use assets for our aircraft. " * 20
    assert hkex.leasing_mentions(lessee_text) == 0
    cur = {"total_assets": 43.0, "total_liabilities": 27.2}
    assert AN.is_lessor({}, cur, {"leasing_mentions": 34})
    assert not AN.is_lessor({}, cur, {"leasing_mentions": 3})
    assert not AN.is_lessor({}, {"total_assets": 43.0, "total_liabilities": 10.0}, {"leasing_mentions": 34})
    assert AN.is_lessor({"sic": "7359"}, {}, {})


def test_observed_price_step():
    from engine.equations import microstructure as MS
    rng = np.random.default_rng(3)
    cents = list(np.round(150 + rng.normal(0, 2, 160), 2))
    assert MS.observed_step(cents, 0.01) == 0.01                              # whole cents: the US table step
    halves = cents[:150] + [152.125, 151.335, 149.995, 150.005, 151.115, 148.885, 150.505, 149.675, 151.245, 150.665]
    assert MS.observed_step(halves, 0.01) == 0.005                            # >1% on half cents: show 3 decimals
    hk = list(np.round(np.round((2.2 + rng.normal(0, 0.05, 160)) / 0.005) * 0.005, 3))
    assert MS.observed_step(hk, 0.005) == 0.005
    assert MS.observed_step([2.2049999237060547] * 30, 0.005) == 0.005        # float noise is not a finer step
    assert MS.observed_step(halves[-10:], 0.01) == 0.01                       # too few prices: the table


# ------------------------------------------------------------------ backtest statistics (engine)
def test_edge_stats_range_drawdown_and_sharpe():
    net = np.array([0.01, -0.02, 0.005, -0.01, 0.03, -0.005])
    arr = np.c_[net + 0.004, net]
    s = edge_stats(arr, ["2024-01-05", "2024-02-09"], [100, 120, 110, 100, 90, 80], per_year=52)
    m, sd = net.mean(), net.std(ddof=1)
    assert s["periods"] == 6 and s["net_mean"] == pytest.approx(m)
    assert s["net_ci95"] == pytest.approx([m - 1.96 * sd / math.sqrt(6), m + 1.96 * sd / math.sqrt(6)])
    # max drawdown on the compounded value (textbook): 1.01 -> 0.9898 -> 0.99475 -> 0.98480 -> ...
    wealth = np.concatenate([[1.0], np.cumprod(1 + net)])
    assert s["net_max_drawdown"] == pytest.approx(np.min(wealth / np.maximum.accumulate(wealth) - 1))
    assert s["net_max_drawdown"] == pytest.approx(0.98480 / 1.01 - 1, abs=2e-5)          # peak 1.01, trough after week 4
    assert s["net_info_ratio_ann"] == pytest.approx(m / sd * math.sqrt(52))
    assert s["n_universe"] == pytest.approx(100) and s["first_date"] == "2024-01-05" and s["last_date"] == "2024-02-09"
    assert s["net_hit_rate"] == pytest.approx(0.5)


def test_decile_tables_feed_the_backtest_statistics():
    # 30 weekly test dates x 40 securities; the ranking knows a little of the next week's move
    rng = np.random.default_rng(7)
    rows = []
    for k in range(30):
        d = pd.Timestamp("2024-01-05") + pd.Timedelta(weeks=k)
        y = rng.normal(0, 0.03, 40)
        for i in range(40):
            rows.append({"id": f"S{i}", "date": d, "y5": y[i], "combo": 0.3 * y[i] + rng.normal(0, 0.03), "cost": 0.004})
    o = pd.DataFrame(rows)
    t = decile_tables(o, "y5")
    td, ls = t["top_decile"], t["long_short"]
    assert td["periods"] == 30 and td["n_universe"] == pytest.approx(40)
    assert td["first_date"] == "2024-01-05" and td["last_date"] == str((pd.Timestamp("2024-01-05") + pd.Timedelta(weeks=29)).date())
    # by hand: each week the top 10% (4 securities) against all 40, averaged over the weeks
    edges = []
    for _, g in o.groupby("date"):
        q = g["combo"].rank(pct=True)
        edges.append(g[q >= 0.9]["y5"].mean() - g["y5"].mean())
    assert td["gross_mean"] == pytest.approx(np.mean(edges))
    assert td["net_ci95"][0] < td["net_mean"] < td["net_ci95"][1]
    assert td["gross_mean"] - td["net_mean"] == pytest.approx(0.004)
    assert ls["gross_mean"] - ls["net_mean"] == pytest.approx(0.008)
    assert td["net_max_drawdown"] <= 0 and td["net_info_ratio_ann"] is not None
    # 20 periods or fewer: no table (too few to judge)
    assert decile_tables(o[o["date"] < pd.Timestamp("2024-01-05") + pd.Timedelta(weeks=20)], "y5") == {}


# ------------------------------------------------------------------ the browser parts (Node.js)
def _stock(**kw):
    """A stock page's data, the fields the cards read (3877-like numbers)."""
    sim_h = {"1": 1.1741e-4, "3": 3.8216e-4, "5": 6.9258e-4, "10": 1.41303e-3, "21": 3.08104e-3}
    hz = {}
    for k, v in sim_h.items():
        hz[k] = {"label": k, "days": int(k), "sigma": math.sqrt(v), "expected_gross": 0.00026 * int(k), "expected_net": 0.00026 * int(k) - 0.0051216,
                 "prob_net_gain": 0.3, "price_quantiles": {"0.1": 2.17, "0.9": 2.24}, "net_return_quantiles": {"0.1": -0.02, "0.9": 0.01},
                 "var_95": 0.02, "cash_return": 0.0001, "lev": {"end": [-0.05, -0.02, -0.005, 0.0, 0.005, 0.02, 0.05]}}
    r = {"id": "HK:3877", "symbol": "3877", "market": "HK", "currency": "HKD", "price": 2.2049999237060547, "board_lot": 2000, "is_etf": False,
         "short_term": {"round_trip_cost": 0.0051216, "spread": 0.0022676, "fees_per_side": 0.001427, "stamp_duty": True,
                        "sim": {"h": {k: {"var": v, "mu": 0.0} for k, v in sim_h.items()}, "year": {"var": 0.0929065, "mu": 0.03, "q": 0.07}},
                        "horizons": hz, "lev_grid": [0.01, 0.1, 0.3, 0.5, 0.7, 0.9, 0.99]},
         "forecast": {"volatility": {"sigma_1y": 0.3048057}, "expected_total_return": 0.0797, "expected_price_return": 0.0066, "round_trip_cost": 0.0050776,
                      "prob_net_gain": 0.53, "price_quantiles": {"0.1": 1.45, "0.5": 2.11, "0.9": 3.12}, "dividend_yield": 0.0726, "var_95": 0.37},
         "risk_split": {"specific": 0.72}, "scorecard": {"confidence": "Medium", "uncertainty": {"level": "Medium"}}}
    r.update(kw)
    return r


@needs_node
def test_one_total_volatility_for_simulator_outlook_and_summary(tmp_path):
    r = _stock()
    out = js("audit", {"vol": [r]}, tmp_path)["vol"][0]
    for k, days in (("1", 1), ("3", 3), ("5", 5), ("10", 10), ("21", 21)):
        want = math.sqrt(r["short_term"]["sim"]["h"][k]["var"] * 252 / days)            # total, never the stock's own part
        assert out["volFor"][k] == pytest.approx(want) and out["sim"][k] == pytest.approx(want)
        if k in ("1", "3", "5", "21"):
            assert out["outlook"][k] == pytest.approx(want)                                 # the Short-term outlook's yearly rate
    # a year: the summaries' figure (forecast.volatility.sigma_1y), in the simulator too
    assert out["volYear"] == pytest.approx(0.3048057) and out["sim"]["year"] == pytest.approx(0.3048057)
    assert out["simYear"] == pytest.approx(0.3048057) and out["outlook"]["252"] == pytest.approx(0.3048057)
    # the stock's own swings are a separate, smaller number, only on request
    assert out["volOwn"] == pytest.approx(0.3048057 * math.sqrt(0.72)) and out["simOwn"] == pytest.approx(out["volOwn"])
    assert out["volOwn"] < out["volYear"]


@needs_node
def test_prices_use_each_stocks_price_step(tmp_path):
    cases = [{"market": "HK", "price": 2.2049999237060547, "values": [2.2049999237060547, 2.215, 2.2, 2.2149999], "pairs": [[2.205, 2.21], [2.205, 2.215], [2.205, 2.2051]]},
             {"market": "HK", "price": 0.635, "values": [0.6349999904632568, 0.64]},
             {"market": "HK", "price": 380.2, "values": [380.2, 380.4]},
             {"market": "HK", "price": 0.2, "values": [0.201]},
             {"market": "HK", "price": 3.0, "etf": True, "values": [3.002]},
             {"market": "US", "price": 187.39, "values": [187.38999938964844]},
             {"market": "US", "price": 0.5123, "values": [0.5123]},
             {"market": "US", "price": 54.14, "price_step": 0.0005, "values": [54.14, 54.2365]},
             {"market": "US", "price": 123.45, "price_step": 0.05, "values": [123.455]}]      # never coarser than the table
    out = js("audit", {"ticks": cases}, tmp_path)["ticks"]
    assert out[0]["step"] == pytest.approx(0.005) and out[0]["decimals"] == 3
    assert out[0]["shown"] == ["2.205", "2.215", "2.200", "2.215"]          # no 2.20 / 2.21 / 2.22 from float noise
    assert out[0]["up"] == [2.205, 2.215, 2.2, 2.215] and out[0]["apart"] == [False, True, False]
    assert out[1]["shown"] == ["0.635", "0.640"] and out[1]["decimals"] == 3
    assert out[2]["step"] == pytest.approx(0.2) and out[2]["shown"] == ["380.20", "380.40"]   # never fewer than 2 decimals
    assert out[3]["step"] == pytest.approx(0.001) and out[3]["shown"] == ["0.201"]
    assert out[4]["step"] == pytest.approx(0.002) and out[4]["shown"] == ["3.002"]           # ETFs: their own table
    assert out[5]["step"] == pytest.approx(0.01) and out[5]["shown"] == ["187.39"]
    assert out[6]["step"] == pytest.approx(0.0001) and out[6]["shown"] == ["0.5123"]
    assert out[7]["step"] == pytest.approx(0.01) and out[7]["shown"] == ["54.14", "54.24"]   # US prices of a dollar and more: cents, whatever the source sends
    assert out[8]["step"] == pytest.approx(0.01)


@needs_node
def test_no_pass_mark_on_missing_figures_and_formulas_kept_where_they_fit(tmp_path):
    base = {"symbol": "X", "currency": "HKD", "price": 2.2, "financial": False, "signals": {}, "forecast": {}, "short_term": {},
            "fair_value": {}, "equations": {"11": {"value": 8}, "12": {"detail": {"zone": "safe"}},
                                            "13": {"detail": {"flagged": 0}}, "83": {"value": 4.0, "status": "used", "detail": {"default_probability_1y": 1e-5}}}}
    missing = dict(base, financials={"latest_change": {"period_end": "2026-06-30", "type": "interim", "rev_growth": None, "earn_growth": None},
                                      "revenue_cagr": 0.06, "years": [{"revenue": 1}, {"revenue": 1}, {"revenue": 1}]})
    present = dict(base, financials={"latest_change": {"period_end": "2026-06-30", "type": "interim", "rev_growth": -0.0529, "earn_growth": 0.1057, "earn_now": 1222452.0, "earn_before": 1105585.0,
                                                       "margin_change": -0.0095}, "revenue_cagr": 0.06, "years": []})
    lessor = dict(present, business_model="leasing/financing")
    bank = dict(missing, financial=True)
    out = js("audit", {"checks": [missing, present, lessor, bank]}, tmp_path)["checks"]
    g, p = "Is the business growing?", "Are profits growing with it?"
    # a +6% multi-year rate no longer stands in for the missing year-on-year figure
    assert out[0]["marks"][g] == "na" and out[0]["marks"][p] == "na"
    assert "No year-on-year revenue figure" in out[0]["texts"][g] and "We have no sales figure to compare with a year earlier" in out[0]["texts"][g]
    assert "–" not in out[0]["texts"][g]
    assert out[0]["tally"]["na"] >= 2 and "available check" in out[0]["line"] and "insufficient data (not counted)" in out[0]["line"]
    assert out[0]["tally"]["available"] == out[0]["tally"]["passed"] + out[0]["tally"]["failed"] + out[0]["tally"]["mid"]
    assert out[1]["marks"][g] == "fail" and "-5.3%" in out[1]["texts"][g]
    assert out[1]["marks"][p] == "mid" and "+10.6%" in out[1]["texts"][p]       # profit up, margin down
    # a leasing business: no Altman Z "safe zone", no Beneish M; the default model alone decides
    s = "Could it survive a bad year?"
    assert "safe zone" in out[1]["texts"][s]
    assert "safe zone" not in out[2]["texts"][s] and "not used" in out[2]["texts"][s] and out[2]["marks"][s] == "pass"
    assert "not used" in out[2]["texts"]["Do the accounts look trustworthy?"]
    # banks: not applicable, never counted
    assert out[3]["marks"][s] == "nu" and out[3]["tally"]["nu"] >= 1 and "not applicable" in out[3]["line"]
    for o in out:
        assert all(m != "pass" for q, m in o["marks"].items() if q in (g, p) and o is out[0])


@needs_node
def test_costs_minimum_commission_board_lots_and_break_even(tmp_path):
    r = _stock()
    cases = [{"r": r, "S0": 2.205}, {"r": r, "S0": 2.205, "set": {"minComm": 50}}, {"r": r, "S0": 2.205, "set": {"position": 3000}},
             {"r": _stock(market="US", currency="USD", price=10.0, board_lot=1, short_term=dict(r["short_term"], spread=0.001)), "S0": 10.0,
              "set": {"position": 1000, "minComm": 1, "brokerage": 0.001}}]
    out = js("audit", {"fees": cases}, tmp_path)["fees"]
    d = out[0]
    # defaults are the site's published assumptions: the engine's own round trip
    assert d["isDefault"] and d["roundTrip"]["pct"] == pytest.approx(0.0051216, abs=2e-7)
    for h in ("1", "5"):
        assert d["after"][h]["net"] == pytest.approx(r["short_term"]["horizons"][h]["expected_net"], abs=1e-6)
        assert d["after"][h]["pGain"] == pytest.approx(0.3)                              # unchanged costs: the engine's chance
    # break-even by hand: 2 lots of 2,000 at the offer, all fees both ways, rounded up to the HK$0.005 step
    ask = 2.205 * (1 + 0.0022676 / 2)
    shares, buy = 4000, 4000 * ask
    ex, br = 0.001 + 0.000027 + 0.0000015 + 0.0000565 + 0.000042, 0.0003
    outlay = buy * (1 + ex + br)
    X = outlay / (shares * (1 - ex - br))
    assert d["breakeven"]["shares"] == shares and d["breakeven"]["exact"] == pytest.approx(X)
    assert d["breakeven"]["price"] == pytest.approx(math.ceil(X / 0.005 - 1e-9) * 0.005) and d["breakeven"]["price"] == pytest.approx(2.215)
    assert d["breakeven"]["gain"] == pytest.approx(2.215 / 2.205 - 1)
    # a HK$50 minimum commission on a HK$8,830 order dominates the cost
    m = out[1]
    assert not m["isDefault"] and m["roundTrip"]["minBinds"]
    tv = m["tradeValue"]
    want = 0.0022676 + 2 * ex + 2 * 50 / tv
    assert m["after"]["1"]["net"] == pytest.approx(r["short_term"]["horizons"]["1"]["expected_gross"] - want, abs=1e-9)
    X2 = (buy * (1 + ex) + 50 + 50) / (shares * (1 - ex))
    assert m["breakeven"]["exact"] == pytest.approx(X2) and m["breakeven"]["price"] >= 2.235
    assert m["after"]["1"]["pGain"] < d["after"]["1"]["pGain"]                            # dearer costs, smaller chance
    # less than one board lot buys nothing
    assert out[2]["breakeven"]["shares"] == 0 and out[2]["breakeven"]["lotValue"] == pytest.approx(2000 * ask)
    # US, 1 share lots, $1 minimum: brokerage max($1, 0.1%) on each side
    u = out[3]
    sh = math.floor(1000 / (10 * 1.0005))
    b = sh * 10 * 1.0005
    o = b + max(1, 0.001 * b) + 0.0000103 * b
    Xu = o / (sh * (1 - 0.0000103 - 0.001))
    if 0.001 * sh * Xu < 1:
        Xu = (o + 1) / (sh * (1 - 0.0000103))
    assert u["breakeven"]["shares"] == sh and u["breakeven"]["exact"] == pytest.approx(Xu)
    assert u["breakeven"]["price"] == pytest.approx(math.ceil(Xu / 0.01 - 1e-9) * 0.01)


@needs_node
def test_win_rates_need_twenty_results(tmp_path):
    q = {"status": "ok", "weights": {"1": 1.0, "5": 1.0},
         "tests": {"1": {"test_years": "2024-2026", "top_decile": {"periods": 155, "gross_mean": 0.0007, "net_mean": -0.0033, "gross_hit_rate": 0.54,
                                                                   "net_hit_rate": 0.31, "net_ci95": [-0.006, -0.0006], "net_max_drawdown": -0.4,
                                                                   "net_info_ratio_ann": -1.2, "n_universe": 480, "first_date": "2024-01-05", "last_date": "2026-11-27"}},
                   "5": {"top_decile": {"periods": 154, "gross_mean": 0.001, "net_mean": -0.003, "gross_hit_rate": 0.5, "net_hit_rate": 0.4}}},
         "live": {"first_day": "2026-12-11", "horizons": {"1": {"days": 1, "gross_mean": 0.005, "net_mean": 0.005, "gross_hit_rate": 1.0, "net_hit_rate": 1.0},
                                                         "5": {"days": 25, "gross_mean": 0.001, "net_mean": -0.002, "gross_hit_rate": 0.6, "net_hit_rate": 0.4,
                                                               "net_max_drawdown": -0.05, "net_info_ratio_ann": -0.3}}}}
    out = js("audit", {"rates": [[1.0, 1], [0.4, 5], [0.5, 19], [0.45, 20], [0.31, 155], [None, None]], "quick": [q]}, tmp_path)
    assert out["rates"][:3] == ["n = 1 (insufficient sample)", "n = 5 (insufficient sample)", "n = 19 (insufficient sample)"]
    assert out["rates"][3:5] == ["45%", "31%"] and out["rates"][5] == "n = 0 (insufficient sample)"
    live, bt = out["quick"][0]["live"], out["quick"][0]["backtest"]
    assert "n = 1 (insufficient sample)" in live and "100%" not in live and "40%" in live       # 25 days: shown
    assert "-5.0%" in live and "-0.30" in live                                                   # drawdown and Sharpe from 20 on
    # the backtest is a separate block, with its dates, universe, n, 95% range, drawdown and Sharpe
    assert "Backtest, out of sample" in bt and "2024-01-05 to 2026-11-27" in bt and "480" in bt
    assert "-0.60% to -0.06%" in bt and "-40.0%" in bt and "-1.20" in bt and "155" in bt
    assert "Live record" in live and "Live record" not in bt


@needs_node
def test_short_term_rank_is_muted_without_an_edge(tmp_path):
    ok = {"scorecard": {"confidence": "Medium", "uncertainty": {"level": "Medium"}}}
    low = {"scorecard": {"confidence": "Low", "uncertainty": {"level": "Extreme"}}}
    out = js("audit", {"gate": [[ok, {"1": -0.0048, "3": -0.0037, "5": -0.0038}], [ok, {"1": -0.001, "5": 0.002}], [low, {"1": 0.001}],
                                 [low, {"1": -0.01}]], "rank": [100, 98, 54, 50, 12, 0]}, tmp_path)
    g = out["gate"]
    assert g[0]["muted"] and g[0]["reasons"] == ["negative"] and "Negative expected return after fees" in g[0]["text"]
    assert not g[1]["muted"]
    assert g[2]["muted"] and g[2]["reasons"] == ["lowconf"] and g[2]["text"].startswith("Low confidence")
    assert g[3]["reasons"] == ["negative", "lowconf"] and len(g[3]["texts"]) == 2
    assert out["rank"] == ["Top 1% vs peers today", "Top 2% vs peers today", "Top 46% vs peers today", "Top 50% vs peers today",
                           "Bottom 12% vs peers today", "Bottom 1% vs peers today"]


@needs_node
def test_low_liquidity_is_flagged(tmp_path):
    thin = {"market": "HK", "short_term": {"spread": 0.0078}}
    busy = {"market": "HK", "short_term": {"spread": 0.0023}}
    days = {"c": [0.64] * 20, "v": [700_000] * 20}
    t0 = 20_000 * 86400                                          # bar times: the exchange's clock, in seconds
    morning = [t0 + 34200 + 300 * k for k in range(30)]          # 09:30 ... 11:55
    afternoon = [t0 + 46800 + 300 * k for k in range(36)]        # 13:00 ... 15:55
    sparse = {"t": morning[:20] + afternoon[:20], "v": [1000] * 40}           # 40 of 66 five-minute slots traded
    full = {"t": morning + afternoon + [t0 + 57600], "v": [1000] * 67}          # plus the closing auction at 16:00
    vols = [300_000, 900_000] * 10                                # an even count: the median is between the two middles
    out = js("audit", {"liq": [[thin, days, sparse], [busy, {"c": [2.2] * 20, "v": [13_000_000] * 20}, full],
                               [thin, {"c": [1.0] * 20, "v": vols}, None]]}, tmp_path)["liq"]
    assert out[0]["low"] and set(out[0]["why"]) == {"turnover", "empty", "spread"}
    assert out[0]["turnover"] == pytest.approx(0.64 * 700_000) and out[0]["empty"] == pytest.approx(26 / 66)
    assert not out[1]["low"] and out[1]["empty"] == pytest.approx(0.0)                  # the auction bar isn't a slot
    assert out[2]["turnover"] == pytest.approx(600_000) and out[2]["turnover"] == pytest.approx(float(np.median(vols)))


@needs_node
def test_a_half_day_is_not_thin_trading(tmp_path):
    """Christmas Eve 2026: Hong Kong trades 09:30-12:00 (30 five-minute slots), New York 09:30-13:00 (42). A share that traded in every
    slot must not be called hardly traded because the afternoon never existed."""
    from datetime import date
    eve, before = [(date(2026, 12, d) - date(1970, 1, 1)).days * 86400 for d in (24, 23)]
    bars = lambda t0, n: {"t": [t0 + 34200 + 300 * k for k in range(n)], "v": [1000] * n}          # noqa: E731
    big = {"c": [50.0] * 20, "v": [10_000_000] * 20}
    hk, us = {"market": "HK", "short_term": {"spread": 0.001}}, {"market": "US", "short_term": {"spread": 0.0002}}
    liq = js("audit", {"liq": [[hk, big, bars(eve, 30)], [us, big, bars(eve, 42)], [hk, big, bars(before, 30)], [us, big, bars(before, 42)], [hk, big, bars(eve, 21)]]}, tmp_path)["liq"]
    assert [q["low"] for q in liq] == [False, False, True, True, True]
    assert liq[0]["empty"] == 0 and liq[2]["empty"] == pytest.approx(36 / 66) and liq[4]["empty"] == pytest.approx(0.3)


@needs_node
def test_a_share_that_nobody_trades_does_not_lead_the_calmest(tmp_path):
    """HK:4336 and HK:4335 never trade, so their price never moves: with the data of December 24, 2026 they stood first."""
    row = lambda i, move, usd, net=-0.001: {"id": i, "h": {"1": [net, 0.4, move, 0.01, 0]}, "g3": None if usd is None else {"f": {"usd": usd}}}
    rows = [row("HK:0700", 0.0216, 885994488), row("HK:4336", 0.00003, 0, 0.0001), row("US:BIL", 0.00014, 1076352944, 0.0001), row("HK:4333", 0.0004, 0), row("HK:3152", 0.00029, 850086), row("US:NEW", 0.01, None)]
    calm, ratio, exp = js("audit", {"quickorder": [[rows, "calm"], [rows, "ratio"], [rows, "exp"]]}, tmp_path)["quickorder"]
    assert calm == ["US:BIL", "HK:3152", "US:NEW", "HK:0700", "HK:4336", "HK:4333"]          # an unknown turnover is not called thin
    assert ratio[0] == "US:BIL" and ratio[-2:] == ["HK:4336", "HK:4333"]
    assert exp[:2] == ["HK:4336", "US:BIL"]                                                    # the other orders stay as they were


@needs_node
def test_quick_trades_says_why_a_market_has_no_buy(tmp_path):
    """"0 Buy, 181 Watch, 963 Avoid." alone leaves the reader guessing."""
    row = lambda i, g, raw=None, v=None: {"id": i, "s": i[3:], "m": i[:2], "g3": {"g": g, "raw": raw or g, "v": v or ("Watch" if g >= 60 else "Avoid"), "ev": {"net": 0.002}}}
    G = {"history": {"markets": {"US": {"last": "2026-12-21", "kinds": {"other": {"ok": True, "oos": {"n": 6648, "net": 0.0048}}}}, "HK": {"last": "2026-12-21", "kinds": {"other": {"ok": False, "oos": {"n": 724, "net": -0.0004134}}}}}}}
    better = json.loads(json.dumps(G)); better["history"]["markets"]["HK"]["kinds"]["other"]["oos"]["net"] = 0.0004
    sure = json.loads(json.dumps(G)); sure["history"]["markets"]["HK"]["kinds"]["other"]["oos"]["net_t"] = -2.4      # "lost" only where luck is unlikely
    # the US with a record for the year's losers only: outside the last trading days of the year there is no Buy, and the page says so
    last5 = json.loads(json.dumps(G)); last5["history"]["markets"]["US"]["kinds"] = {"yearend": {"ok": True}, "other": {"ok": False, "oos": {"n": 2176, "net": 0.00527}}}; last5["market"] = {"US": {"state": "yearend"}}
    rest = json.loads(json.dumps(last5)); rest["market"]["US"]["state"] = "normal"
    us, hk = [row("US:COST", 65), row("US:GILD", 66)], [row("HK:0939", 69), row("HK:9688", 69, 80)]
    far, record, plus, held, has, empty, late, ordinary, worse = js("audit", {"nobuy": [["US", us + hk, G], ["HK", us + hk, G], ["HK", hk, better], ["US", us + [row("US:KO", 69, 75)], G], ["US", us + [row("US:KO", 72, 72, "Buy")], G], ["US", hk, G], ["US", us, last5], ["US", us, rest], ["HK", us + hk, sure]]}, tmp_path)["nobuy"]
    assert "70 points" in far and "66" in far and "GILD" in far and "COST" not in far
    assert "70 points" in late and "0.53%" in ordinary and "2,176 trades, 2020–2026" in ordinary and "could still be luck" in ordinary and "last 5 trading days" in ordinary
    assert "ended at −0.04% on average after costs (724 trades, 2020–2026). That can be bad luck" in record and "lost" not in record and "lost 0.04% on average after costs" in worse and "luck" not in worse and "9688" not in record
    assert "0.04%" in plus and "could still be luck" in plus and "lost" not in plus
    assert "KO" in held and "its page" in held                               # 75 points, held at 69 by a rule: the page of the share names it
    assert has == "" and empty == ""
