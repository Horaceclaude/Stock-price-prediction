"""The stock page's "When to sell" maths (site/sellcore.js), checked from Python:
- every sell plan against an independent reference written here, on many real-style bars (gaps, missing values,
  levels already passed today, costs and dividends);
- the simulated day's gap, high and low against the exact Brownian-bridge touch probabilities;
- what each plan would already have done since a buy date, on a hand-made price history;
- the worst stretch, the random draws of real days and the small helpers;
- the accuracy check: calibrated when the model is the true one, clearly off when it is not.
Needs Node.js (present on GitHub's runners); skipped where it is missing."""
import math

import numpy as np
import pytest
from scipy import integrate, stats

from engine.pipeline import shortterm as ST
from tests.test_site_js import NODE, js

pytestmark = pytest.mark.skipif(NODE is None, reason="Node.js not installed")
PLANS = ["now", "keep", "stop", "take", "bracket", "trail", "half"]


# ------------------------------------------------------------------ reference implementation (written separately)
def ref_rel(d):
    t, g, h, l, c = [], [], [], [], []
    for k in range(1, len(d["c"])):
        p, cc = d["c"][k - 1], d["c"][k]
        if not (p and p > 0 and cc and cc > 0):
            continue
        o = d["o"][k] if d["o"][k] and d["o"][k] > 0 else cc
        hh = max(d["h"][k] if d["h"][k] and d["h"][k] > 0 else cc, o, cc)
        ll = min(d["l"][k] if d["l"][k] and d["l"][k] > 0 else cc, o, cc)
        t.append(d["t"][k]); g.append(math.log(o / p)); h.append(math.log(hh / p)); l.append(math.log(ll / p)); c.append(math.log(cc / p))
    return t, g, h, l, c


def ref_plans(o, h, l, c, H, opt):
    """One path of daily bars (logs relative to today's price): (value, day sold or -1, log sale price) per plan."""
    S0, sh, cost, dv = opt["S0"], opt["shares"], opt["cost"], opt["divDaily"]
    ref = opt["ref"]
    bS = math.log(ref * (1 - opt["stop"]) / S0) if 0 < opt["stop"] < 1 else -math.inf
    bT = math.log(ref * (1 + opt["take"]) / S0) if opt["take"] > 0 else math.inf
    trK = math.log(1 - opt["trail"]) if 0 < opt["trail"] < 1 else -math.inf
    pk0 = math.log(max(opt["peak0"], S0) / S0)
    cash = lambda x: S0 * math.exp(x) * (1 - cost)
    div = [0.0]
    for t in range(H):
        div.append(div[-1] + dv * S0 * math.exp(c[t]))
    keep = sh * (cash(c[H - 1]) + div[H])
    out = {"now": (sh * cash(0), 0, 0.0), "keep": (keep, -1, None)}

    def single(below, above):
        if 0 <= below or 0 >= above:
            return sh * cash(0), 0, 0.0
        for t in range(H):
            if o[t] <= below or o[t] >= above:
                return sh * (cash(o[t]) + div[t]), t + 1, o[t]
            hd, hu = l[t] <= below, h[t] >= above
            if hd and hu:
                x = below if o[t] - below <= above - o[t] else above
            elif hd:
                x = below
            elif hu:
                x = above
            else:
                continue
            return sh * (cash(x) + div[t]), t + 1, x
        return keep, -1, None

    out["stop"], out["take"], out["bracket"] = single(bS, math.inf), single(-math.inf, bT), single(bS, bT)

    def trail_from(t0, pk, qty):
        for t in range(t0, H):
            if o[t] <= pk + trK:
                return qty * (cash(o[t]) + div[t]), t + 1, o[t]
            lvl = max(pk, o[t]) + trK
            if l[t] <= lvl:
                return qty * (cash(lvl) + div[t]), t + 1, lvl
            pk = max(pk, h[t])
        return qty * (cash(c[H - 1]) + div[H]), -1, None

    out["trail"] = (sh * cash(0), 0, 0.0) if 0 <= pk0 + trK else trail_from(0, pk0, sh)
    half = sh / 2
    if 0 >= bT:
        rest = half * cash(0) if 0 <= pk0 + trK else trail_from(0, pk0, half)[0]
        out["half"] = (half * cash(0) + rest, 0, 0.0)
    else:
        pk, done = pk0, None
        for t in range(H):
            if o[t] >= bT:
                done = (t + 1, o[t])
            elif h[t] >= bT:
                done = (t + 1, bT)
            pk = max(pk, h[t])
            if done:
                break
        if not done:
            out["half"] = (keep, -1, None)
        else:
            k1, x1 = done
            out["half"] = (half * (cash(x1) + div[k1 - 1]) + trail_from(k1, max(pk, x1), half)[0], k1, x1)
    return out


