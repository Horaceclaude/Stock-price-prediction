"""Each stock's own chances to stand 3% or more higher, 3% or more lower or in between after 5 trading days (week() of scripts/research/drops.py
and of site/movepace.js). The reader's question of January 2, 2027: why does nearly every stock show 54% and 46%?"""
import math

import numpy as np
import pytest

from tests.test_movepace import NODE, STATS, node
from tests.test_quick_grade import research  # noqa: F401  (the fixture that loads the scripts)
from tests.test_rise_or_drop import R, ROW
from tests.test_site_js import js

pytestmark = pytest.mark.skipif(NODE is None, reason="needs node")
W = {m: STATS[m]["week"] for m in ("US", "HK")}


def market(seed=5, n=1000, k=60, tilt=.0, after=None):
    """made-up stocks, each with its own size of moves; from the year `after` on they all rise (tilt) every day"""
    rng = np.random.default_rng(seed)
    size = np.linspace(.004, .05, k)
    r = rng.standard_normal((n, k)) * size
    yr = 2015 + np.arange(n) * 8 // n
    if after:
        r[yr >= after] += tilt
    c = 50 * np.cumprod(1 + r, 0)
    D = {"c": c, "n": np.abs(r) * 0 + size, "S": np.ones((n, k), bool), "soon": np.zeros((n, k), bool), "mk": np.zeros(n), "yr": yr, "etf": np.zeros(k, bool)}
    f = np.full((n, k), np.nan)
    f[:-6] = c[5:-1] / c[:-6] - 1
    return D, f, size


def test_each_stock_gets_its_own_chance_and_only_the_past_counts(research):
    DR = research.DR
    D, f, size = market()
    a = DR.week(D, f)
    t = np.array(a["check"]["up"]["tenths"]) + np.array(a["check"]["down"]["tenths"])
    assert t[-1, 0] > 3 * t[0, 0] and abs(t[:, 0] - t[:, 1]).mean() < .05 and abs(a["split"] - .5) < .05      # calm and jumpy stocks apart, and what was said came
    D2, f2, _ = market(tilt=.02, after=2021)                                # the same years up to 2020, another world after that
    b = DR.week(D2, f2)
    early = lambda x: [y for y in x["years"] if y[0] < 2020] + [y[1::2] for y in x["years"] if y[0] == 2020]      # noqa: E731  (the last weeks of 2020 end in 2021)
    assert len(early(a)) == 3 and early(a) == early(b) and a["years"][-1] != b["years"][-1] and b["split"] > a["split"] + .05


def test_page_and_script_give_the_same_chances():
    rng, cases = np.random.default_rng(8), []
    for m in W:
        for _ in range(50):
            cases.append({"m": m, "own": rng.uniform(.001, .09, 4).tolist(), "range": float(rng.uniform(.004, .1)), "market": rng.uniform(.006, .04, 3).tolist(), "due": bool(rng.integers(2)), "fell": bool(rng.integers(2))})
    G = node('const M=require("./site/movepace.js");console.log(JSON.stringify(I.c.map(x=>M.week(I.W[x.m],x))))', {"W": W, "c": cases})
    for x, g in zip(cases, G):
        b, r = W[x["m"]]["b"], [v / .03 for v in (*x["own"], x["range"])]
        odds = math.exp(b[0] + b[6] * (math.log(math.prod(r)) / 5) ** 2 + b[10] * x["due"] + b[11] * x["fell"]) * math.prod(v ** w for v, w in zip(r + [v / .03 for v in x["market"]], b[1:6] + b[7:10]))
        assert g["up"] + g["down"] == pytest.approx(odds / (1 + odds), rel=1e-9) and g["up"] / (g["up"] + g["down"]) == pytest.approx(W[x["m"]]["split"], rel=1e-12)
    assert node('const M=require("./site/movepace.js");console.log(JSON.stringify([M.week(null,I),M.week({b:[1]},{}),M.outOf100([.2341,.1957]),M.outOf100([0,.001]),M.outOf100([.3,.004])]))', cases[0]) == \
        [None, None, {"up": "23", "down": "20", "mid": "57", "n": [23, 20, 57]}, {"up": "<1", "down": "<1", "mid": ">99", "n": [0, 0, 100]}, {"up": "30", "down": "<1", "mid": "70", "n": [30, 0, 70]}]


@pytest.mark.parametrize("m", ["US", "HK"])
def test_the_chances_kept_their_word_in_years_they_had_not_seen(m):
    """the rule written down before the test: the tenths within 2 points on average and 4 at most, and the stocks really apart"""
    for q in ("up", "down"):
        c = W[m]["check"][q]
        off = [abs(a - b) for a, b in c["tenths"]]
        assert c["n"] > 10 ** 6 and sum(off) / 10 < .02 and max(off) < .04 and abs(c["said"] - c["came"]) < .015
        assert c["tenths"][-1][1] > 2.5 * c["tenths"][0][1]
    assert [y[0] for y in W[m]["years"]] == list(range(2018, 2027))


def test_a_fund_and_old_data_show_the_usual_range_only(tmp_path):
    r, row = {**R, "id": "US:X", "market": "US", "currency": "USD"}, {k: v for k, v in ROW.items() if k != "wk"}
    fund, old, own, hard = [x["cell"] for x in js("audit", {"rise": [{"r": a, "row": b, "S": STATS["US"]} for a, b in (({**r, "is_etf": True}, row), (r, row), (r, {**row, "wk": [.0736, .0626]}), (r, {**row, "wk": [.1, .1], "hard": ["x"]}))]}, tmp_path)["rise"]]
    assert "▲" not in fund and "% to +" in fund and "did not pass" in fund and "▲" not in old
    assert "▲ 7%" in own and "▼ 6%" in own and "87%" in own and "in between" in own and "▲" not in hard and "54%" not in own
