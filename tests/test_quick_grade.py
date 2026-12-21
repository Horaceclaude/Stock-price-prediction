"""The quick-trade grade (site/quickgrade.js), on hand-made securities:
- each score follows its stated formula (liquidity, volatility, trend);
- the plan's entry, stop and target follow their rules and sit on prices the market trades at;
- the verdict needs every condition, and says why not;
- with no drift, the trade's expected result is minus its costs (the simulation is fair);
- the position size risks no more than the set share of the account, in whole board lots.
Needs Node.js (present on GitHub's runners); skipped where it is missing."""
import math

import numpy as np
import pytest

from tests.test_site_js import NODE, js

pytestmark = pytest.mark.skipif(NODE is None, reason="Node.js not installed")


def bars(n=120, start=100.0, drift=0.002, swing=0.006, rng_pct=0.01, vol=1_000_000, step=None, seed=1):
    """Daily bars: a gentle trend with alternating up and down days (so RSI stays moderate)."""
    rng = np.random.default_rng(seed)
    c, o, h, lo = [], [], [], []
    p = start
    for t in range(n):
        prev = p
        p = start * (1 + drift) ** t * (1 + swing * (-1) ** t) * (1 + rng.normal(0, 0.001))
        if step:
            p = round(p / step) * step
        hi, lw = max(p, prev) * (1 + rng_pct / 2), min(p, prev) * (1 - rng_pct / 2)
        if step:
            hi, lw = math.ceil(hi / step) * step, math.floor(lw / step) * step
        o.append(prev); c.append(p); h.append(hi); lo.append(lw)
    return {"t": list(range(20000, 20000 + n)), "o": o, "h": h, "l": lo, "c": c, "v": [vol] * n}


def breakout(d, jump=0.012):
    """The same bars with a last day closing at a new 20-day high (no recent level above: a 2 : 1 target)."""
    d = {k: list(v) for k, v in d.items()}
    prev, top = d["c"][-1], max(d["h"][-20:])
    c = top * (1 + jump)
    d["t"].append(d["t"][-1] + 1); d["o"].append(prev); d["c"].append(c); d["h"].append(c * 1.001); d["l"].append(min(prev, c) * 0.995); d["v"].append(d["v"][-1])
    return d


def stock(d, market="US", mu5=0.001, var1=1.6e-4, spread=0.0005, fees=0.000014, **kw):
    r = {"id": f"{market}:TEST", "symbol": "TEST", "market": market, "currency": "USD" if market == "US" else "HKD",
         "price": d["c"][-1], "price_date": "2026-12-18", "board_lot": 1, "stale_days": 0, "is_etf": False,
         "short_term": {"spread": spread, "fees_per_side": fees, "round_trip_cost": spread + 2 * fees, "gaps": {"share_of_variance": 0.3},
                        "sim": {"method": "Student-t shocks", "garch": {"omega": 2e-6, "alpha": 0.05, "gamma": 0.02, "beta": 0.92, "nu": 8, "var0": var1},
                                "h": {"1": {"mu": mu5 / 5, "var": var1}, "5": {"mu": mu5, "var": 5 * var1}}},
                        "horizons": {"1": {"sigma": math.sqrt(var1), "expected_gross": mu5 / 5}}},
         "scorecard": {"confidence": "Medium", "uncertainty": {"level": "Medium"}}}
    r.update(kw)
    return r


def grade(cases, tmp_path):
    return js("quickgrade", {"cases": cases}, tmp_path)


def test_scores_follow_their_formulas(tmp_path):
    d = bars()
    out = grade([{"r": stock(d), "P": {"d": d}}], tmp_path)[0]["g"]
    f, sub = out["facts"], out["subs"]
    turnover = float(np.median([c * v for c, v in zip(d["c"][-20:], d["v"][-20:])]))
    T = min(10, max(0, (math.log10(turnover) - 5) * 10 / 3))
    S = 10 * (1 - 0.0005 / 0.01)
    assert f["turnover"] == pytest.approx(turnover) and sub["liquidity"] == pytest.approx(0.5 * T + 0.5 * S)
    a, cost = f["atrPct"], 0.0005 + 2 * 0.000014
    sweet = 0 if a <= 0.005 else (a - 0.005) / 0.01 * 10 if a < 0.015 else 10 if a <= 0.04 else (0.10 - a) / 0.06 * 10 if a < 0.10 else 0
    assert sub["volatility"] == pytest.approx(min(sweet, min(10, max(0, (a / cost - 1) * 2.5))))
    close = d["c"][-1]
    # the 20- and 50-day averages, by hand
    assert f["sma20"] == pytest.approx(np.mean(d["c"][-20:])) and f["sma50"] == pytest.approx(np.mean(d["c"][-50:]))
    assert f["sma20prev"] == pytest.approx(np.mean(d["c"][-25:-5]))
    pts = 2.5 * sum([close > f["sma50"], f["sma20"] > f["sma50"], f["sma20"] > f["sma20prev"], f["ret20"] > 0]) - (3 if f["rsi"] > 75 else 0)
    assert sub["trend"] == pytest.approx(max(0, min(10, pts)))
    assert out["score"] == round(10 * (0.15 * sub["liquidity"] + 0.15 * sub["volatility"] + 0.15 * sub["trend"] + 0.15 * sub["levels"]
                                       + 0.10 * sub["events"] + 0.30 * sub["reward"]))
    s = out["sim"]
    ev_part = min(10, max(0, 5 + 20 * s["evR"]))
    rr_part = min(10, max(0, (s["rrNet"] - 0.5) * 5))
    assert sub["reward"] == pytest.approx(0.5 * ev_part + 0.5 * rr_part)


