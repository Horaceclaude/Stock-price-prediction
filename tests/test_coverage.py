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