def synth_daily(n=700, seed=3, vol=0.022, gapvol=0.01):
    """Real-style daily bars: gaps (sometimes big), wide days, a missing open and a missing close."""
    rng = np.random.default_rng(seed)
    t, o, h, l, c = [19000], [50.0], [50.5], [49.5], [50.0]
    for k in range(1, n):
        prev = c[-1]
        op = prev * math.exp(rng.normal(0, gapvol) + (rng.random() < 0.04) * rng.normal(0, 0.07))
        cl = op * math.exp(rng.normal(0, vol))
        t.append(t[-1] + 1); o.append(op); c.append(cl)
        h.append(max(op, cl) * math.exp(abs(rng.normal(0, vol / 2)))); l.append(min(op, cl) * math.exp(-abs(rng.normal(0, vol / 2))))
    o[37] = None                      # a bar with only a close
    c[300] = None                     # a missing day: it and the next day are skipped
    return {"t": t, "o": o, "h": h, "l": l, "c": c}


# ------------------------------------------------------------------ the plans
def test_sell_plans_match_the_reference_on_real_style_bars(tmp_path):
    d = synth_daily()
    S0 = 50.0
    base = dict(S0=S0, shares=10, ref=S0, stop=0.04, take=0.06, trail=0.05, peak0=S0, cost=0.001, divDaily=0.0002, paid=48.0, limit=0.1)
    variants = [
        base,
        dict(base, ref=S0 / 0.96 * 1.02, peak0=60.0),          # stop level above today's price; trailing already past
        dict(base, ref=S0 / 1.06 * 0.98, trail=0.03, cost=0.0035),   # take-profit level below today's price
        dict(base, stop=0.0, take=0.0, trail=0.0),                # no orders at all
    ]
    tasks = [{"kind": "history", "d": d, "H": H, "opt": v} for H in (1, 5, 21) for v in variants]
    res = js("sell", {"tasks": tasks}, tmp_path)
    rt, rg, rh, rl, rc = ref_rel(d)
    for task, out in zip(tasks, res):
        assert out["rel"]["t"] == rt
        np.testing.assert_allclose(out["rel"]["c"], rc, rtol=0, atol=1e-12)
        np.testing.assert_allclose(out["rel"]["g"], rg, rtol=0, atol=1e-12)
        H, opt = task["H"], task["opt"]
        starts = list(range(0, len(rc) - H))
        assert out["starts"] == starts
        refs = []
        for s in starts:
            x, path = 0.0, {"o": [], "h": [], "l": [], "c": []}
            for t in range(H):
                k = s + 1 + t
                path["o"].append(x + rg[k]); path["h"].append(x + rh[k]); path["l"].append(x + rl[k]); x += rc[k]; path["c"].append(x)
            refs.append(ref_plans(path["o"], path["h"], path["l"], path["c"], H, opt))
        n = len(starts)
        for p in PLANS:
            vals = np.array([r[p][0] for r in refs])
            np.testing.assert_allclose(out["raw"][p], vals, rtol=1e-11, atol=1e-9, err_msg=f"{p} H={H} {opt}")
            sold = np.array([r[p][1] >= 0 for r in refs])
            now = np.array([r[p][1] == 0 for r in refs])
            end = np.array([sum(rc[s + 1:s + 1 + H]) for s in starts])
            early = np.array([r[p][1] >= 0 and end[i] > r[p][2] for i, r in enumerate(refs)])
            st = out["plans"][p]
            assert st["sold"] == pytest.approx(sold.mean(), abs=1e-12) and st["now"] == pytest.approx(now.mean(), abs=1e-12)
            assert st["early"] == pytest.approx(early.mean(), abs=1e-12)
            assert st["mean"] == pytest.approx(vals.mean(), rel=1e-12)
            assert st["median"] == pytest.approx(np.quantile(vals, 0.5), rel=1e-12)
            assert st["p5"] == pytest.approx(np.quantile(vals, 0.05), rel=1e-12)
            paidV = opt["shares"] * opt["paid"]
            assert st["below_paid"] == pytest.approx((vals < paidV).mean(), abs=1e-12)
            assert st["over_limit"] == pytest.approx((vals < paidV * (1 - opt["limit"])).mean(), abs=1e-12)
        assert out["p_up"] == pytest.approx((np.array([sum(rc[s + 1:s + 1 + H]) for s in starts]) > 0).mean(), abs=1e-12)
        assert n > 600
    # the special cases really happened in these tests
    by = {(t["H"], i % 4): r for i, (t, r) in enumerate(zip(tasks, res))}
    assert by[(5, 1)]["plans"]["stop"]["now"] == 1 and by[(5, 1)]["plans"]["trail"]["now"] == 1
    assert by[(5, 2)]["plans"]["take"]["now"] == 1 and by[(5, 2)]["plans"]["half"]["now"] == 1
    assert by[(21, 3)]["plans"]["stop"]["sold"] == 0 and by[(21, 3)]["plans"]["trail"]["sold"] == 0
    assert 0.1 < by[(21, 0)]["plans"]["stop"]["sold"] < 0.9 and 0.1 < by[(21, 0)]["plans"]["half"]["sold"] < 0.9


