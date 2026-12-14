"""Eq 87-89: calibrated ranges, warranted price-to-book, uncertainty rating."""
import math

import numpy as np
import pandas as pd

from engine.pipeline import analyze as A
from engine.pipeline import score as S
from engine.pipeline import shortterm as ST
from engine.run import warranted_pb_fits


def test_calibration_widens_ranges_that_were_too_narrow_and_holds_on_new_windows():
    rng = np.random.default_rng(3)
    n = 1000
    true_sd = 0.02
    returns = rng.normal(0, true_sd, n)
    var_forecast = np.full(n, (0.8 * true_sd) ** 2)            # the model's volatility is 20% too low
    z = {"0.01": -2.326, "0.05": -1.645, "0.1": -1.2816, "0.9": 1.2816}
    bt = ST.range_backtest(var_forecast, returns, z, 1)
    assert bt["inside_rate"] < 0.75                              # too narrow before calibration
    t = bt["calibration_test"]
    raw, cal = t["raw"]["inside"] / t["n"], t["calibrated"]["inside"] / t["n"]
    # shrunk towards no change (n / (n + 125)), so it moves most but not all of the way to 80%
    assert abs(cal - 0.8) < 0.5 * abs(raw - 0.8) and abs(cal - 0.8) < 0.06
    assert 1.15 < bt["calibration"] < 1.3                         # about 1/0.8 = 1.25, shrunk a little towards 1
    assert ST.calibration_factor([1.0] * 10) == 1.0              # too few windows: no change
    assert ST.calibration_factor(np.full(500, 5.0)) == ST.CAL_BOUNDS[1]


def test_warranted_pb_line_recovers_the_market_relation_despite_distressed_outliers():
    rng = np.random.default_rng(1)
    roe = rng.uniform(0.0, 0.2, 60)
    pb = np.exp(-1.6 + 11.0 * roe + rng.normal(0, 0.1, 60))
    pb[:5] = 0.05                                                 # banks priced for distress
    df = pd.DataFrame({"financial": True, "pb": pb, "roe": roe, "group": "Banks"})
    fit = warranted_pb_fits(df)
    assert abs(fit["_financial"]["b"] - 11.0) < 1.5 and abs(fit["_financial"]["a"] + 1.6) < 0.2
    assert fit["Banks"]["n"] == 60
    assert warranted_pb_fits(df.head(10)) == {}                   # too few to fit
    # the line is used only inside the ROE and price-to-book range it was fitted on, never extended past it
    f = fit["_financial"]
    assert f["roe_range"][0] < f["roe_range"][1] and f["pb_range"][0] < f["pb_range"][1]
    hk = {"a": -1.68, "b": 11.77, "roe_range": [0.025, 0.265], "pb_range": [0.13, 1.80]}  # Hong Kong, December 2026
    assert A.warranted_pb(hk, 0.349) == 1.80                      # an insurer's one-off year: 1.8, not 10
    assert math.isclose(A.warranted_pb(hk, 0.097), math.exp(-1.68 + 11.77 * 0.097))
    assert math.isclose(A.warranted_pb(hk, -0.05), math.exp(-1.68 + 11.77 * 0.025))
    assert A.warranted_pb({"a": 0.0, "b": 5.0}, 0.9) == math.exp(5.0 * 0.35)   # fits saved before the ranges existed


def test_uncertainty_rating_rises_with_disagreement():
    base = {"price": 100.0, "forecast": {"volatility": {"sigma_1y": 0.2}}}
    calm = dict(base, fair_value={"value": 105, "models": {"dcf": 100, "multiples": 110}, "weights": {"dcf": .5, "multiples": .5}})
    wild = dict(base, fair_value={"value": 400, "models": {"dcf": 900, "multiples": 150}, "weights": {"dcf": .5, "multiples": .5}})
    u1, u2 = S.uncertainty(calm), S.uncertainty(wild)
    assert u1["level"] == "Low" and u2["level"] == "Extreme"
    parts = u1["parts"]
    assert math.isclose(u1["value"], math.sqrt(parts["models"] ** 2 + parts["market"] ** 2 + parts["price"] ** 2), abs_tol=1e-3)
    # an ETF has no value estimate: its uncertainty is its whole yearly volatility
    etf = {"price": 50.0, "is_etf": True, "forecast": {"volatility": {"sigma_1y": 0.16}}}
    assert S.uncertainty(etf) == {"level": "Low", "value": 0.16, "parts": {"models": None, "market": None, "price": 0.16}}
    lev3 = dict(etf, forecast={"volatility": {"sigma_1y": 0.59}})              # a 3x leveraged S&P 500 fund
    assert S.uncertainty(lev3)["level"] == "High"


def test_value_points_ask_for_a_bigger_margin_of_safety_when_uncertainty_is_higher():
    for level, d in S.MARGIN_OF_SAFETY.items():
        assert math.isclose(S.value_points(0.0, level), 0.5)                  # price = value: half marks
        assert math.isclose(S.value_points(1 / (1 - d) - 1, level), 1.0)      # price (1-D) x value: full marks
        assert S.value_points(1 / (1 + d) - 1 - 1e-9, level) == 0.0           # price (1+D) x value: none
    assert S.value_points(0.3, "Low") > S.value_points(0.3, "Medium") > S.value_points(0.3, "Extreme") > 0.5
    assert S.value_points(-0.2, "Low") < S.value_points(-0.2, "Extreme") < 0.5
    assert S.value_points(-1.0, "Low") == 0.0 and S.value_points(float("nan"), "Low") == 0.0
    assert S.value_points(0.3, None) == S.value_points(0.3, "Medium")           # unknown level: the middle margin