def test_plan_levels_follow_the_rules_on_price_steps(tmp_path):
    d = bars(start=2.2, drift=0.001, swing=0.004, step=0.005, vol=20_000_000)
    r = stock(d, market="HK", spread=0.0023, fees=0.001405, board_lot=2000)
    g = grade([{"r": r, "P": {"d": d}}], tmp_path)[0]["g"]
    p, f = g["plan"], g["facts"]
    on = lambda x: abs(x / 0.005 - round(x / 0.005)) < 1e-6
    assert on(p["entry"]) and on(p["stop"]) and on(p["target"]) and on(p["entryLo"])
    A = f["atr"]
    E = p["entry"]
    S0 = f["low10"] - 0.25 * A
    if 0.75 * A <= E - S0 <= 2.5 * A:
        assert p["stop"] == pytest.approx(math.floor(S0 / 0.005 + 1e-9) * 0.005)
    assert p["stop"] < E < p["target"]
    assert p["target"] - E <= 2 * (E - p["stop"]) + 0.005 + 1e-9                 # never more than 2x the risk (a week's reach)
    assert p["entryLo"] <= E


def test_verdict_needs_every_condition(tmp_path):
    d = breakout(bars())
    strong = stock(d, mu5=0.03)                     # a strong expected gain: an edge well above the costs
    flat = stock(d, mu5=0.0)                        # no drift: no edge
    lev = stock(d, mu5=0.03, is_etf=True, etf={"leveraged_inverse": True})
    results = stock(d, mu5=0.03)
    results["short_term"].update({"next_results_date": "2026-12-23", "results_in_trading_days": 2})
    stale = stock(d, mu5=0.03, stale_days=4)
    low = stock(d, mu5=0.03, scorecard={"confidence": "Low", "uncertainty": {"level": "High"}})
    out = grade([{"r": x, "P": {"d": d}} for x in (strong, flat, lev, results, stale, low)], tmp_path)
    g = [o["g"] for o in out]
    assert g[0]["verdict"] == "Reasonable trade" and not g[0]["need"] and g[0]["sim"]["evR"] >= 0.10
    assert g[1]["verdict"] in ("Watch", "Avoid") and any("model's expected 1-week result" in n for n in g[1]["need"])
    assert g[2]["verdict"] == "Avoid" and "leveraged" in g[2]["main"]
    assert g[3]["verdict"] == "Watch" and any(n.startswith("events: results expected around 2026-12-23") for n in g[3]["need"])
    assert g[3]["subs"]["events"] == 2
    assert g[4]["verdict"] == "Avoid" and "stale" in g[4]["main"]
    assert g[5]["verdict"] == "Watch" and any("confidence" in n for n in g[5]["need"])


def test_no_drift_means_minus_the_costs(tmp_path):
    d = bars()
    out = grade([{"r": stock(d, mu5=0.0, spread=0.002, fees=0.001), "P": {"d": d}}], tmp_path)[0]["g"]
    s, cost = out["sim"], out["cost"]
    assert s["pTarget"] + s["pStop"] + s["pNeither"] == pytest.approx(1)
    # a fair game: the expected result is about minus the round trip (within the simulation's noise)
    assert s["ev"] == pytest.approx(-cost["roundTrip"], abs=0.0025)


def test_position_size_risks_at_most_the_set_share(tmp_path):
    d = bars(start=2.2, drift=0.001, swing=0.004, step=0.005, vol=20_000_000)
    r = stock(d, market="HK", spread=0.0023, fees=0.001405, board_lot=2000)
    acc = {"amount": 10000, "currency": "USD", "riskPct": 0.01, "fx": 7.831}
    out = grade([{"r": r, "P": {"d": d}, "account": acc}], tmp_path)[0]
    g, z = out["g"], out["size"]
    p, c = g["plan"], g["cost"]
    per = p["entry"] * (1 + c["buy"]) - p["stop"] * (1 - c["sell"])
    budget = 10000 * 7.831 * 0.01
    want = min(math.floor(budget / per / 2000 + 1e-9) * 2000, math.floor(78310 / (p["entry"] * (1 + c["buy"])) / 2000 + 1e-9) * 2000)
    assert z["shares"] == want and z["shares"] % 2000 == 0
    assert z["risk"] <= budget + 1e-9 and z["budget"] == pytest.approx(783.1)
    assert z["perShare"] == pytest.approx(per)
