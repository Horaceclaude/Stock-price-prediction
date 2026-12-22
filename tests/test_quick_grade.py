"""The quick-trade score (site/quickgrade.js and scripts/quick_grades.js), on hand-made securities:
- each part score follows its stated formula (liquidity, volatility, trend and momentum, news, reward for the risk);
- the label comes only from the score (Buy 70-100, Watch 50-69, Avoid 0-49), so a higher score never has a worse label;
- the caps: 69 when a Buy condition fails, 49 for a hard flag;
- a past week is played out as stated: gaps fill at the open, a day touching both levels counts as the stop;
- the expected values follow p x reward - (1 - p) x risk and the whole-plan average, after costs;
- the blend of own and market history uses w = n / (n + sd^2 / tau^2), and no weight at all when tau^2 = 0;
- the nightly build pools other securities' weeks only (never a security's own), and its labels are in order;
- the plan's levels sit on prices the market trades at, and the position size risks no more than the set share.
Needs Node.js (present on GitHub's runners); skipped where it is missing."""
import json
import math

import numpy as np
import pytest

from tests.test_site_js import NODE, js

pytestmark = pytest.mark.skipif(NODE is None, reason="Node.js not installed")


def bars(n=320, start=100.0, drift=0.0005, swing=0.006, rng_pct=0.01, vol=1_000_000, step=None, seed=1):
    """Daily bars: a gentle trend with alternating up and down days and a little noise."""
    rng = np.random.default_rng(seed)
    c, o, h, lo = [], [], [], []
    p = start
    for t in range(n):
        prev = p
        p = start * (1 + drift) ** t * (1 + swing * (-1) ** t) * (1 + rng.normal(0, 0.004))
        if step:
            p = round(p / step) * step
        hi, lw = max(p, prev) * (1 + rng_pct / 2), min(p, prev) * (1 - rng_pct / 2)
        if step:
            hi, lw = math.ceil(hi / step) * step, math.floor(lw / step) * step
        o.append(prev); c.append(p); h.append(hi); lo.append(lw)
    return {"t": list(range(20000, 20000 + n)), "o": o, "h": h, "l": lo, "c": c, "v": [vol] * n}


def stock(d, market="US", spread=0.0005, fees=0.000014, sid="TEST", **kw):
    r = {"id": f"{market}:{sid}", "symbol": sid, "market": market, "currency": "USD" if market == "US" else "HKD",
         "price": d["c"][-1], "price_date": "2026-12-18", "board_lot": 1, "stale_days": 0, "is_etf": False,
         "short_term": {"spread": spread, "fees_per_side": fees, "round_trip_cost": spread + 2 * fees,
                        "horizons": {"5": {"sigma": 0.03}}}}
    r.update(kw)
    return r


def call(tmp_path, *calls):
    return [x["result"] for x in js("qgcall", {"calls": [{"fn": f, "args": a} for f, a in calls]}, tmp_path)]


def f64(xs):
    return {"__f64": list(xs)}


