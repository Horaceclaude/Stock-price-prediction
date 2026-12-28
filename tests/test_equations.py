"""Unit tests: each equation is checked against a textbook value or a simulation with known truth."""
import math

import numpy as np
import pandas as pd
import pytest

from engine.equations import (combine, evaluation, factors, quality, returns, simulation, sizing,
                              text_signals, timeseries, valuation, volatility)

RNG = np.random.default_rng(42)


def gbm_ohlc(n=1500, sigma=0.3, seed=1):
    rng = np.random.default_rng(seed)
    steps = 390
    dt = 1 / 252 / steps
    logp = np.cumsum(rng.normal(0, sigma * np.sqrt(dt), n * steps)).reshape(n, steps) + np.log(100)
    o = np.exp(logp[:, 0]); c = np.exp(logp[:, -1])
    h = np.exp(logp.max(axis=1)); lo = np.exp(logp.min(axis=1))
    return o, h, lo, c


# --- Eq 1-3, 18, 30, 34, 35
def test_log_returns_and_momentum():
    p = pd.Series([100, 110, 121.0])
    r = returns.log_returns(p)
    assert np.allclose(r.values, np.log(1.1))
    prices = pd.Series(np.linspace(100, 200, 300))
    assert returns.momentum_12_1(prices) == pytest.approx(prices.iloc[-22] / prices.iloc[-253] - 1)
    assert returns.short_term_reversal(prices) < 0


def test_variance_ratio_random_walk_vs_trend():
    rw = RNG.normal(0, 0.01, 3000)
    assert abs(returns.variance_ratio(rw, 10)["vr"] - 1) < 0.15
    ar = np.zeros(3000)
    e = RNG.normal(0, 0.01, 3000)
    for t in range(1, 3000):
        ar[t] = 0.3 * ar[t - 1] + e[t]
    assert returns.variance_ratio(ar, 10)["vr"] > 1.3


def test_variance_ratio_statistic_has_the_size_of_a_normal_one():
    """Lo and MacKinlay: for a random walk z* is standard normal, whatever the volatility does; so about 95% of random walks are called random
    (until Dec 25, 2026 the square root of n was missing and every one of 1,144 securities was), and a series that trends is found."""
    rng = np.random.default_rng(5)

    def walk(n=1260):      # volatility clusters, tails are fat
        e, v, r = rng.standard_t(6, n) * np.sqrt(4 / 6), 1.0, np.empty(n)
        for t in range(n):
            r[t] = np.sqrt(v) * e[t]
            v = 0.05 + 0.08 * r[t] ** 2 + 0.87 * v
        return r
    z = np.array([returns.variance_ratio(walk(), 5)["z"] for _ in range(300)])
    assert 0.90 < np.mean(np.abs(z) < 1.96) < 0.985 and 0.85 < z.std() < 1.15
    trend = []
    for _ in range(40):
        e = rng.normal(0, 1, 1260)
        for t in range(1, 1260):
            e[t] += 0.2 * e[t - 1]
        trend.append(returns.variance_ratio(e, 5)["pvalue"])
    assert np.mean(np.array(trend) < 0.05) > 0.9


def test_adf_detects_unit_root():
    walk = np.cumsum(RNG.normal(0, 0.01, 800))
    assert returns.adf_test(walk)["unit_root"] is True
    stationary = RNG.normal(0, 0.01, 800)
    assert returns.adf_test(stationary)["unit_root"] is False


def test_sharpe_sortino_and_amihud():
    r = np.r_[np.full(30, 0.02), np.full(30, -0.01)]
    s = returns.sharpe_sortino(r, 0.0, 12)
    assert s["sharpe"] > 0 and s["sortino"] > s["sharpe"]
    assert returns.amihud_illiquidity([0.01] * 20, [1e6] * 20) == pytest.approx(0.01)


# --- Eq 20-22, 44, 45, 47, 48
def test_yang_zhang_recovers_sigma():
    o, h, lo, c = gbm_ohlc(sigma=0.3)
    assert volatility.yang_zhang(o, h, lo, c) == pytest.approx(0.3, rel=0.15)


