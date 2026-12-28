"""Eq 63-71: short-horizon signals, trading costs and portfolio construction."""
import numpy as np
import pandas as pd
import pytest

from engine.equations import combine, microstructure as MS, portfolio as PF

RNG = np.random.default_rng(5)


def test_corwin_schultz_recovers_known_spread():
    n, steps, true_spread = 400, 390, 0.005
    mid = 100 * np.exp(np.cumsum(RNG.normal(0, 0.01 / np.sqrt(steps), n * steps))).reshape(n, steps)
    high = mid.max(axis=1) * (1 + true_spread / 2)
    low = mid.min(axis=1) * (1 - true_spread / 2)
    close = mid[:, -1]
    est = MS.spread_estimate(high, low, close, "US", window=400)
    assert 0.0025 < est < 0.0075
    # the floor: a ~HK$1 stock can never have a spread below one price step (HK$0.005 since HKEX's
    # August 2026 reduction, ~0.5% of the price); ETFs have a finer table (HK$0.001 below HK$1, 0.002 below HK$5)
    assert MS.spread_estimate(high / 100, low / 100, close / 100, "HK") >= 0.005 / (close[-1] / 100) - 1e-12


def test_hk_price_steps_and_stamp_duty():
    assert MS.tick_size("HK", 0.8) == 0.005 and MS.tick_size("HK", 15) == 0.01 and MS.tick_size("HK", 30) == 0.02
    assert MS.tick_size("HK", 60) == 0.05 and MS.tick_size("HK", 450) == 0.20
    assert MS.tick_size("HK", 25, etp=True) == 0.02 and MS.tick_size("HK", 15, etp=True) == 0.01
    assert MS.tick_size("HK", 3, etp=True) == 0.002 and MS.tick_size("US", 3, etp=True) == 0.01
    # ETFs (and REITs) are exempt from the 0.1% stamp duty on each side
    assert MS.round_trip_cost("HK", 0.001) - MS.round_trip_cost("HK", 0.001, stamp_duty=False) == pytest.approx(0.002)
    assert MS.cost_flags({"is_etf": True, "stamp_duty": False}) == (True, False)
    assert MS.cost_flags({"stamp_duty": None}) == (False, True)


def test_round_trip_cost_hk_includes_stamp_duty():
    hk = MS.round_trip_cost("HK", 0.001)
    us = MS.round_trip_cost("US", 0.001)
    assert hk > 0.0028 and us < 0.0011
    assert MS.max_daily_return([0.01, 0.05, -0.02] * 10) == pytest.approx(0.05)
    assert MS.high_52w_ratio(np.r_[np.full(200, 10.0), np.full(60, 8.0)]) == pytest.approx(0.8)


def test_kelly_portfolio_respects_limits():
    mu = np.array([0.10, 0.08, 0.06, 0.02, -0.01])
    vol = np.array([0.2, 0.25, 0.15, 0.3, 0.2])
    corr = np.full((5, 5), 0.3) + 0.7 * np.eye(5)
    cov = np.outer(vol, vol) * corr
    w = PF.kelly_portfolio(mu, cov, 0.5, cap=0.10, sectors=["a", "a", "b", "b", "c"], sector_cap=0.15)
    assert w.max() <= 0.10 + 1e-6 and w.sum() <= 1 + 1e-9
    assert w[0] + w[1] <= 0.15 + 1e-6 and w[4] == 0.0
    # unconstrained Kelly check: one asset, w* = f mu / sigma^2
    w1 = PF.kelly_portfolio(np.array([0.08]), np.array([[0.04]]), 0.5, cap=1.0)
    assert w1[0] == pytest.approx(0.5 * 0.08 / 0.04, abs=1e-3)


def test_risk_contributions_and_hhi():
    cov = np.array([[0.04, 0.0], [0.0, 0.01]])
    rc = PF.risk_contributions(np.array([0.5, 0.5]), cov)
    assert rc["share"].sum() == pytest.approx(1.0) and rc["share"][0] == pytest.approx(0.8)
    assert 1.0 < rc["enb"] < 2.0
    assert PF.herfindahl([0.5, 0.5]) == pytest.approx(0.5) and PF.herfindahl([1.0]) == pytest.approx(1.0)


def test_ledoit_wolf_and_portfolio_mc():
    x = RNG.multivariate_normal([0, 0, 0], [[1, 0.6, 0], [0.6, 1, 0], [0, 0, 1]], 600)
    c = PF.ledoit_wolf_corr(x)
    assert c[0, 1] == pytest.approx(0.6, abs=0.1) and np.allclose(np.diag(c), 1)
    cov = np.array([[0.04, 0.01], [0.01, 0.09]])
    out = PF.portfolio_monte_carlo(np.array([0.3, 0.2]), np.array([0.05, 0.08]), cov, np.array([0.003, 0.003]), 0.02)
    expected = 0.3 * 0.05 + 0.2 * 0.08 - 0.5 * 0.003 + 0.5 * 0.02
    assert out["expected"] == pytest.approx(expected, abs=0.003)
    assert out["es_99"] > out["var_99"] > out["var_95"]
    cash = PF.portfolio_monte_carlo(np.zeros(0), np.zeros(0), np.zeros((0, 0)), np.zeros(0), 0.01)
    assert cash["expected"] == pytest.approx(0.01) and cash["var_95"] == pytest.approx(-0.01)


def test_neural_network_learns_nonlinear_signal():
    X = RNG.normal(0, 1, (6000, 3))
    y = np.sin(X[:, 0]) * X[:, 1] + RNG.normal(0, 0.3, 6000)
    m = combine.fit_mlp(X[:5000], y[:5000])
    assert np.corrcoef(m.predict(X[5000:]), y[5000:])[0, 1] > 0.6


def test_fully_invested_portfolio_sums_to_one_even_with_negative_returns():
    mu = np.array([-0.002, -0.001, -0.003, -0.0005])
    vol = np.array([0.02, 0.03, 0.025, 0.02])
    cov = np.outer(vol, vol) * (np.full((4, 4), 0.2) + 0.8 * np.eye(4))
    w = PF.kelly_portfolio(mu, cov, 0.5, cap=0.4, fully_invested=True)
    assert w.sum() == pytest.approx(1.0) and w.max() <= 0.4 + 1e-6


def test_no_holding_can_lose_more_than_was_paid_for_it():
    """Eq 70: a very volatile holding has simulated returns below -100% (Student-t with 5 degrees of freedom); the loss stops at the money paid."""
    out = PF.portfolio_monte_carlo(np.array([0.5]), np.array([0.05]), np.array([[0.81]]), np.array([0.003]), 0.02)
    assert out["quantiles"]["0.01"] >= -0.5 + 0.5 * 0.02 - 1e-9 and out["es_99"] <= 0.49 + 1e-9