def test_part_scores_follow_their_formulas(tmp_path):
    d = bars()
    r = stock(d)
    est = {"mean": 0.05, "sd": 0.03, "pt": 0.3, "ps": 0.45, "pn": 0.25, "Rt": 2.0, "Rs": -1.05, "Rn": 0.2, "n": 50, "nPool": 5000, "w": 0,
           "edge": {"mean": 0.04, "sd": 0.02, "poolMean": 0.03}}
    (g,) = call(tmp_path, ("grade", [r, {"d": d}, None, {"est": est}]))
    x, sub, p, cost = g["core"]["x"], g["subs"], g["plan"], g["cost"]
    turnover = float(np.median([c * v for c, v in zip(d["c"][-20:], d["v"][-20:])]))
    T = min(100, max(0, (math.log10(turnover) - 5) * 100 / 3))
    S = 100 * (1 - 0.0005 / 0.01)
    assert x["turnover"] == pytest.approx(turnover) and sub["liquidity"] == pytest.approx(0.5 * T + 0.5 * S)
    a, rt = x["atrPct"], 0.0005 + 2 * 0.000014
    sweet = 0 if a <= 0.005 else (a - 0.005) / 0.01 * 100 if a < 0.015 else 100 if a <= 0.04 else (0.10 - a) / 0.06 * 100 if a < 0.10 else 0
    assert cost["roundTrip"] == pytest.approx(rt)
    assert sub["volatility"] == pytest.approx(min(sweet, min(100, max(0, (a / rt - 1) * 25))))
    # trend and momentum: how the state did against the average stock (50 + 250 x the pool's edge)
    assert sub["trend"] == pytest.approx(50 + 250 * 0.03)
    assert sub["news"] == 50                                         # nothing due, no ex-dividend pattern
    risk, reward = p["entry"] - p["stop"], p["target"] - p["entry"]
    rr_net = (p["target"] * (1 - cost["sell"]) - p["entry"] * (1 + cost["buy"])) / (p["entry"] * (1 + cost["buy"]) - p["stop"] * (1 - cost["sell"]))
    ev_r = 0.05 - p["entry"] * rt / risk
    pp0 = 0.3 / 0.75
    ev_user_r = (pp0 * reward - (1 - pp0) * risk - p["entry"] * rt) / risk
    assert g["rrNet"] == pytest.approx(rr_net) and g["evR"] == pytest.approx(ev_r) and g["evUserR"] == pytest.approx(ev_user_r)
    # the reward score uses the lower of the two expected values (both must hold for a Buy)
    assert sub["reward"] == pytest.approx(min(min(100, max(0, (rr_net - 0.5) * 50)), min(100, max(0, 50 + 200 * min(ev_r, ev_user_r)))))
    assert g["raw"] == round(0.15 * sub["liquidity"] + 0.15 * sub["volatility"] + 0.20 * sub["trend"] + 0.15 * sub["news"] + 0.35 * sub["reward"])
    # the expected values
    pp = 0.3 / 0.75
    assert g["p"] == pytest.approx(pp)
    assert g["evUser"] == pytest.approx(pp * reward - (1 - pp) * risk - p["entry"] * rt)
    assert g["evPS"] == pytest.approx(0.05 * risk - p["entry"] * rt)
    assert g["p0"] == pytest.approx(risk / (risk + reward)) and g["pBreak"] == pytest.approx((risk + p["entry"] * rt) / (risk + reward))


def test_labels_come_only_from_the_score_and_caps_hold(tmp_path):
    rng = np.random.default_rng(7)
    calls, cases = [], []
    for _ in range(300):
        hard = ["stale"] if rng.random() < 0.15 else []
        c = {"E": 100.0, "S": float(100 - rng.uniform(1, 4)), "T": float(100 + rng.uniform(0.5, 9)), "atrPct": float(rng.uniform(0.004, 0.12)),
             "L": float(rng.uniform(0, 100)), "Tr": float(rng.uniform(20, 90)), "lev": False, "hard": hard}
        est = {"mean": float(rng.normal(0.02, 0.1)), "sd": float(rng.uniform(0.01, 0.08)), "pt": 0.3, "ps": 0.4, "pn": 0.3, "Rt": 2, "Rs": -1, "Rn": 0.1,
               "edge": {"mean": float(rng.normal(0.02, 0.05)), "sd": float(rng.uniform(0.005, 0.05)), "poolMean": 0.0}}
        nw = {"score": float(rng.uniform(0, 100)), "items": [], "resultsInWindow": bool(rng.random() < 0.1), "checked": "web" if rng.random() < 0.8 else None}
        cost = {"buy": 0.0003, "sell": 0.0003, "roundTrip": 0.0006}
        calls.append(("finish", [c, est, nw, cost])); cases.append((c, nw))
    calls.append(("monotonic", [[{"score": 75, "label": "Buy"}, {"score": 72, "label": "Watch"}]]))
    out = call(tmp_path, *calls)
    rows = []
    for (c, nw), g in zip(cases, out[:-1]):
        assert g["label"] == ("Buy" if g["score"] >= 70 else "Watch" if g["score"] >= 50 else "Avoid")
        if c["hard"]:
            assert g["score"] <= 49
        elif g["gates"]:
            assert g["score"] <= 69
        else:
            assert g["score"] == g["raw"]
        if g["label"] == "Buy":                                       # a Buy has every condition, each with 80% confidence
            assert g["probPos"] >= 0.8 and g["probUser"] >= 0.8 and g["probEdge"] >= 0.8 and g["rrNet"] >= 1.5
            assert g["evPS"] > 0 and g["evUser"] > 0
            assert not nw["resultsInWindow"] and nw["checked"] == "web" and nw["score"] >= 40 and not c["hard"]
        rows.append({"score": g["score"], "label": g["label"]})
    # no row has a worse label than a lower-scored one
    order = {"Buy": 2, "Watch": 1, "Avoid": 0}
    rows.sort(key=lambda z: -z["score"])
    assert all(order[rows[i]["label"]] <= order[rows[i - 1]["label"]] for i in range(1, len(rows)))
    assert len(out[-1]) >= 1                                            # the checker catches a wrong label


