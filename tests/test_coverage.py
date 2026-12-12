"""Fallbacks that let more equations run: data fixes and models for short or awkward histories."""
import numpy as np
import pandas as pd

from engine.data import fundamentals as F
from engine.equations import volatility as VOL


def test_sec_revenue_survives_a_tag_switch_and_liabilities_fallback():
    def flows(tag, years, val):
        return {tag: {"units": {"USD": [{"start": f"{y}-01-01", "end": f"{y}-12-31", "val": val + y - 2016, "form": "10-K",
                                          "filed": f"{y + 1}-02-20"} for y in years]}}}

    def stock(tag, years, val):
        return {tag: {"units": {"USD": [{"end": f"{y}-12-31", "val": val, "form": "10-K", "filed": f"{y + 1}-02-20"} for y in years]}}}

    gaap = {**flows("SalesRevenueNet", [2016, 2017], 100), **flows("RevenueFromContractWithCustomerExcludingAssessedTax", [2018, 2019], 100),
            **flows("NetIncomeLoss", range(2016, 2020), 10), **stock("Assets", range(2016, 2020), 500),
            **stock("StockholdersEquity", range(2016, 2020), 200)}
    df = F.sec_fundamentals({"facts": {"us-gaap": gaap}})
    assert df["revenue"].notna().all() and len(df) == 4          # recent years are not lost after the switch
    assert (df["total_liabilities"] == 300).all()                 # assets - equity when "Liabilities" is not tagged


def test_hk_announcement_fills_fields_yahoo_is_missing():
    yahoo = pd.DataFrame([{"period_end": pd.Timestamp(f"{y}-12-31"), "ptype": "FY", "months": "12M",
                           "available": pd.Timestamp(f"{y + 1}-03-20"), "currency": "HKD", "source": "Yahoo Finance",
                           **{f: np.nan for f in F.FIELDS}, "net_income": 10.0 * y, "total_assets": 1000.0} for y in (2023, 2024, 2025)])
    pdf = [{"period_end": pd.Timestamp(f"{y}-12-31"), "available": pd.Timestamp(f"{y + 1}-03-20"), "currency": "HKD",
            "net_income": 10.0 * y, "total_assets": 1000.0, "revenue": 50.0 * y} for y in (2022, 2023, 2024, 2025)]
    out, info = F.merge_hk_pdf_history(yahoo, pdf)
    fy = out[out["ptype"] == "FY"].sort_values("period_end")
    assert info["accepted"] and info["pdf_values_filled"] == 3 and info["pdf_years_added"] == 1
    assert fy["revenue"].notna().all()


def test_hk_announcement_fills_only_years_that_agree_with_yahoo():
    yahoo = pd.DataFrame([{"period_end": pd.Timestamp(f"{y}-12-31"), "ptype": "FY", "months": "12M",
                           "available": pd.Timestamp(f"{y + 1}-03-20"), "currency": "HKD", "source": "Yahoo Finance",
                           **{f: np.nan for f in F.FIELDS}, "net_income": 10.0 * y, "total_assets": 1000.0} for y in (2023, 2024, 2025)])
    pdf = [{"period_end": pd.Timestamp(f"{y}-12-31"), "available": pd.Timestamp(f"{y + 1}-03-20"), "currency": "HKD",
            "net_income": 10.0 * y * (1.2 if y == 2024 else 1.0), "total_assets": 1000.0, "revenue": 50.0 * y}
           for y in (2022, 2023, 2024, 2025)]
    out, info = F.merge_hk_pdf_history(yahoo, pdf)
    fy = out[out["ptype"] == "FY"].sort_values("period_end")
    # 2024's parsed profit is 20% off Yahoo's, so that year is not trusted, and no older year is added
    assert not info["accepted"] and info["pdf_years_checked"] == 3 and info["pdf_years_matched"] == 2
    assert info["pdf_values_filled"] == 2 and info["pdf_years_added"] == 0 and len(fy) == 3
    assert list(fy["revenue"].notna()) == [True, False, True]


