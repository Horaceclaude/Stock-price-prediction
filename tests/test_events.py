"""Eq 75-77: results-date calendar, announcement-day variance and report growth."""
import numpy as np
import pandas as pd
import pytest

from engine.equations import events as EV


def test_next_results_date_follows_last_years_calendar():
    dates = ["2024-03-20", "2024-08-14", "2025-03-19", "2025-08-13"]
    nxt = EV.next_results_date(dates, "2025-12-01")
    assert nxt == pd.Timestamp("2026-03-18")  # one year (364 days) after 2025-03-19
    assert EV.days_to_next_results(dates, "2026-03-10") == 8


def test_event_variance_detects_bigger_moves_on_results_days():
    rng = np.random.default_rng(0)
    idx = pd.bdate_range("2020-01-01", periods=1200)
    r = pd.Series(rng.normal(0, 0.01, len(idx)), index=idx)
    events = idx[::63][2:]
    for d in events:
        r.loc[d] += rng.choice([-1, 1]) * 0.06
    out = EV.event_variance(r, events)
    assert out["ok"] and out["ratio"] > 5 and out["jump_var"] > 0.002


def test_growth_table():
    f = pd.DataFrame([
        dict(period_end="2023-12-31", available="2024-03-01", ptype="FY", months="12M", revenue=100.0, net_income=10.0,
             gross_profit=40.0, shares_outstanding=100.0),
        dict(period_end="2024-12-31", available="2025-03-01", ptype="FY", months="12M", revenue=120.0, net_income=15.0,
             gross_profit=54.0, shares_outstanding=110.0),
    ])
    g = EV.growth_table(f)
    assert len(g) == 1
    row = g.iloc[0]
    assert row["rev_growth"] == pytest.approx(0.2) and row["earn_growth"] == pytest.approx(0.5)
    assert row["margin_chg"] == pytest.approx(0.05) and row["net_issuance"] == pytest.approx(np.log(1.1))


def test_event_variance_is_unbiased_without_an_effect():
    rng = np.random.default_rng(1)
    idx = pd.bdate_range("2015-01-01", periods=2500)
    r = pd.Series(rng.standard_t(4, len(idx)) * 0.01, index=idx)
    ratios = [EV.event_variance(r, idx[k::63])["ratio"] for k in range(5, 60, 6)]
    assert 0.75 < np.mean(ratios) < 1.25


def test_etf_universe_parsers():
    from engine.data.universe import hk_etf_category, hk_li_leverage, us_etfs
    assert hk_li_leverage("FL2 CSOP HSI") == 2.0 and hk_li_leverage("FI CSOP HSI") == -1.0
    assert hk_li_leverage("XI2CSOPHSTECH") == -2.0 and hk_li_leverage("XLQCSOPKIOXIA") is None
    assert hk_etf_category("TRACKER FUND").startswith("Hong Kong large companies")
    assert hk_etf_category("CSOP HS TECH") == "Hang Seng TECH" and hk_etf_category("CSOP A50 ETF") == "China A-shares"
    assert hk_etf_category("CSOPNVDA", single_stock=True) == "Single stock: NVIDIA"
    # covered-call funds are not plain index funds ("A GX HSICC" used to read as a Hang Seng Index tracker)
    assert hk_etf_category("A GX HSICC") == "Covered-call (option income) on Hong Kong large companies (Hang Seng Index)"
    assert hk_etf_category("A GXS&P500CC").startswith("Covered-call") and not hk_etf_category("CSOP USD MM ACC").startswith("Covered")
    u = us_etfs()
    assert u["symbol"].is_unique and set(u.loc[u.symbol == "SQQQ", "leverage"]) == {-3.0}
    assert not u.loc[u.symbol == "SPY", "leveraged_inverse"].iloc[0]


def test_covered_call_funds_are_flagged_and_not_suggested():
    from engine.pipeline import allocate as AL

    def res(sid, **etf):
        return {"id": sid, "market": "HK", "stale_days": 0, "scorecard": {"rating": "Buy"},
                "sizing_inputs": {"adv_value": 1e12}, "is_etf": True, "etf": {"leveraged_inverse": False, **etf}}
    picks = {r["id"] for r in AL.eligible([res("HK:2800"), res("HK:3419", covered_call=True)], "HK")}
    assert picks == {"HK:2800"}