def test_a_past_week_is_played_as_stated(tmp_path):
    def path(days):                     # days: [(open, high, low, close)] in ATR units from the entry
        return f64([v for day in days for v in day])
    ks, kt = 1.0, 2.0
    weeks = {
        "gap_down": [(-1.4, -1.2, -1.6, -1.3)] + [(0, 0, 0, 0)] * 4,                       # opens under the stop: sold at the open
        "both_same_day": [(0.1, 2.5, -1.2, 0.5)] + [(0, 0, 0, 0)] * 4,                    # touches both: counted as the stop
        "target": [(0.2, 0.9, -0.3, 0.8), (0.8, 2.1, 0.6, 1.9)] + [(0, 0, 0, 0)] * 3,     # target on day 2
        "gap_up": [(2.4, 2.6, 2.3, 2.5)] + [(0, 0, 0, 0)] * 4,                            # opens above the target: sold at the open
        "neither": [(0.1, 0.5, -0.5, 0.2)] * 4 + [(0.2, 0.6, -0.4, 0.4)],                 # sold at the 5th close
    }
    tally = {"n": 0, "nt": 0, "ns": 0, "nn": 0, "rt": 0, "rs": 0, "rn": 0, "r2": 0}
    out = call(tmp_path, *[("play", [dict(tally), path(w), ks, kt]) for w in weeks.values()])
    R = dict(zip(weeks, out))
    assert R["gap_down"] == pytest.approx(-1.4) and R["both_same_day"] == pytest.approx(-1)
    assert R["target"] == pytest.approx(2.0) and R["gap_up"] == pytest.approx(2.4) and R["neither"] == pytest.approx(0.4)


def test_blend_weights_and_uncertainty(tmp_path):
    own = {"n": 100, "pt": 0.4, "ps": 0.3, "pn": 0.3, "Rt": 2, "Rs": -1, "Rn": 0.2, "mean": 0.56, "sd": 1.2}
    pool = {"n": 20000, "pt": 0.3, "ps": 0.4, "pn": 0.3, "Rt": 2, "Rs": -1, "Rn": 0.1, "mean": 0.23, "sd": 1.1}
    zero, some = call(tmp_path, ("blend", [own, pool, 0, 0.02]), ("blend", [own, pool, 0.01, 0.02]))
    assert zero["w"] == 0 and zero["mean"] == pytest.approx(0.23) and zero["sd"] == pytest.approx(0.02)
    w = 100 / (100 + 1.2 ** 2 / 0.01)
    assert some["w"] == pytest.approx(w)
    assert some["mean"] == pytest.approx(w * 0.56 + (1 - w) * 0.23)
    assert some["pt"] == pytest.approx(w * 0.4 + (1 - w) * 0.3)
    assert some["sd"] == pytest.approx(math.sqrt(1 / (1 / 0.01 + 100 / 1.44) + (1 - w) ** 2 * 0.02 ** 2))
    # the whole-plan average equals the sum of chance x average result of each outcome
    assert some["pt"] * some["Rt"] + some["ps"] * some["Rs"] + some["pn"] * some["Rn"] == pytest.approx(some["mean"], abs=1e-9)


