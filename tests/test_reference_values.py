"""Every core formula against a published worked example or an independent recomputation.

Sources: Hull, "Options, Futures, and Other Derivatives" (Black-Scholes example 15.6; Merton credit example 24.x);
Altman (1968, 2000); Beneish (1999); Piotroski (2000); Jorion, "Value at Risk" (Kupiec test);
Lo & MacKinlay (1988); Corwin & Schultz (2012); Yang & Zhang (2000); Bailey & Lopez de Prado (2012, 2014);
Damodaran (implied equity risk premium); McKinsey "Valuation" (value-driver formula)."""
import numpy as np
import pandas as pd
import pytest
from scipy import stats

from engine.equations import evaluation, factors, quality, returns, simulation, sizing, valuation, volatility, microstructure


# ---------------------------------------------------------------- options and credit
def test_black_scholes_hull_example():
    # Hull: S=42, K=40, r=10%, sigma=20%, T=0.5 -> c = 4.76, p = 0.81
    c = simulation.bsm_price(42, 40, 0.5, 0.10, 0.20, call=True)
    p = simulation.bsm_price(42, 40, 0.5, 0.10, 0.20, call=False)
    assert c == pytest.approx(4.76, abs=0.005) and p == pytest.approx(0.81, abs=0.005)
    assert c - p == pytest.approx(42 - 40 * np.exp(-0.05), rel=1e-12)            # put-call parity
    assert simulation.implied_vol(c, 42, 40, 0.5, 0.10) == pytest.approx(0.20, abs=1e-6)


def test_merton_hull_example():
    # Hull: equity 3, equity volatility 80%, debt 10 due in 1 year, r = 5% -> V = 12.40, sigma_V = 21.23%,
    # risk-neutral default probability N(-d2) = 12.7%
    m = quality.merton_distance_to_default(3.0, 0.80, 10.0, 0.05, 1.0)
    assert m["asset_value"] == pytest.approx(12.40, abs=0.01) and m["asset_vol"] == pytest.approx(0.2123, abs=0.0005)
    assert m["pd"] == pytest.approx(0.127, abs=0.001)


# ---------------------------------------------------------------- accounting scores
def test_altman_z_by_hand():
    cur = {"total_assets": 1000.0, "total_liabilities": 400.0, "current_assets": 500.0, "current_liabilities": 300.0,
           "retained_earnings": 200.0, "operating_income": 150.0, "revenue": 1200.0, "equity": 600.0}
    z = quality.altman_z(cur, 900.0, manufacturer=True)
    expect = 1.2 * 0.2 + 1.4 * 0.2 + 3.3 * 0.15 + 0.6 * 900 / 400 + 1.0 * 1.2
    assert z["z"] == pytest.approx(expect) and z["zone"] == "safe"
    z2 = quality.altman_z(cur, np.nan, manufacturer=False)
    assert z2["z"] == pytest.approx(6.56 * 0.2 + 3.26 * 0.2 + 6.72 * 0.15 + 1.05 * 600 / 400)
    missing = dict(cur)
    missing.pop("retained_earnings")
    assert np.isnan(quality.altman_z(missing, 900.0, True)["z"])           # no silent zero


def test_beneish_neutral_firm_is_minus_2_48():
    # every index equal to 1 and no accruals: M = -4.84 + 0.92 + 0.528 + 0.404 + 0.892 + 0.115 - 0.172 - 0.327 = -2.48
    year = {"revenue": 100.0, "receivables": 10.0, "gross_profit": 40.0, "total_assets": 200.0, "current_assets": 80.0,
            "ppe": 60.0, "da": 6.0, "sga": 20.0, "net_income": 10.0, "cfo": 10.0, "current_liabilities": 50.0,
            "long_term_debt": 30.0, "total_debt": 45.0}
    b = quality.beneish_m(year, dict(year))
    assert b["m"] == pytest.approx(-2.48, abs=1e-9) and b["flag"] is False and b["n_components"] == 8