def test_ewma_filter_gives_unit_scale_shocks_and_short_tail_fit():
    rng = np.random.default_rng(2)
    vol = np.repeat([0.01, 0.03, 0.015], 150)
    r = rng.standard_t(5, len(vol)) * vol / np.sqrt(5 / 3)
    f = VOL.ewma_filtered(r)
    assert f["ok"] and 0.7 < np.std(f["std_resid"]) < 1.4
    evt = VOL.evt_tail(f["std_resid"])       # about 420 points: the shorter-history tail fit applies
    assert evt["ok"] and evt["es_0.99"] > evt["var_0.99"] > 0


def test_implied_beta_model_wins_when_market_volatility_follows_the_index():
    rng = np.random.default_rng(4)
    n = 1500
    idx = pd.bdate_range("2020-01-01", periods=n)
    vix = pd.Series(np.clip(0.18 + 0.08 * np.sin(np.arange(n) / 60) + rng.normal(0, 0.01, n), 0.08, 0.6), index=idx, name="VIX")
    m = pd.Series(rng.normal(0, 1, n) * vix.shift(1).bfill().values / np.sqrt(252), index=idx)
    r = pd.Series(1.3 * m.values + rng.normal(0, 0.008, n), index=idx)
    ib = VOL.implied_beta_variance(r, m, vix)
    assert ib["ok"] and abs(ib["beta"] - 1.3) < 0.15 and ib["index_name"] == "VIX"
    assert np.isfinite(ib["series"][-500:]).all()
    oos = VOL.oos_variance_forecasts(r.values, None, 500, extra={"vix_beta": ib["series"]})
    w = VOL.combination_weights({k: VOL.qlike(v, oos["returns"] ** 2) for k, v in oos["forecasts"].items()})
    assert max(w, key=w.get) == "vix_beta"


def test_volatility_test_uses_one_year_when_history_is_short():
    rng = np.random.default_rng(1)
    r = rng.normal(0, 0.015, 900)   # about 3.5 years: not enough for a two-year hold-out
    out = VOL.oos_variance_forecasts(r, None, 500)
    assert out["ok"] and len(out["returns"]) == 250


def test_bank_standard_models():
    from engine.equations import quality as Q
    from engine.equations import stress as STRESS
    # Merton / KMV: more debt or more volatility -> closer to default
    safe = Q.merton_distance_to_default(3e12, 0.28, 1e11, 0.045)
    risky = Q.merton_distance_to_default(2e9, 0.9, 6e9, 0.045)
    assert safe["ok"] and risky["ok"] and safe["dd"] > 5 > risky["dd"] and risky["pd"] > safe["pd"]
    # the solved asset value satisfies the option equation E = V N(d1) - F e^-r N(d2)
    from scipy.stats import norm
    V, sV, F = risky["asset_value"], risky["asset_vol"], 6e9
    d1 = (np.log(V / F) + (0.045 + 0.5 * sV**2)) / sV
    assert abs(V * norm.cdf(d1) - F * np.exp(-0.045) * norm.cdf(d1 - sV) - 2e9) / 2e9 < 1e-4
    # stress tests: actual return when listed, beta estimate when not
    idx = pd.bdate_range("2006-01-02", "2023-12-29")
    mkt = pd.Series(0.0, index=idx)
    mkt[(idx > "2007-10-09") & (idx <= "2009-03-09")] = np.log(0.43) / (((idx > "2007-10-09") & (idx <= "2009-03-09")).sum())
    px = pd.Series(np.exp(np.cumsum(mkt.values * 1.2)), index=idx) * 50
    out = {x["scenario"]: x for x in STRESS.stress_tests(px, mkt, 1.2, "US")}
    gfc = out["2008-09 global financial crisis"]
    assert gfc["kind"] == "actual" and abs(gfc["market"] + 0.57) < 0.01 and gfc["this"] < gfc["market"]
    young = STRESS.stress_tests(px[px.index > "2015-01-01"], mkt, 1.2, "US")
    assert {x["scenario"]: x for x in young}["2008-09 global financial crisis"]["kind"].startswith("estimated")