def test_sell_plans_fill_like_real_orders_on_hand_made_days(tmp_path):
    """Gap through a stop fills at the open; a touch fills at the level; a gap above a take-profit fills at the open;
    both levels in one day: the one nearer the open first; the trailing stop follows the highs."""
    L = math.log
    days = [  # o, h, l, c as prices with today's price 100
        (101, 103, 99, 102),     # day 1: nothing (stop 95, take 110, trailing 92% of the high)
        (102, 104, 96, 97),      # day 2: trailing level 103*0.92=94.76, low 96: nothing
        (94, 96, 93, 95.5),      # day 3: opens below the stop and the trailing level: both fill at the open 94
        (96, 112, 95.5, 111),    # day 4: take-profit touched: fills at 110
    ]
    o, h, l, c = ([L(x[i] / 100) for x in days] for i in range(4))
    # a day before "today" (the backtest enters at a day's close, so today needs a previous close), today, 4 days
    P = {"t": list(range(19998, 20004)), "o": [100, 100] + [x[0] for x in days], "h": [100, 100] + [x[1] for x in days],
         "l": [100, 100] + [x[2] for x in days], "c": [100, 100] + [x[3] for x in days]}
    opt = dict(S0=100.0, shares=2, ref=100.0, stop=0.05, take=0.10, trail=0.08, peak0=100.0, cost=0.0, divDaily=0.0, paid=100.0, limit=0.1)
    out = js("sell", {"tasks": [{"kind": "history", "d": P, "H": 4, "opt": opt}]}, tmp_path)[0]
    raw = {p: v[0] for p, v in out["raw"].items()}
    assert raw["stop"] == pytest.approx(2 * 94) and raw["trail"] == pytest.approx(2 * 94) and raw["bracket"] == pytest.approx(2 * 94)
    assert raw["take"] == pytest.approx(2 * 110) and raw["keep"] == pytest.approx(2 * 111) and raw["now"] == pytest.approx(200)
    assert raw["half"] == pytest.approx(110 + 111)          # half at 110 on day 4, the rest still held at the last close
    # both levels inside one day: the nearer one to the open is counted first
    P2 = dict(P, o=[100, 100, 96], h=[100, 100, 111], l=[100, 100, 94], c=[100, 100, 100], t=[1, 2, 3])
    P3 = dict(P2, o=[100, 100, 109])
    r2, r3 = js("sell", {"tasks": [{"kind": "history", "d": P2, "H": 1, "opt": opt}, {"kind": "history", "d": P3, "H": 1, "opt": opt}]}, tmp_path)
    assert r2["raw"]["bracket"][0] == pytest.approx(2 * 95) and r3["raw"]["bracket"][0] == pytest.approx(2 * 110)
    # a gap above the take-profit fills at the (higher) open
    P4 = dict(P2, o=[100, 100, 113], h=[100, 100, 115], l=[100, 100, 112], c=[100, 100, 114])
    assert js("sell", {"tasks": [{"kind": "history", "d": P4, "H": 1, "opt": opt}]}, tmp_path)[0]["raw"]["take"][0] == pytest.approx(2 * 113)