def test_news_rules(tmp_path):
    d = bars()
    r_due = stock(d); r_due["short_term"].update({"next_results_date": "2026-12-23", "results_in_trading_days": 2})
    r_soon = stock(d); r_soon["short_term"].update({"next_results_date": "2027-01-02", "results_in_trading_days": 8})
    web = {"checked": "web", "items": [{"date": "2026-12-16", "source": "X", "title": "downgrade", "effect": -10}]}
    due, soon, checked = call(tmp_path, ("news", [r_due, {"d": d}, d["t"][-1], None]), ("news", [r_soon, {"d": d}, d["t"][-1], None]),
                              ("news", [stock(d), {"d": d}, d["t"][-1], web]))
    # an estimated results date inside the week blocks a Buy but isn't scored; one just after the week is only shown
    assert due["resultsInWindow"] and due["score"] == 50
    assert not soon["resultsInWindow"] and soon["score"] == 50
    day0 = d["t"][-1]
    iso = lambda t: __import__("datetime").date.fromordinal(__import__("datetime").date(1970, 1, 1).toordinal() + t).isoformat()
    chk_in, chk_soon = call(tmp_path, ("news", [stock(d), {"d": d}, day0, {"checked": "web", "items": [], "results": iso(day0 + 2)}]),
                            ("news", [stock(d), {"d": d}, day0, {"checked": "web", "items": [], "results": iso(day0 + 10)}]))
    assert chk_in["resultsInWindow"] and chk_in["score"] == 10      # a checked date is scored
    assert not chk_soon["resultsInWindow"] and chk_soon["score"] == 40
    assert checked["score"] == 40 and checked["checked"] == "web"
    # a quarterly dividend paid in this same week last year: flagged, unless this quarter's dividend already went ex,
    # or a checked ex-date says otherwise
    day = d["t"][-1]
    pattern = {"d": d, "div": [[day - 365 - 2 * 91, 0.5], [day - 365 - 91, 0.5], [day - 365 + 2, 0.5], [day - 91 + 2, 0.5]]}
    already = {"d": d, "div": pattern["div"] + [[day - 3, 0.5]]}
    flag, gone, xdin, xdout = call(tmp_path, ("news", [stock(d), pattern, day, None]), ("news", [stock(d), already, day, None]),
                                   ("news", [stock(d), pattern, day, {"checked": "web", "items": [], "exdiv": "1970-01-01"}]),
                                   ("news", [stock(d), {"d": d, "div": []}, day, {"checked": "web", "items": [], "exdiv": "2024-10-%02d" % 1}]))
    # a guess from earlier years is shown but not scored; this quarter's dividend already gone ex: not shown at all
    assert flag["score"] == 50 and any(it["kind"] == "dividend" and it["effect"] == 0 for it in flag["items"])
    assert gone["score"] == 50 and not any(it["kind"] == "dividend" for it in gone["items"])
    xd_in = call(tmp_path, ("news", [stock(d), {"d": d, "div": []}, day, {"checked": "web", "items": [], "exdiv": "1970-01-%02d" % 1}]))[0]
    assert xd_in["score"] == 50
    assert xdin["score"] == 50 and xdout["score"] == 50          # checked ex-dates outside the coming week don't count


def test_build_pools_only_other_securities(tmp_path):
    root = tmp_path / "data"
    for sub in ("stocks", "prices", "intraday"):
        (root / sub).mkdir(parents=True)
    index = []
    for k in range(6):
        d = bars(seed=k + 1, drift=0.0004 * (k - 2))
        r = stock(d, sid=f"S{k}")
        index.append({"id": r["id"]})
        (root / "stocks" / f"US_S{k}.json").write_text(json.dumps(r))
        (root / "prices" / f"US_S{k}.json").write_text(json.dumps({"d": d, "div": [], "results": []}))
    (root / "index.json").write_text(json.dumps(index))
    out = js("qgbuild", {"dir": str(root)}, tmp_path)
    rows = [x for x in out["rows"] if x]
    assert len(rows) == 6 and out["monotonic"] == 0
    for x in rows:
        row = x["row"]
        assert row["v"] == ("Buy" if row["g"] >= 70 else "Watch" if row["g"] >= 50 else "Avoid")
        if x["own"] and x["pool"]:
            # own weeks are never in the pool: the pool holds only the other securities' weeks in the same state
            assert x["own"]["n"] == row["est"]["n"] and x["pool"]["n"] == row["est"]["np"]
        assert row["plan"]["s"] < row["plan"]["e"] < row["plan"]["t"]