def test_signal_selection_guards_against_survivorship():
    """Size/illiquidity are never selected, and a signal pointing against published research is rejected."""
    import numpy as np
    import pandas as pd
    from engine.pipeline import models as M

    rng = np.random.default_rng(3)
    rows = []
    for d in pd.date_range("2005-01-31", periods=150, freq="ME"):
        z = rng.uniform(-0.5, 0.5, size=(60, 3))
        y = 0.4 * z[:, 0] + 0.4 * z[:, 1] + 0.4 * z[:, 2] + rng.normal(0, 0.3, 60)
        for i in range(60):
            rows.append({"date": d, "z_log_mcap": z[i, 0], "z_vol_yz_3m": z[i, 1], "z_bm": z[i, 2], "y": y[i]})
    train = pd.DataFrame(rows)
    chosen, table = M.select_signals(train, features=["log_mcap", "vol_yz_3m", "bm"], nw_lags=2)
    assert chosen == ["bm"]                                   # value, in the direction research expects
    assert table["log_mcap"]["excluded"] == "survivorship"    # size is switched off
    assert table["vol_yz_3m"]["excluded"] == "wrong sign"     # high volatility "predicting" higher returns: rejected


def test_long_short_ignores_months_without_a_real_ranking():
    """When no signal passes, every forecast is equal; such months must not produce a 'strategy' return."""
    import numpy as np
    import pandas as pd
    from engine.pipeline import models as M

    rng = np.random.default_rng(5)
    rows = []
    for i, d in enumerate(pd.date_range("2015-01-31", periods=30, freq="ME")):
        for k in range(60):
            pred = 0.0 if i < 20 else rng.normal()          # first 20 months: no ranking at all
            rows.append({"date": d, "combo": pred, "y1": rng.normal(0, 0.05)})
    ls = M._long_short(pd.DataFrame(rows), "combo")
    assert len(ls) == 10                                    # only the 10 months with real forecasts count


CKH_EXCERPT = """Consolidated Income Statement
for the year ended 31 December 2023
2023 # 2023 2022
US$ million Note HK$ million HK$ million
 35,330 Revenue 4, 5 275,575 262,497
(13,556) Cost of inventories sold 7 (105,739) (101,724)
 (5,029) Staff costs (39,226) (37,170)
 (5,139) Depreciation and amortisation 7 (40,083) (39,788)
 (6,166) Other expenses and losses 7 (48,095) (55,727)
265 Other income and gains 7 2,067 28,180
1,044 Associated companies 8,138 11,822
1,024 Joint ventures 7,990 7,422
(1,568) Interest expenses and other finance costs 8 (12,227) (9,052)
4,258 Profit before tax 33,212 51,933
(528) Current tax 9 (4,119) (5,435)
3,873 Profit after tax 30,209 43,659
(860) perpetual capital securities (6,709) (6,979)
3,013 Profit attributable to ordinary shareholders 23,500 36,680
\f Consolidated Statement of Cash Flows
for the year ended 31 December 2023
2023 # 2023 2022
US$ million Note HK$ million HK$ million
 9,669 and other finance costs, tax paid and changes in working capital 34 (a) 75,416 73,897
 (1,549) Interest expenses and other finance costs paid (net of capitalisation) (12,083) (9,051)
 (504) Tax paid (3,931) (3,552)
 (1,022) Changes in working capital 34 (b) (7,965) (4,580)
 6,594 Net cash from operating activities 51,437 56,714
 (2,778) Purchase of fixed assets (21,670) (23,885)
 (251) Additions to telecommunications licences (1,956) (160)
 (1,395) Dividends paid to ordinary shareholders (10,885) (10,353)
 (602) Dividends paid to non-controlling interests (4,694) (4,816)
"""


def test_hk_parser_reads_statements_with_a_us_dollar_column_in_front():
    """CK Hutchison-style layout (HKEXnews, public): a US$ convenience column before each label, two note numbers."""
    from engine.data import hkex
    st = hkex.parse_statements(CKH_EXCERPT)
    cur, pri = st["current"], st["prior"]
    assert cur["revenue"] == 275_575e6 and pri["revenue"] == 262_497e6        # not the US$ 35,330 in front
    assert cur["net_income"] == 23_500e6 and pri["net_income"] == 36_680e6
    assert cur["pretax_income"] == 33_212e6 and cur["cfo"] == 51_437e6 and cur["capex"] == 21_670e6
    assert st["currency"] == "HKD"