def test_sell_day_bars_touch_levels_with_the_brownian_bridge_odds(tmp_path):
    v, s = 0.0004, 0.37
    sd = math.sqrt(v)
    b, b2 = -1.0 * sd, 1.2 * sd
    out = js("sell", {"tasks": [{"kind": "bridge", "n": 400000, "v": v, "s": s, "b": b, "b2": b2, "seed": 11}]}, tmp_path)[0]
    assert out["bad"] == 0 and out["same"] == 400000      # high >= open and close >= low; closes untouched
    w, so = (1 - s) * v, math.sqrt(s * v)
    phi = lambda x: stats.norm.pdf(x, 0, so)
    p_open = stats.norm.cdf(b / so)
    p_low = p_open + integrate.quad(lambda x: 2 * stats.norm.cdf((b - x) / math.sqrt(w)) * phi(x), b, 12 * so)[0]
    p_high = stats.norm.sf(b2 / so) + integrate.quad(lambda x: 2 * stats.norm.cdf((x - b2) / math.sqrt(w)) * phi(x), -12 * so, b2)[0]
    assert out["p_open"] == pytest.approx(p_open, abs=0.003)
    assert out["p_low"] == pytest.approx(p_low, abs=0.003)
    assert out["p_high"] == pytest.approx(p_high, abs=0.003)
    assert out["p_low"] > out["p_open"] + 0.15            # touches during the day matter


def test_sell_model_bars_keep_the_simulator_closes(tmp_path):
    rng = np.random.default_rng(4)
    sim = {"garch": {"omega": 2e-6, "alpha": 0.03, "gamma": 0.1, "beta": 0.9, "nu": 6, "var0": 1.5e-4},
           "shocks": ST.shock_points(rng.standard_t(5, 900)), "jumps": {}, "h": {"5": {"mu": 0.001, "var": 0.0008}}}
    opt = dict(S0=20.0, shares=100, ref=20.0, stop=0.03, take=0.05, trail=0.03, peak0=20.0, cost=0.0005, divDaily=0.0, paid=20.0, limit=0.1)
    out = js("sell", {"tasks": [{"kind": "model", "sim": sim, "H": 5, "n": 20000, "seed": 3, "s": 0.4, "opt": opt}]}, tmp_path)[0]
    assert out["bad"] == 0 and out["diff"] == 0
    # with a positive forecast the price ends higher more often than not, and orders that sell early sell sometimes
    assert 0.5 < out["p_up"] < 0.6
    assert 0.2 < out["plans"]["stop"]["sold"] < 0.5 and out["plans"]["keep"]["sold"] == 0 and out["plans"]["now"]["sold"] == 1
    # a stop protects the bad case and costs a little on average (here the forecast is positive)
    assert out["plans"]["stop"]["p5"] > out["plans"]["keep"]["p5"]