def test_piotroski_uses_beginning_of_year_assets():
    y0 = {"total_assets": 50.0}
    y1 = {"total_assets": 100.0, "net_income": 5.0, "cfo": 8.0, "long_term_debt": 30.0, "current_assets": 40.0,
          "current_liabilities": 30.0, "shares_outstanding": 100.0, "revenue": 100.0, "gross_profit": 30.0}
    y2 = {"total_assets": 200.0, "net_income": 9.0, "cfo": 12.0, "long_term_debt": 40.0, "current_assets": 90.0,
          "current_liabilities": 50.0, "shares_outstanding": 100.0, "revenue": 190.0, "gross_profit": 60.0}
    f = quality.piotroski_f(y2, y1, y0)
    # ROA = 9/100 = 9% vs 5/50 = 10% (falling); with year-end assets it would look like 4.5% vs 5% (also falling),
    # but asset turnover 190/100 = 1.9 vs 100/50 = 2.0 falls only on the beginning-of-year basis
    assert f["assets_basis"] == "beginning of year"
    assert f["tests"]["roa_improving"] is False and f["tests"]["asset_turnover_rising"] is False
    # leverage: 40 / avg(200,100) = 0.267 vs 30 / avg(100,50) = 0.4 -> falling
    assert f["tests"]["leverage_falling"] is True and f["n_tests"] == 9


# ---------------------------------------------------------------- risk
def test_normal_var_es_known_values():
    v = simulation.var_es_normal(0.0, 1.0, 0.99)
    assert v["var"] == pytest.approx(2.326348, abs=1e-6) and v["es"] == pytest.approx(2.665214, abs=1e-6)
    v975 = simulation.var_es_normal(0.0, 1.0, 0.975)
    assert v975["es"] == pytest.approx(2.337803, abs=1e-6)            # Basel FRTB ES 97.5% ~ VaR 99%


def test_kupiec_jorion_style_example():
    # 10 exceptions in 250 days at 99%: LR = 12.96, rejected
    k = evaluation.kupiec_pof(250, 10, 0.01)
    assert k["lr"] == pytest.approx(12.955, abs=0.01) and not k["pass"]


def test_sample_var_es_and_drawdown():
    x = -np.arange(1, 101) / 100.0          # losses 1%..100%
    v = simulation.var_es_from_sample(x, 0.95)
    assert v["var"] == pytest.approx(-np.quantile(x, 0.05)) and v["es"] == pytest.approx(-x[x <= np.quantile(x, 0.05)].mean())
    assert returns.max_drawdown([100, 120, 90, 130, 65]) == pytest.approx(65 / 130 - 1)


# ---------------------------------------------------------------- volatility and liquidity, recomputed independently
def test_yang_zhang_matches_independent_computation():
    rng = np.random.default_rng(4)
    c = 100 * np.exp(np.cumsum(rng.normal(0, 0.01, 300)))
    o = c * np.exp(rng.normal(0, 0.003, 300))
    h = np.maximum(o, c) * np.exp(np.abs(rng.normal(0, 0.004, 300)))
    lo = np.minimum(o, c) * np.exp(-np.abs(rng.normal(0, 0.004, 300)))
    n = 299
    on = np.log(o[1:] / c[:-1]); oc = np.log(c[1:] / o[1:])
    rs = np.log(h[1:] / c[1:]) * np.log(h[1:] / o[1:]) + np.log(lo[1:] / c[1:]) * np.log(lo[1:] / o[1:])
    k = 0.34 / (1.34 + (n + 1) / (n - 1))
    expect = np.sqrt((np.var(on, ddof=1) + k * np.var(oc, ddof=1) + (1 - k) * rs.mean()) * 252)
    assert volatility.yang_zhang(o, h, lo, c) == pytest.approx(expect, rel=1e-12)


def test_corwin_schultz_two_day_formula():
    h = pd.Series([101.0, 102.0]); lo = pd.Series([99.0, 100.0]); c = pd.Series([100.0, 101.0])
    s = microstructure.corwin_schultz(h, lo, c).iloc[1]
    b = np.log(102 / 100) ** 2 + np.log(101 / 99) ** 2
    g = np.log(102 / 99) ** 2
    k = 3 - 2 * np.sqrt(2)
    a = (np.sqrt(2 * b) - np.sqrt(b)) / k - np.sqrt(g / k)
    assert s == pytest.approx(max(2 * (np.exp(a) - 1) / (1 + np.exp(a)), 0.0), abs=1e-12)