def test_hk_merge_checks_only_against_yahoos_own_years():
    # last night's copy holds a year earlier added from an announcement: it must not "confirm" the same announcement
    base = pd.DataFrame([{"period_end": pd.Timestamp("2022-12-31"), "ptype": "FY", "months": "12M", "available": pd.Timestamp("2023-03-20"),
                          "currency": "HKD", "source": "HKEX results announcement (parsed)", **{f: np.nan for f in F.FIELDS},
                          "net_income": 100.0, "revenue": 900.0}])
    pdf = [{"period_end": pd.Timestamp("2022-12-31"), "available": pd.Timestamp("2023-03-20"), "currency": "HKD",
            "net_income": 100.0, "revenue": 900.0}]
    _, info = F.merge_hk_pdf_history(base, pdf)
    assert info["pdf_years_checked"] == 0 and not info["accepted"]


def test_empty_yahoo_statements_are_counted_and_not_kept_in_the_cache():
    class FakeHttp:
        forgotten = []

        def get_json(self, url, params=None, **kw):
            types = params["type"].split(",")
            return {"timeseries": {"result": [{"meta": {"type": [t]}} for t in types]}}   # every type, no figures

        def forget(self, url, params=None):
            self.forgotten.append(url)

    h = FakeHttp()
    F._DIAG.clear()
    df = F.yahoo_fundamentals(h, "0001.HK", "HK")
    assert df.empty and len(h.forgotten) == 2
    assert F._DIAG["HK_annual_empty"] == 1 and F._DIAG["HK_quarterly_empty"] == 1


def test_sec_profit_and_share_count_fallbacks():
    """Mastercard-style filing: only 'ProfitLoss' (with a minority share) and no cover-page share count."""
    def flows(tag, years, val, unit="USD"):
        return {tag: {"units": {unit: [{"start": f"{y}-01-01", "end": f"{y}-12-31", "val": val, "form": "10-K",
                                        "filed": f"{y + 1}-02-10"} for y in years]}}}

    def stock(tag, years, val, unit="USD"):
        return {tag: {"units": {unit: [{"end": f"{y}-12-31", "val": val, "form": "10-K", "filed": f"{y + 1}-02-10"} for y in years]}}}

    gaap = {**flows("Revenues", [2024, 2025], 30e9), **flows("ProfitLoss", [2024, 2025], 15.0e9),
            **flows("NetIncomeLossAttributableToNoncontrollingInterest", [2024, 2025], 0.1e9),
            **flows("WeightedAverageNumberOfDilutedSharesOutstanding", [2024, 2025], 915e6, "shares"),
            **stock("Assets", [2024, 2025], 50e9)}
    dei = {"EntityCommonStockSharesOutstanding": {"units": {"shares": [{"end": "2010-02-11", "val": 110e6, "form": "10-K",
                                                                       "filed": "2010-02-18"}]}}}
    df = F.sec_fundamentals({"facts": {"us-gaap": gaap, "dei": dei}})
    fy = df[df["ptype"] == "FY"].sort_values("period_end")
    assert list(fy["net_income"]) == [14.9e9, 14.9e9]                 # profit minus the minority holders' share
    assert list(fy["shares_outstanding"]) == [915e6, 915e6]           # not the 2010 cover-page count


def test_sec_predecessor_history_is_merged():
    old = {"facts": {"us-gaap": {"Revenues": {"units": {"USD": [{"start": "2024-01-01", "end": "2024-12-31", "val": 1.0,
                                                                  "form": "10-K", "filed": "2025-02-20"}]}}}}}
    new = {"facts": {"us-gaap": {"Revenues": {"units": {"USD": [{"start": "2026-04-01", "end": "2026-06-30", "val": 2.0,
                                                                  "form": "10-Q", "filed": "2026-08-01"}]}}}}}
    m = F._merge_facts(old, new)
    assert len(m["facts"]["us-gaap"]["Revenues"]["units"]["USD"]) == 2
    df = F.sec_fundamentals(m)
    assert set(df["ptype"]) == {"FY", "I"}


def _flows(tag, years, val, unit="USD", form="10-K"):
    return {tag: {"units": {unit: [{"start": f"{y}-01-01", "end": f"{y}-12-31", "val": val, "form": form,
                                    "filed": f"{y + 1}-03-10"} for y in years]}}}