# ------------------------------------------------------------------ the real past
def test_sell_replay_since_the_buy_date(tmp_path):
    bars = [  # t, o, h, l, c (paid 100 on day 100)
        (99, 98, 99, 97, 98), (100, 99, 101, 98, 100), (101, 101, 103, 99, 102), (102, 102, 104, 96, 97),
        (103, 94, 96, 93, 95.5), (104, 96, 112, 95.5, 111), (105, 105, 106, 102, 104), (106, 100, 100, 88, 89)]
    B = [{"t": t, "o": o, "h": h, "l": l, "c": c, "weekly": False} for t, o, h, l, c in bars]
    opt = {"paid": 100.0, "ref": 100.0, "stop": 0.05, "take": 0.10, "trail": 0.08, "limit": 0.10}
    r = js("sell", {"tasks": [{"kind": "replay", "bars": B, "buyDay": 100, "opt": opt}]}, tmp_path)[0]
    assert r["from"] == 101 and r["bars"] == 6 and r["weekly"] is False
    assert r["stop"] == {"t": 103, "price": 94} and r["take"] == {"t": 104, "price": pytest.approx(110)}
    assert r["bracket"] == {"t": 103, "price": 94, "which": "stop"} and r["trail"] == {"t": 103, "price": 94}
    assert r["half"]["t"] == 104 and r["half"]["price"] == pytest.approx(110) and r["half"]["t2"] == 105
    assert r["half"]["price2"] == pytest.approx(112 * 0.92) and r["half_open"] is False
    assert r["limit"] == {"t": 106, "close": 89} and r["peak"] == 112 and r["peak_day"] == 104 and r["low"] == 88 and r["low_day"] == 106
    # nothing after the buy date yet
    assert js("sell", {"tasks": [{"kind": "replay", "bars": B, "buyDay": 106, "opt": opt}]}, tmp_path)[0] is None


def test_sell_absolute_bars_join_weekly_then_daily(tmp_path):
    P = {"w": {"t": [10, 17], "o": [5, 6], "h": [6, 7], "l": [4, 5], "c": [5.5, 6.5]},
         "d": {"t": [18, 19], "o": [6.5, None], "h": [7, 7.2], "l": [6, 6.4], "c": [6.8, 7.0]}}
    out = js("sell", {"tasks": [{"kind": "absbars", "P": P}]}, tmp_path)[0]
    assert [b["t"] for b in out] == [10, 17, 18, 19] and [b["weekly"] for b in out] == [True, True, False, False]
    assert out[3]["o"] == 7.0 and out[3]["l"] == 6.4                 # a missing open takes the close


def test_sell_worst_stretch_and_real_day_draws(tmp_path):
    d = synth_daily(400, seed=9)
    w_out, real = js("sell", {"tasks": [{"kind": "worst", "d": d, "len": 21},
                                        {"kind": "real", "d": d, "n": 50, "T": 30, "seed": 5, "from": 40, "to": 90}]}, tmp_path)
    c = np.array(w_out["c"])
    sums = np.array([c[k:k + 21].sum() for k in range(len(c) - 20)])
    k = int(np.argmin(sums))
    assert w_out["w"]["from"] == k and w_out["w"]["to"] == k + 21
    assert w_out["w"]["ret"] == pytest.approx(math.expm1(sums[k]), rel=1e-12) and w_out["w"]["t0"] == w_out["t"][k]
    # every simulated day is one whole real day from the window 40..89 (gap, high, low and close together)
    rel = real["rel"]
    days = {tuple(round(v, 12) for v in (rel["g"][k], rel["h"][k], rel["l"][k], rel["c"][k])): k for k in range(len(rel["c"]))}
    n, T = real["n"], real["T"]
    for i in range(n):
        x = 0.0
        for t in range(T):
            j = t * n + i
            key = tuple(round(v, 12) for v in (real["o"][j] - x, real["h"][j] - x, real["l"][j] - x, real["c"][j] - x))
            assert key in days and 40 <= days[key] < 90
            x = real["c"][j]