def test_plan_levels_on_price_steps_and_position_size(tmp_path):
    d = bars(start=2.2, drift=0.001, swing=0.004, step=0.005, vol=20_000_000)
    r = stock(d, market="HK", spread=0.0023, fees=0.001405, board_lot=2000)
    (g,) = call(tmp_path, ("grade", [r, {"d": d}, None, {}]))
    p, x = g["plan"], g["core"]["x"]
    on = lambda v: abs(v / 0.005 - round(v / 0.005)) < 1e-6
    assert on(p["entry"]) and on(p["stop"]) and on(p["target"]) and on(p["entryLo"])
    A, E = x["atr"], p["entry"]
    S0 = x["low10"] - 0.25 * A
    if 0.75 * A <= E - S0 <= 2.5 * A:
        assert p["stop"] == pytest.approx(math.floor(S0 / 0.005 + 1e-9) * 0.005)
    assert p["stop"] < E < p["target"] and p["target"] - E <= 2 * (E - p["stop"]) + 0.005 + 1e-9
    acc = {"amount": 10000, "currency": "USD", "riskPct": 0.01, "fx": 7.831}
    (z,) = call(tmp_path, ("size", [g, r, acc]))
    c = g["cost"]
    per = p["entry"] * (1 + c["buy"]) - p["stop"] * (1 - c["sell"])
    budget = 10000 * 7.831 * 0.01
    want = min(math.floor(budget / per / 2000 + 1e-9) * 2000, math.floor(78310 / (p["entry"] * (1 + c["buy"])) / 2000 + 1e-9) * 2000)
    assert z["shares"] == want and z["shares"] % 2000 == 0 and z["risk"] <= budget + 1e-9


def test_model_rank_counts_only_where_it_passed_its_test(tmp_path):
    # the model's rank becomes an edge in risk units and is averaged with the chart edge, only where its market passed
    passed = {"weights": {"1": 0, "3": 2.9, "5": 0},
              "tests": {"3": {"top_decile": {"net_mean": 0.0035, "net_se": 0.0014, "gross_mean": 0.0037, "gross_se": 0.0014}}}}
    failed = {"weights": {"1": 1.5, "3": 3.2, "5": 2.6},
              "tests": {h: {"top_decile": {"net_mean": -0.003, "net_se": 0.001, "gross_mean": 0.001, "gross_se": 0.001}} for h in "135"}}
    ev_ok, ev_no, scale, used, unused, etf = call(
        tmp_path, ("modelEvidence", [passed]), ("modelEvidence", [failed]), ("modelScale", [0.0037, 0.04]),
        ("trendParts", [0.02, 90, {"ok": True, "c": 0.2}]), ("trendParts", [0.02, 90, {"ok": False, "c": None}]),
        ("trendParts", [0.02, None, {"ok": True, "c": 0.2}]))
    assert ev_ok["ok"] and ev_ok["z"] == pytest.approx(0.0035 / 0.0014) and ev_ok["g"] == pytest.approx(0.0037)
    assert not ev_no["ok"] and ev_no["z"] == pytest.approx(-3.0) and ev_no["zGross"] == pytest.approx(1.0)
    assert scale == pytest.approx(0.0037 / (0.45 * 0.04))
    chart = 50 + 250 * 0.02
    assert used["used"] and used["edgeModel"] == pytest.approx(0.2 * 0.4)
    assert used["score"] == pytest.approx(50 + 250 * (0.5 * 0.02 + 0.5 * 0.08))
    assert unused["score"] == pytest.approx(chart) and not unused["used"]
    assert etf["score"] == pytest.approx(chart) and not etf["used"]