def test_sec_uses_both_taxonomies_period_by_period():
    """Agnico Eagle / Banco de Chile: an old US-GAAP 'ProfitLoss' ending in 2013 must not hide the IFRS one."""
    gaap = {**_flows("ProfitLoss", [2012, 2013], 1.0, form="20-F")}
    ifrs = {**_flows("Revenue", [2023, 2024, 2025], 8.0, form="40-F"), **_flows("ProfitLoss", [2023, 2024, 2025], 2.0, form="40-F")}
    df = F.sec_fundamentals({"facts": {"us-gaap": gaap, "ifrs-full": ifrs}})
    fy = df[df["ptype"] == "FY"].set_index("period_end")
    assert fy.loc["2025-12-31", "net_income"] == 2.0 and fy.loc["2013-12-31", "net_income"] == 1.0


def test_sec_keeps_one_currency_after_a_switch():
    """Diageo: pounds until 2023, dollars (with restated 2023) since; only the latest currency is used."""
    ifrs = {"Revenue": {"units": {"GBP": [{"start": f"{y}-07-01", "end": f"{y + 1}-06-30", "val": 15.0, "form": "20-F", "filed": f"{y + 1}-08-01"} for y in (2020, 2021, 2022)],
                                  "USD": [{"start": f"{y}-07-01", "end": f"{y + 1}-06-30", "val": 20.0, "form": "20-F", "filed": f"{y + 1}-08-01"} for y in (2022, 2023, 2024)]}},
            "ProfitLossAttributableToOrdinaryEquityHoldersOfParentEntity": {"units": {
                "GBP": [{"start": f"{y}-07-01", "end": f"{y + 1}-06-30", "val": 3.0, "form": "20-F", "filed": f"{y + 1}-08-01"} for y in (2019, 2020, 2021, 2022)],
                "USD": [{"start": f"{y}-07-01", "end": f"{y + 1}-06-30", "val": 4.0, "form": "20-F", "filed": f"{y + 1}-08-01"} for y in (2022, 2023, 2024)]}}}
    df = F.sec_fundamentals({"facts": {"ifrs-full": ifrs}})
    fy = df[df["ptype"] == "FY"].sort_values("period_end")
    assert [str(pd.Timestamp(d).date()) for d in fy["period_end"]] == ["2023-06-30", "2024-06-30", "2025-06-30"]
    assert list(fy["revenue"]) == [20.0] * 3 and list(fy["net_income"]) == [4.0] * 3     # never pounds and dollars mixed


def test_sec_profit_from_pretax_minus_tax_as_last_resort():
    ifrs = {**_flows("Revenue", [2024, 2025], 30.0, "EUR", "20-F"), **_flows("ProfitLossBeforeTax", [2024, 2025], 6.0, "EUR", "20-F"),
            **_flows("IncomeTaxExpenseContinuingOperations", [2024, 2025], 1.5, "EUR", "20-F"),
            **_flows("ProfitLossAttributableToNoncontrollingInterests", [2025], 0.5, "EUR", "20-F")}
    df = F.sec_fundamentals({"facts": {"ifrs-full": ifrs}})
    fy = df[df["ptype"] == "FY"].set_index("period_end")
    assert fy.loc["2024-12-31", "net_income"] == 4.5 and fy.loc["2025-12-31", "net_income"] == 4.0


def test_hk_revenue_line_wordings():
    from engine.data import hkex as H
    assert H._split_line("Turnover 3 & 4 1,234 5,678") == ("turnover", [4.0, 1234.0, 5678.0])   # last two are the years
    assert H._split_line("Revenue (note) 40,252 37,600")[0] == "revenue"
    assert H._split_line("1. Total operating revenue 1,234.5 1,100.2")[0] == "total operating revenue"
    assert H._split_line("I. Total operating revenue 1,234 1,100")[0] == "total operating revenue"
    import re
    rx = dict(H._FIELDS["income"])["revenue"]
    assert all(re.search(rx, x) for x in ("turnover", "revenue", "total operating revenue", "net revenues"))
    assert not re.search(rx, "other revenue") and not re.search(rx, "operating revenue costs")