def test_ewma_recursion_and_amihud():
    r = np.r_[np.full(30, 0.01), 0.05]
    s2 = np.var(np.full(30, 0.01))
    assert volatility.ewma_variance(r) == pytest.approx(0.94 * s2 + 0.06 * 0.05**2)
    assert returns.amihud_illiquidity([0.02, -0.01] * 10, [1e6, 2e6] * 10) == pytest.approx((0.02 / 1e6 + 0.01 / 2e6) / 2 * 1e6)


def test_variance_ratio_is_one_for_alternating_free_iid_and_below_one_for_reversal():
    rng = np.random.default_rng(1)
    iid = returns.variance_ratio(rng.normal(0, 1, 5000), 5)
    alt = returns.variance_ratio(np.tile([1.0, -1.0], 500) + rng.normal(0, 0.01, 1000), 2)
    assert abs(iid["vr"] - 1) < 0.08 and alt["vr"] < 0.1


# ---------------------------------------------------------------- valuation
def test_gordon_wacc_capm_and_value_driver():
    assert valuation.gordon(100, 0.09, 0.03) == pytest.approx(100 / 0.06)
    assert valuation.wacc(60, 40, 0.10, 0.05, 0.25) == pytest.approx(0.6 * 0.10 + 0.4 * 0.05 * 0.75)
    assert factors.capm(0.04, 1.2, 0.05) == pytest.approx(0.10)
    # McKinsey's key value driver: Value = NOPAT_1 (1 - g / RONIC) / (WACC - g) when everything is constant
    vd = valuation.value_driver_dcf(100.0, 0.15, 0.09, 0.03, 0.03, 0.15, years=10)
    assert vd["ev"] == pytest.approx(100 * 1.03 * (1 - 0.03 / 0.15) / (0.09 - 0.03), rel=1e-9)


def test_implied_erp_flat_growth_closed_form():
    # with one growth rate g throughout, 1 = cy (1+g) / (r - g)  ->  r = cy (1+g) + g
    out = valuation.implied_erp(0.04, 0.03, 0.03, 0.045)
    assert out["r"] == pytest.approx(0.04 * 1.03 + 0.03, abs=1e-9) and out["erp"] == pytest.approx(0.04 * 1.03 + 0.03 - 0.045, abs=1e-9)


# ---------------------------------------------------------------- statistics
def test_probabilistic_and_deflated_sharpe_formulas():
    psr = evaluation.probabilistic_sharpe(0.1, 0.0, 251, 0.0, 3.0)
    assert psr == pytest.approx(stats.norm.cdf(0.1 * np.sqrt(250) / np.sqrt(1 + 0.25 * 0.01 * 2)), abs=1e-12)
    rng = np.random.default_rng(3)
    r = rng.normal(0.001, 0.01, 1000)
    trials = rng.normal(0.0, 0.03, 50)
    d = evaluation.deflated_sharpe(r, trials)
    g = 0.5772156649015329
    sr0 = np.std(trials, ddof=1) * ((1 - g) * stats.norm.ppf(1 - 1 / 50) + g * stats.norm.ppf(1 - 1 / (50 * np.e)))
    assert d["sr0"] == pytest.approx(sr0, rel=1e-12)


def test_newey_west_without_lags_is_the_plain_variance_of_the_mean():
    x = np.array([1.0, 3.0, 2.0, 5.0, 4.0])
    assert evaluation.newey_west_var_of_mean(x, 0) == pytest.approx(np.var(x) / len(x))


def test_kelly_and_blume():
    assert sizing.kelly_fraction(0.06, 0.04) == pytest.approx(1.5)
    rng = np.random.default_rng(2)
    m = rng.normal(0, 0.01, 500)
    s = 1.5 * m + rng.normal(0, 0.005, 500)
    b = factors.beta_blume(s, m)
    assert b["beta_adj"] == pytest.approx(0.67 * b["beta_raw"] + 0.33) and abs(b["beta_raw"] - 1.5) < 0.05