def test_sell_helpers(tmp_path):
    st = [{"spread": 1.49e-5, "fees_per_side": 1.4e-5}, {"spread": 0.0005865, "fees_per_side": 0.001405, "stamp_duty": True},
          {"round_trip_cost": 0.004}, {}]
    days = [[20805, 20808], [20808, 20815], [20800, 20800]]       # Fri 18 Dec 2026 -> Mon 21 Dec; a week; none
    out = js("sell", {"tasks": [{"kind": "helpers", "st": st, "days": days,
                                 "lv": {"S0": 100, "ref": 90, "stop": 0.1, "take": 0.2, "trail": 0.05, "peak0": 120}}]}, tmp_path)[0]
    assert out["cost"] == pytest.approx([1.49e-5 / 2 + 1.4e-5, 0.0005865 / 2 + 0.001405, 0.002, 0.0])
    ep = np.datetime64("1970-01-01")
    D = lambda k: ep + np.timedelta64(k, "D")
    assert out["weekdays"] == [int(np.busday_count(D(a + 1), D(b + 1))) for a, b in days] == [1, 5, 0]
    assert out["levels"] == pytest.approx({"stop": 81.0, "take": 108.0, "trail": 114.0, "peak": 120.0})


# ------------------------------------------------------------------ the accuracy check
def synth_model_days(N, g, s, seed):
    """Daily bars drawn from the model itself: GJR-GARCH with normal shocks, an overnight gap carrying share s of the
    day's variance and the high and low of the Brownian bridge between the open and the close. Also returns each
    day's true variance (known the evening before), which plays the site's out-of-sample forecast."""
    rng = np.random.default_rng(seed)
    hv = g["omega"] / (1 - g["alpha"] - g["gamma"] / 2 - g["beta"])
    t, o, h, l, c, var = [20000], [100.0], [100.0], [100.0], [100.0], []
    for _ in range(N):
        var.append(hv)
        eps = math.sqrt(hv) * rng.standard_normal()
        op = s * eps + math.sqrt(s * (1 - s) * hv) * rng.standard_normal()
        w, d2 = (1 - s) * hv, (eps - op) ** 2
        hi = 0.5 * (op + eps + math.sqrt(d2 - 2 * w * math.log(rng.random())))
        lo = 0.5 * (op + eps - math.sqrt(d2 - 2 * w * math.log(rng.random())))
        p = c[-1]
        t.append(t[-1] + 1); o.append(p * math.exp(op)); h.append(p * math.exp(hi)); l.append(p * math.exp(lo)); c.append(p * math.exp(eps))
        hv = g["omega"] + (g["alpha"] + g["gamma"] * (eps < 0)) * eps * eps + g["beta"] * hv
    return {"t": t, "o": o, "h": h, "l": l, "c": c}, {"t": t[1:], "v": var}


def test_sell_accuracy_check_is_calibrated_when_the_model_is_true_and_flags_a_wrong_one(tmp_path):
    g = {"omega": 4e-6, "alpha": 0.03, "gamma": 0.08, "beta": 0.9}
    s = 0.37
    d, oos = synth_model_days(3000, g, s, seed=21)
    q = stats.norm.ppf(np.linspace(0.0005, 0.9995, 512))
    pool = list((q - q.mean()) / q.std())
    sim = {"garch": dict(g, nu=1e6, var0=oos["v"][0]), "shocks": pool, "jumps": {}}
    base = {"H": 5, "stop": 0.03, "take": 0.04, "sim": sim, "share": s, "mu": 0.0, "m": 200, "seed": 2, "beta": 1}
    last = dict(oos, t=oos["t"][-1000:], v=oos["v"][-1000:])        # forecasts only for the last 1,000 days
    wrong = dict(last, v=[4 * v for v in last["v"]])                 # a forecast with twice the true volatility
    good, bad = js("sell", {"tasks": [{"kind": "accuracy", "d": d, "opt": dict(base, oos=oos)},
                                      {"kind": "accuracy", "d": d, "opt": dict(base, oos=wrong)},
                                      {"kind": "accuracy", "d": d, "opt": dict(base, oos=last)}]}, tmp_path)[:2]
    assert good["days"] == 3000 - 5 and sum(b["n"] for b in good["stop"]["bins"]) == good["days"]
    assert bad["days"] == 1000 - 5 + 1        # only entries whose next day has a forecast (the first is the day before)
    for ev in ("stop", "take", "up"):
        assert abs(good[ev]["said"] - good[ev]["happened"]) < 0.035, (ev, good[ev]["said"], good[ev]["happened"])
    # the true model's chances beat always saying the overall rate (timing adds skill for touches)
    assert good["stop"]["brier"] < good["stop"]["brier_base"] and good["take"]["brier"] < good["take"]["brier_base"]
    # a model with too much volatility promises far more touches than really happen
    assert bad["stop"]["said"] - bad["stop"]["happened"] > 0.08 and bad["take"]["said"] - bad["take"]["happened"] > 0.08