def test_garch_recovers_parameters():
    n = 4000
    omega, alpha, beta = 2e-6, 0.08, 0.9
    h = omega / (1 - alpha - beta)
    r = np.empty(n)
    for t in range(n):
        r[t] = np.sqrt(h) * RNG.standard_normal()
        h = omega + alpha * r[t] ** 2 + beta * h
    fit = volatility.fit_garch(r, kind="garch", dist="normal")
    assert fit["ok"]
    assert fit["alpha"] == pytest.approx(alpha, abs=0.04)
    assert fit["beta"] == pytest.approx(beta, abs=0.05)
    gjr = volatility.fit_garch(r, kind="gjr", dist="t")
    assert gjr["ok"] and gjr["var_h"] > 0


@pytest.mark.parametrize("seed", [0, 5, 11])
def test_garch_on_a_treasury_bill_fund_gives_a_sane_forecast(seed):
    """A fund that hardly moves (about 0.07% a day, in steps of a cent): the fit once stopped at meaningless parameters and said
    US:BIL would move over a million percent in a year. The forecast has to stay near what the price really did."""
    g, n = np.random.default_rng(seed), 1256
    p = np.round(91.5 + np.cumsum(np.full(n, 0.015) + g.normal(0, 0.006, n)) - 0.31 * (np.arange(n) // 21), 2)
    r = np.diff(np.log(p))
    for kind in ("gjr", "garch"):
        fit = volatility.fit_garch(r, kind=kind)
        assert fit["ok"]
        assert 0.05 < fit["var_h"] / 252 / r.var() < 5 and 0.05 < fit["next_var_daily"] / r.var() < 5


def test_a_garch_forecast_far_above_the_price_is_refused(monkeypatch):
    """a fit whose average forecast is over 25 times the price's own variance is a broken fit, not a forecast"""
    import arch.univariate.base as base

    class Wild:
        def __init__(self, fc):
            self.variance = fc.variance * 1000
    real = base.ARCHModelResult.forecast
    monkeypatch.setattr(base.ARCHModelResult, "forecast", lambda self, *a, **k: Wild(real(self, *a, **k)))
    out = volatility.fit_garch(np.random.default_rng(1).normal(0, 0.01, 1500), kind="garch", dist="normal")
    assert not out["ok"] and "unusable forecast" in out["reason"]


def test_ewma_and_har():
    r = RNG.normal(0, 0.01, 2000)
    assert volatility.ewma_variance(r) == pytest.approx(1e-4, rel=0.6)
    o, h, lo, c = gbm_ohlc(n=1500, sigma=0.25)
    rv = volatility.daily_variance_proxy(o, h, lo, c)
    out = volatility.har_forecast(rv, 252)
    assert np.sqrt(out["var_h"]) == pytest.approx(0.25, rel=0.3)


def test_evt_tail_matches_empirical():
    z = RNG.standard_t(4, 20000) / np.sqrt(2)
    out = volatility.evt_tail(z)
    emp = np.quantile(-z, 0.99)
    assert out["ok"] and out["var_0.99"] == pytest.approx(emp, rel=0.1)
    assert out["es_0.99"] > out["var_0.99"]


# --- Eq 19, 23, 24, 46
def test_arima_runs():
    out = timeseries.arima_forecast(RNG.normal(0.01, 0.05, 120), 12)
    assert out["ok"] and abs(out["mean_h"] - 0.12) < 0.2


def test_kalman_beta():
    m = RNG.normal(0, 0.01, 1000)
    y = 1.5 * m + RNG.normal(0, 0.005, 1000)
    out = timeseries.kalman_beta(pd.Series(y), pd.Series(m))
    assert out["beta_now"] == pytest.approx(1.5, abs=0.2)


def test_ou_half_life():
    out = timeseries.ou_from_ar1(0.5, 1.0)
    assert out["half_life"] == pytest.approx(1.0)
    assert out["closure_1y"] == pytest.approx(0.5)


def test_hamilton_identifies_stress_regime():
    calm = RNG.normal(0.003, 0.01, 300)
    stress = RNG.normal(-0.01, 0.04, 100)
    out = timeseries.hamilton_regimes(np.r_[calm, stress, calm])
    assert out["ok"] and out["sigma"][1] > 2 * out["sigma"][0]


# --- Eq 4-10, 37, 39-41
def test_dcf_equals_gordon_with_constant_growth():
    ev = valuation.dcf_enterprise_value(100, 0.09, 0.03, 0.03, years=10)
    assert ev["ev"] == pytest.approx(100 * 1.03 / (0.09 - 0.03), rel=1e-9)


def test_wacc_and_fcff():
    assert valuation.wacc(60, 40, 0.10, 0.05, 0.25) == pytest.approx(0.6 * 0.10 + 0.4 * 0.05 * 0.75)
    assert valuation.fcff(100, 0.2, 10, 15, 5) == pytest.approx(70)


def test_residual_income_equals_book_when_roe_equals_cost():
    out = valuation.residual_income_value(50, 0.09, 0.09, 0.3, 0.09)
    assert out["value"] == pytest.approx(50)
    assert valuation.residual_income_value(50, 0.2, 0.09, 0.3, 0.09)["value"] > 50


def test_icc_inverts_price():
    p = valuation.icc_price(np.array([0.09]), 20.0, 0.15, 0.10, 0.4)
    r = valuation.implied_cost_of_capital(p, 20.0, 0.15, 0.10, 0.4)
    assert r[0] == pytest.approx(0.09, abs=1e-6)


def test_implied_erp_and_crp():
    out = valuation.implied_erp(0.04, 0.05, 0.03, 0.04)
    assert out["ok"] and 0.03 < out["erp"] < 0.08
    assert valuation.country_risk_premium(0.01, 1.5) == pytest.approx(0.015)
    assert valuation.sustainable_growth(0.2, 0.4) == pytest.approx(0.12)


# --- Eq 11-14, 38, 42, 43
GOOD = dict(total_assets=100, net_income=10, cfo=12, total_debt=20, current_assets=40, current_liabilities=20,
            shares_outstanding=10, revenue=80, gross_profit=40, receivables=10, ppe=30, da=5, sga=10,
            total_liabilities=50, equity=50, retained_earnings=30, operating_income=15)
PREV = dict(total_assets=95, net_income=8, cfo=9, total_debt=25, current_assets=36, current_liabilities=20,
            shares_outstanding=10, revenue=75, gross_profit=36, receivables=9.5, ppe=29, da=5, sga=9.5,
            total_liabilities=50, equity=45, retained_earnings=25, operating_income=13)


def test_piotroski_altman_beneish():
    f = quality.piotroski_f(GOOD, PREV)
    assert f["score"] == 9 and f["n_tests"] == 9
    z = quality.altman_z(GOOD, market_equity=200, manufacturer=True)
    assert z["zone"] == "safe"
    m = quality.beneish_m(GOOD, PREV)
    assert m["n_components"] == 8 and m["flag"] is False


def test_sue_accruals_gp():
    eps = pd.Series([1, 1, 1, 1, 1.1, 1.05, 1.1, 1.08, 1.2, 1.1, 1.15, 1.12, 1.6])
    assert quality.sue(eps, 4, 8) > 2
    assert quality.sloan_accruals(10, 12, 100, 100) == pytest.approx(-0.02)
    assert quality.gross_profitability(80, 40, np.nan, 100) == pytest.approx(0.4)


def test_hvz_fit_recovers_persistence():
    rows = []
    for i in range(150):
        e = RNG.normal(10, 3)
        for yr in range(2010, 2020):
            rows.append(dict(id=i, year=yr, ev=100 + RNG.normal(0, 10), assets=200.0, dividends=2.0, div_payer=1.0,
                             earnings=e, neg_e=float(e < 0), accruals=0.0))
            e = 2 + 0.8 * e + RNG.normal(0, 1)
    fit = quality.hvz_fit(pd.DataFrame(rows))
    assert fit["ok"] and fit["coef"][5] == pytest.approx(0.8, abs=0.1)


# --- Eq 15-17, 36
def test_beta_and_factor_regression():
    m = RNG.normal(0, 0.01, 500)
    y = 0.8 * m + RNG.normal(0, 0.01, 500)
    b = factors.beta_blume(y, m)
    assert b["beta_raw"] == pytest.approx(0.8, abs=0.15)
    assert b["beta_adj"] == pytest.approx(0.67 * b["beta_raw"] + 0.33)
    F = pd.DataFrame({"MKT": m, "SMB": RNG.normal(0, 0.005, 500)})
    out = factors.factor_regression(pd.Series(y), F, 252)
    assert out["loadings"]["MKT"] == pytest.approx(0.8, abs=0.15)
    assert out["ivol_annual"] == pytest.approx(0.01 * np.sqrt(252), rel=0.15)
    assert factors.capm(0.04, 1.2, 0.05) == pytest.approx(0.10)


# --- Eq 25-29
def test_bsm_textbook_value_and_iv_inversion():
    c = simulation.bsm_price(100, 100, 1.0, 0.05, 0.2)
    assert c == pytest.approx(10.4506, abs=1e-3)
    p = simulation.bsm_price(100, 100, 1.0, 0.05, 0.2, call=False)
    assert c - p == pytest.approx(100 - 100 * np.exp(-0.05), abs=1e-8)  # put-call parity
    assert simulation.implied_vol(c, 100, 100, 1.0, 0.05) == pytest.approx(0.2, abs=1e-6)


def test_monte_carlo_matches_targets():
    garch = dict(ok=True, omega=2e-6, alpha=0.06, gamma=0.05, beta=0.9, nu=6.0, next_var_daily=1.5e-4)
    jumps = dict(**{"lambda": 2.0}, mu_j=-0.02, sigma_j=0.04)
    out = simulation.monte_carlo_1y(100, 0.08, 0.30**2, garch=garch, jumps=jumps, n_paths=20000)
    log_tr = np.log1p(out["total_return_sample"])
    assert log_tr.mean() == pytest.approx(0.08, abs=0.005)
    assert log_tr.std() == pytest.approx(0.30, rel=0.02)
    assert out["price_quantiles"]["0.05"] < out["price_quantiles"]["0.5"] < out["price_quantiles"]["0.95"]


def test_gbm_and_var_es():
    q = simulation.gbm_quantiles(100, 0.0, 0.2, 1.0, [0.5])
    assert q["0.5"] == pytest.approx(100)
    v = simulation.var_es_normal(0.0, 0.2, 0.99)
    assert v["var"] == pytest.approx(0.2 * 2.3263, rel=1e-3)
    assert v["es"] == pytest.approx(0.2 * 2.6652, rel=1e-3)


# --- Eq 49-52
def test_text_tone_and_similarity():
    good = "record growth strong improvement profitable " * 60
    bad = "loss impairment decline litigation weak " * 60
    lex = text_signals.load_lexicon()
    assert text_signals.tone(good, lex)["tone"] > 0.9
    assert text_signals.tone(bad, lex)["tone"] < -0.9
    assert text_signals.cosine_similarity(good, good) == pytest.approx(1.0)
    assert text_signals.cosine_similarity(good, bad) < 0.1
    assert text_signals.net_purchase_ratio(300, 100) == pytest.approx(0.5)
    assert text_signals.days_to_cover(1e6, 2e5) == pytest.approx(5)


# --- Eq 31, 32, 53-56
def test_fama_macbeth_and_ic():
    rows = []
    for d in range(60):
        z = RNG.normal(0, 1, 200)
        r = 0.02 * z + RNG.normal(0, 0.1, 200)
        rows += [dict(date=d, z=a, r=b) for a, b in zip(z, r)]
    panel = pd.DataFrame(rows)
    fm = combine.fama_macbeth(panel, ["z"], "r", nw_lags=0)
    assert fm["premium"]["z"] == pytest.approx(0.02, abs=0.005) and fm["t_nw"]["z"] > 3
    ic = combine.ic_summary(combine.ic_series(panel, "z", "r"), nw_lags=0)
    assert ic["mean_ic"] > 0.1 and ic["t_nw"] > 3


def test_black_litterman_single_view():
    out = combine.single_asset_bl(0.05, 0.01, [{"name": "v", "value": 0.15, "slope": 0.5}])
    assert out["mean"] == pytest.approx(0.10)
    none = combine.single_asset_bl(0.05, 0.01, [{"name": "v", "value": 0.15, "slope": 0.0}])
    assert none["mean"] == pytest.approx(0.05)
    w = combine.bates_granger_weights({"a": 1.0, "b": 3.0})
    assert w["a"] == pytest.approx(0.75)


def test_ml_models_fit():
    X = RNG.normal(0, 1, (3000, 3))
    y = 0.5 * X[:, 0] + RNG.normal(0, 0.5, 3000)
    en = combine.fit_elastic_net(X, y, alpha=1e-3)
    assert en.coef_[0] == pytest.approx(0.5, abs=0.05)
    gbt = combine.fit_gbt(X, y)
    assert np.corrcoef(gbt.predict(X), y)[0, 1] > 0.6


# --- Eq 33, 57-60
def test_evaluation_tools():
    x = RNG.normal(0, 1, 5000)
    assert evaluation.newey_west_var_of_mean(x, 0) == pytest.approx(1 / 5000, rel=0.1)
    k = evaluation.kupiec_pof(1000, 100, 0.10)
    assert k["lr"] == pytest.approx(0.0, abs=1e-9) and k["pass"]
    assert not evaluation.kupiec_pof(1000, 200, 0.10)["pass"]
    assert evaluation.pinball_loss([1.0], [0.0], 0.9) == pytest.approx(0.9)
    y = RNG.normal(0, 1, 500)
    assert evaluation.r2_oos(y, y * 0.9, np.zeros(500)) > 0.9
    dm = evaluation.diebold_mariano(y * 0.1, y, h=1)
    assert dm["dm"] > 3
    skilled = RNG.normal(0.02, 0.05, 240)
    d = evaluation.deflated_sharpe(skilled, [0.4, 0.1, 0.2, 0.05])
    assert 0.9 < d["dsr"] <= 1.0


# --- Eq 61-62
def test_sizing():
    assert sizing.kelly_fraction(0.06, 0.09, 0.01) == pytest.approx(0.6)
    out = sizing.position_size(0.06, 0.09, 0.01, es99=0.5, price=100, lot_size=100, portfolio_value=1e6,
                               adv_value=1e9, profile="balanced")
    assert out["binding_constraint"] == "expected_shortfall_cap"  # 0.04/0.5 = 8% < 10% cap and < 30% kelly
    assert out["shares"] % 100 == 0 and out["weight_actual"] <= 0.08 + 1e-9
    neg = sizing.position_size(-0.02, 0.09, 0.0, 0.5, 100, 1, 1e5, None)
    assert neg["shares"] == 0


def test_vectorised_ri_matches_scalar():
    v = valuation.residual_income_value_vec(np.array([50.0, 20.0]), np.array([0.2, 0.05]), np.array([0.09, 0.1]),
                                            np.array([0.3, 0.5]), 0.1)
    s0 = valuation.residual_income_value(50.0, 0.2, 0.09, 0.3, 0.1)["value"]
    s1 = valuation.residual_income_value(20.0, 0.05, 0.1, 0.5, 0.1)["value"]
    assert v[0] == pytest.approx(s0) and v[1] == pytest.approx(s1)


def test_text_counts_equal_text():
    good = "record growth strong improvement profitable loss " * 60
    other = "record growth decline weak profitable stable " * 60
    lex = text_signals.load_lexicon()
    c1, c2 = text_signals.word_counts(good), text_signals.word_counts(other)
    assert text_signals.tone(c1, lex)["tone"] == pytest.approx(text_signals.tone(good, lex)["tone"])
    assert text_signals.cosine_similarity(c1, c2) == pytest.approx(text_signals.cosine_similarity(good, other))


def test_hk_statement_parser_on_tencent_excerpt():
    """Excerpt of Tencent's FY2025 annual results announcement (HKEXnews, public)."""
    from pathlib import Path
    from engine.data import hkex
    text = (Path(__file__).parent / "fixtures" / "tencent_fy2025_income_statement.txt").read_text()
    st = hkex.parse_statements(text)
    assert st["currency"] == "CNY" and st["unit"].lower() == "million"
    cur, pri = st["current"], st["prior"]
    assert cur["revenue"] == pytest.approx(751_766e6) and pri["revenue"] == pytest.approx(660_257e6)
    assert cur["net_income"] == pytest.approx(224_842e6)
    assert cur["eps_diluted"] == pytest.approx(24.153)


def test_monte_carlo_keeps_expected_return_with_extreme_volatility():
    # a 3x-leveraged-fund-like case: 150% volatility, fat tails and jumps must not inflate the average
    from engine.equations import simulation as S
    mu, var = math.log(1.10) - 0.5 * 1.5**2, 1.5**2
    garch = {"ok": True, "omega": 2e-4, "alpha": 0.08, "gamma": 0.05, "beta": 0.85, "nu": 4.0, "next_var_daily": var / 252}
    mc = S.monte_carlo_1y(100.0, mu, var, garch=garch, jumps={"lambda": 4.0, "mu_j": -0.05, "sigma_j": 0.15}, n_paths=20000, seed=3)
    assert abs(mc["expected_total_return"] - 0.10) < 0.02
    assert mc["price_quantiles"]["0.5"] < 60     # the median outcome is a large loss: volatility decay


def test_monte_carlo_regimes_do_not_squeeze_the_distribution():
    # a persistent GJR process plus a strongly stressed regime: the regime boost must not feed back into the
    # GARCH variance (that made a few paths explode and squeezed every normal path toward the center)
    from engine.equations import simulation as S
    var = 0.26 ** 2
    mu = math.log(1.08) - 0.5 * var
    garch = {"ok": True, "omega": 1e-6, "alpha": 0.02, "gamma": 0.06, "beta": 0.94, "nu": 3.2, "next_var_daily": var / 252}
    regimes = {"ok": True, "transition": [[0.97, 0.03], [0.30, 0.70]], "sigma": [0.03, 0.12], "stationary_stress": 0.09,
               "p_stress_now": 0.3}
    mc = S.monte_carlo_1y(100.0, mu, var, garch=garch, jumps={"lambda": 2.7, "mu_j": -0.02, "sigma_j": 0.14},
                          regimes=regimes, n_paths=20000, seed=5)
    q = mc["price_quantiles"]
    width = (math.log(q["0.9"]) - math.log(q["0.1"])) / (2 * 1.2816)
    assert width > 0.75 * math.sqrt(var)            # the middle 80% is not squeezed
    assert mc["excess_kurtosis"] < 10
    assert 0.35 < mc["prob_price_up"] < 0.75
    assert abs(mc["expected_total_return"] - 0.08) < 1e-9   # the model's expected return, reported as such


def test_growth_friendly_dcf_holds_growth_then_fades():
    base = valuation.dcf_enterprise_value(100, 0.10, 0.20, 0.03, years=10)
    held = valuation.dcf_enterprise_value(100, 0.10, 0.20, 0.03, years=10, hold_years=5)
    g = [x["growth"] for x in held["steps"]]
    assert g[:5] == [0.20] * 5 and abs(g[-1] - 0.03) < 1e-12 and all(a >= b for a, b in zip(g, g[1:]))
    assert held["ev"] > base["ev"]                       # keeping growth longer is worth more
    assert base["steps"][0]["growth"] == 0.20 and abs(base["steps"][-1]["growth"] - 0.03) < 1e-12   # default unchanged


def test_value_driver_dcf_reinvests_only_what_growth_needs():
    # no growth: all of NOPAT is free cash flow, and the value is NOPAT / WACC whatever the return on capital
    flat = valuation.value_driver_dcf(100.0, 0.30, 0.08, 0.0, 0.0, 0.30)
    assert flat["ok"] and flat["ev"] == pytest.approx(100.0 / 0.08, rel=1e-9)
    # growth at a return equal to the discount rate adds nothing; at a higher return it adds value
    at_wacc = valuation.value_driver_dcf(100.0, 0.08, 0.08, 0.05, 0.03, 0.08)
    above = valuation.value_driver_dcf(100.0, 0.40, 0.08, 0.05, 0.03, 0.20)
    assert at_wacc["ev"] == pytest.approx(100.0 * 1.05 / 0.08, rel=0.02) and above["ev"] > at_wacc["ev"] * 1.2
    s1 = above["steps"][0]
    assert s1["reinvestment_rate"] == pytest.approx(0.05 / (0.40 + (0.20 - 0.40) / 10)) and s1["fcff"] < s1["nopat"]


def test_outlier_value_models_are_left_out():
    from engine.pipeline import analyze as A
    kept, out = A.drop_outlier_models({"dcf": 20.0, "residual_income": 100.0, "multiples": 110.0, "ddm": 95.0})
    assert out == ["dcf"] and "dcf" not in kept
    kept, out = A.drop_outlier_models({"dcf": 20.0, "multiples": 110.0})
    assert out == [] and len(kept) == 2                     # two models: nothing to compare with
    # three models with one extreme value (NWS Holdings, Dec 12, 2026): only the extreme one goes
    kept, out = A.drop_outlier_models({"dcf": 131.33, "residual_income": 10.43, "multiples": 6.48})
    assert out == ["dcf"] and set(kept) == {"residual_income", "multiples"}
    kept, out = A.drop_outlier_models({"dcf": 4.49, "residual_income": 6.63, "multiples": 40.29})
    assert out == ["multiples"]
    kept, out = A.drop_outlier_models({"dcf": 1.0, "residual_income": 10.0, "multiples": 100.0})
    assert out == [] and len(kept) == 3                     # no two agree: nothing to compare with


def test_reverse_dcf_finds_the_growth_the_price_assumes():
    from engine.equations import valuation as V
    base = dict(nopat0=100.0, roic0=0.25, discount=0.09, g_terminal=0.03, ronic_terminal=0.15)
    for g_true, hold in ((0.12, 0), (0.30, 5), (-0.05, 0)):
        ev = V.value_driver_dcf(g1=g_true, years=10, hold_years=hold, **base)["ev"]
        ig = V.implied_growth(ev, years=10, hold_years=hold, **base)
        assert ig["ok"] and ig["bound"] is None and abs(ig["growth"] - g_true) < 1e-7
        # and the model at that growth gives back exactly the price paid
        back = V.value_driver_dcf(g1=ig["growth"], years=10, hold_years=hold, **base)["ev"]
        assert abs(back / ev - 1) < 1e-9
    cheap = V.implied_growth(1.0, **base)                 # even shrinking 50% a year is worth more than this
    assert cheap["bound"] == "below" and cheap["growth"] == -0.5
    dear = V.implied_growth(1e9, **base)
    assert dear["bound"] == "above" and dear["growth"] == 1.5
    assert not V.implied_growth(-5.0, **base)["ok"]


def test_trend_signals_moving_averages_and_52_week_high():
    import numpy as np
    import pandas as pd
    from engine.pipeline.analyze import trend_signals
    idx = pd.bdate_range("2025-01-01", periods=260)
    c = pd.Series(np.linspace(100, 359, 260), index=idx)          # rises 1 a day
    px = pd.DataFrame({"close": c, "adjclose": c, "high": c + 0.5})
    t = trend_signals(px)
    assert abs(t["vs_ma50"] - (359 / np.mean(np.arange(310, 360)) - 1)) < 1e-12      # mean of the last 50 closes = 334.5
    assert abs(t["vs_ma200"] - (359 / np.mean(np.arange(160, 360)) - 1)) < 1e-12
    assert abs(t["vs_high_52w"] - (359 / 359.5 - 1)) < 1e-12 and t["ma50_above_ma200"] is True
    short = trend_signals(px.iloc[:120])
    assert "vs_ma200" not in short and "vs_high_52w" not in short and "vs_ma50" in short



def test_regime_model_gives_the_same_answer_every_time():
    import numpy as np
    from engine.equations import timeseries as TS
    rng = np.random.default_rng(7)
    r = np.concatenate([rng.normal(0.002, 0.02, 300), rng.normal(-0.004, 0.06, 80), rng.normal(0.002, 0.02, 140)])
    np.random.seed(1)
    a = TS.hamilton_regimes(r)
    np.random.seed(999)                                    # whatever state the worker process happens to be in
    b = TS.hamilton_regimes(r)
    assert a.get("ok") and a["p_stress_now"] == b["p_stress_now"]
    state = np.random.get_state()[1][:5].tolist()
    TS.hamilton_regimes(r)
    assert np.random.get_state()[1][:5].tolist() == state   # the global generator is left as it was


# ------------------------------------------------- the fast versions give the numbers of the plain ones
def _ic_day_by_day(panel, feature, target, min_n=20):
    out = {}
    with np.errstate(invalid="ignore", divide="ignore"):
        for d, g in panel[["date", feature, target]].dropna().groupby("date"):
            if len(g) >= min_n and g[feature].nunique() > 1:
                out[d] = g[feature].rank().corr(g[target].rank())
    return pd.Series(out, dtype=float).sort_index()


def test_ic_series_of_all_dates_at_once_equals_one_date_after_the_other():
    rng = np.random.default_rng(1)
    for k in range(21):
        days, names = int(rng.integers(1, 40)), int(rng.integers(5, 90))
        d = pd.to_datetime("2020-01-01") + pd.to_timedelta(rng.integers(0, days, days * names), "D")
        x = rng.normal(size=days * names)
        y = rng.normal(size=days * names) + .1 * x
        if k % 3 == 0:                                            # many equal values
            x, y = np.round(x, 1), np.round(y, 1)
        if k % 7 == 0:                                            # the same target for all: no correlation
            y[:] = 1.0
        x[rng.random(len(x)) < .1] = np.nan
        y[rng.random(len(y)) < .1] = np.nan
        p = pd.DataFrame({"date": d.strftime("%Y-%m-%d") if k % 4 == 1 else d, "f": x, "t": y})
        a, b = _ic_day_by_day(p, "f", "t"), combine.ic_series(p, "f", "t")
        assert list(a.index) == list(b.index) and np.allclose(a.to_numpy(), b.to_numpy(), rtol=0, atol=1e-13, equal_nan=True), k      # the last of the 16 digits depends on the processor


def test_kalman_filter_equals_the_textbook_steps_in_numpy():
    rng = np.random.default_rng(2)
    x = rng.normal(0, .01, 400)
    y = 1.3 * x + rng.normal(0, .01, 400)
    qa, qb, r = 1e-8, 1e-4, 1e-4
    a, b, p00, p01, p11, ll = 0.0, 1.0, 1.0, 0.0, 1.0, 0.0
    A, B = [], []
    for t in range(400):
        p00, p11 = p00 + qa, p11 + qb
        h0, h1 = p00 + p01 * x[t], p01 + p11 * x[t]
        S = h0 + h1 * x[t] + r
        k0, k1, v = h0 / S, h1 / S, y[t] - (a + b * x[t])
        a, b = a + k0 * v, b + k1 * v
        p00, p01, p11 = p00 - k0 * h0, p01 - k0 * h1, p11 - k1 * h1
        ll += -0.5 * (np.log(2 * np.pi * S) + v * v / S)
        A.append(a)
        B.append(b)
    al, be, lik = timeseries._kalman_run(y, x, qa, qb, r)
    assert np.array_equal(al, np.array(A)) and np.array_equal(be, np.array(B)) and lik == ll


def test_a_share_that_hardly_trades_gets_no_volatility_model_but_its_recent_livelier_years_may():
    rng = np.random.default_rng(3)
    r = rng.standard_t(5, 1500) * .01
    thin = np.where(rng.random(1500) < .5, 0.0, r)
    m = volatility.fit_garch(thin, "gjr", "t")
    assert not m["ok"] and m["reason"].startswith("the price did not move on ") and m["reason"].endswith("% of the days") and not m.get("too_short")
    assert volatility.ewma_filtered(thin)["ok"]                    # what is used instead
    m = volatility.fit_garch(np.where(rng.random(1500) < .05, 0.0, r), "gjr", "t")
    assert m["ok"] and m["window_days"] == 1500
    later = np.concatenate([np.where(rng.random(900) < .9, 0.0, r[:900]), r[900:]])      # traded properly only since it was listed on a big exchange
    m = volatility.fit_garch(later, "gjr", "t")
    assert m["ok"] and m["window_days"] in (500, 750)