def test_sell_volatility_correction_and_data_errors(tmp_path):
    """The correction pulls the forecast towards the usual level (and leaves it alone at that level); real-day draws
    and the worst stretch ignore one-day moves beyond x4 or -75% (data errors)."""
    rho = 0.97
    def path_var(v1, a, H):
        return H * a + (v1 - a) * (1 - rho ** H) / (1 - rho)
    d = synth_daily(400, seed=5)
    d["c"][200] = d["c"][199] * 20                                 # a jump of x20 for one day (a reused code)
    d["o"][200], d["h"][200], d["l"][200] = d["c"][200], d["c"][200], d["c"][200]
    out = js("sell", {"tasks": [
        {"kind": "corr", "cases": [[5 * 4e-4, 4e-4, 1e-4, 5, rho, 0.6], [5e-4, 1e-4, 1e-4, 5, rho, 0.6], [5 * 2.5e-5, 2.5e-5, 1e-4, 5, rho, 0.6],
                                   [3e-4, 4e-4, 1e-4, 1, rho, 1.0]], "d": d},
        {"kind": "real", "d": d, "n": 400, "T": 25, "seed": 3, "from": 0, "to": None},
        {"kind": "worst", "d": d, "len": 21}]}, tmp_path)
    corr, real, worst = out
    v1c = 4e-4 ** 0.6 * 1e-4 ** 0.4
    assert corr["cases"][0]["v1"] == pytest.approx(v1c) and corr["cases"][0]["vH"] == pytest.approx(5 * 4e-4 * path_var(v1c, 1e-4, 5) / path_var(4e-4, 1e-4, 5))
    assert corr["cases"][0]["vH"] < 5 * 4e-4                     # a high forecast is lowered
    assert corr["cases"][1] == pytest.approx({"vH": 5e-4, "v1": 1e-4})   # at the usual level: unchanged
    assert corr["cases"][2]["vH"] > 5 * 2.5e-5                   # a low forecast is raised
    assert corr["cases"][3] == pytest.approx({"vH": 3e-4, "v1": 4e-4})   # beta 1: the raw forecast
    # usual level: mean squared move of the last 250 days, its wildest 1% and the data error left out
    rt, rg, rh, rl, rc = ref_rel(d)
    last = len(rc) - 1
    sq = sorted(c * c for c in rc[last - 249:last + 1] if abs(c) <= math.log(4))
    sq = sq[:int(len(sq) * 0.99)]
    assert corr["usual"] == pytest.approx(sum(sq) / len(sq), rel=1e-12)
    # the x20 day is never drawn, and the worst stretch does not use it
    big = max(abs(real["c"][j] - (real["c"][j - real["n"]] if j >= real["n"] else 0.0)) for j in range(len(real["c"])))
    assert big < math.log(4)
    assert not (worst["w"]["from"] <= 199 < worst["w"]["to"]) or worst["w"]["ret"] > -0.99
