"""Can it rise or drop? The chance shown for a score (moves() of scripts/research/quick_stats.py, move() of site/quickgrade.js), the block on
a stock's page, the cell in the lists; one score on every page whatever fees the reader fills in; and fair words for past results."""
from __future__ import annotations

import json
import re

import numpy as np
import pytest

from tests.test_quick_grade import ROOT, STATS, call, research  # noqa: F401  (research: the fixture with the script)
from tests.test_site_js import NODE, js

pytestmark = pytest.mark.skipif(NODE is None, reason="Node.js is not installed")
NUM = lambda x: float(x.replace("−", "-"))      # noqa: E731


# ---------------------------------------------------------------------- the measurement
def world(edge=.06, years=range(2015, 2027), stocks=60, seed=3, after=None):
    """made-up prices: a stock with a high score ends higher more often by `edge`; from the year `after` on the opposite holds"""
    rng, days = np.random.default_rng(seed), 60
    yr = np.repeat(list(years), days)
    n = len(yr)
    sc = np.repeat(rng.choice([25., 35., 45., 55., 65.], (n // 5, stocks)), 5, axis=0)
    e = np.full(n, edge)
    if after:
        e[yr >= after] = -edge
    step = rng.normal(0, .01, (n, stocks)) + (np.roll(sc, 1, axis=0) - 45) / 20 * e[:, None] * .02
    c = 100 * np.exp(np.cumsum(step, 0))
    o = np.vstack([c[:1], c[:-1]])
    day = np.concatenate([np.datetime64(f"{y}-02-02").astype(int) + np.arange(days) for y in years])
    D = {"c": c, "o": o, "n": np.full(c.shape, .02), "S": np.ones(c.shape, bool), "E": np.zeros(c.shape, bool), "yr": yr, "T": day}
    D["E"][:, :12], D["S"][:, :12] = True, False
    return D, sc, np.zeros(n, int)


def test_the_chance_follows_the_score_and_uses_only_the_past(research):
    D, sc, st = world()
    M = research.moves(D, sc, st)["stock"]
    assert M["at"] == [25, 35, 45, 55, 65] and M["add"] == sorted(M["add"]) and M["add"][0] < -.03 and M["add"][-1] > .03 and M["n"] == (len(D["yr"]) - 5) * 48 and sum(M["cases"]) == int((D["yr"][:-5] >= 2018).sum() * 48)
    f = D["c"][5:] / D["o"][1:-4] - 1
    assert M["up"] == pytest.approx((f[:, 12:] > 0).mean(), abs=1e-4) and M["days"] == len(f)
    lo, hi = np.quantile(f[:, 12:] / .02, [.1, .9])
    assert (M["lo"], M["hi"]) == (pytest.approx(lo, abs=1e-3), pytest.approx(hi, abs=1e-3)) and .7 < M["inside"] < .9
    assert all(abs(a - b) < .05 for a, b, _ in M["said"]) and sum(k for *_, k in M["said"]) == int((D["yr"][:-5] >= 2020).sum() * 48)
    # the pattern turns round in 2024: what was said for the years before that stays the same to the last digit, and the check shows the damage
    turned = research.moves(*world(after=2024))["stock"]
    a, b = (max(abs(p - q) for p, q, _ in x["said"]) for x in (M, turned))
    assert b > a + .02


def test_thin_evidence_is_shrunk_and_a_higher_score_never_gets_a_lower_chance(research):
    D, sc, st = world(edge=0)                                      # nothing to find: the chance stays at the average
    M = research.moves(D, sc, st)["stock"]
    assert max(abs(x) for x in M["add"]) < .02                # the raw differences reach 0.02 to 0.03
    assert research.level([.1, .3, .2, .4], [1, 1, 3, 1]) == pytest.approx([.1, .225, .225, .4])
    assert research.level([.3, .2, .1], [1, 1, 1]) == pytest.approx([.2] * 3)


# ---------------------------------------------------------------------- the published table
@pytest.mark.parametrize("m", ["US", "HK"])
@pytest.mark.parametrize("k", ["stock", "fund"])
def test_the_published_table_held_in_years_it_had_not_seen(m, k):
    M = STATS["markets"][m]["moves"][k]
    assert .40 < M["up"] < .60 and 0 < M["se"] < .02 and M["add"] == sorted(M["add"]) and len(M["at"]) == len(M["add"]) == len(M["add_se"]) == len(M["cases"]) >= 4
    assert M["at"] == sorted(M["at"]) and all(.35 < M["up"] + x < .65 for x in M["add"]) and -3 < M["lo"] < -1 < 1 < M["hi"] < 3
    assert .75 < M["inside"] < .85                                  # "8 out of 10"
    n = sum(q[2] for q in M["said"])
    off = sum(abs(a - b) * q for a, b, q in M["said"]) / n
    assert n > 30_000 and off < (.015 if k == "stock" else .06)     # what was said and what came true, on average


# ---------------------------------------------------------------------- the browser's reading of it
S = {"last": "2026-12-24", "moves": {"stock": {"up": .46, "se": .006, "n": 1_484_720, "days": 5000, "first": "2005-01-03", "at": [26, 35, 62], "add": [-.03, 0, .03], "add_se": [.004, .002, .005], "cases": [1, 2, 3], "lo": -1.8, "hi": 1.9, "inside": .8, "said": [[.44, .443, 1000], [.49, .5, 500]]}}}


def test_a_name_held_at_64_never_borrows_the_chance_of_the_buys(tmp_path, research):
    M = {**S["moves"]["stock"], "at": [26, 62, 73], "add": [-.03, .01, .09], "add_se": [.004, .005, .02]}
    got = call(tmp_path, *[("move", [{"moves": {"stock": M}}, False, s, .02]) for s in (60, 62, 64, 65, 73, 95)])
    assert [round(x["up"] - .46, 4) for x in got] == [round(-.03 + .04 * 34 / 36, 4), .01, .01, .09, .09, .09]
    assert research.at_score(np.array([60, 62, 64, 65, 73, 95]), M["at"], M["add"]).round(4).tolist() == [round(x["up"] - .46, 4) for x in got]


def test_the_chance_for_a_score(tmp_path):
    mv = lambda *a: ("move", [S, *a])      # noqa: E731
    low, a, mid, top, fund, hard, none = call(tmp_path, mv(False, 10, .02), mv(False, 35, .02), mv(False, 48.5, .02), mv(False, 90, .05), mv(True, 50, .02), mv(False, 50, .02, ["leveraged"]), ("move", [{}, False, 50, .02]))
    assert (low["up"], a["up"], mid["up"], top["up"]) == tuple(pytest.approx(x) for x in (.43, .46, .475, .49)) and low["avg"] == .46
    assert mid["se"] == pytest.approx((.006 ** 2 + .0035 ** 2) ** .5) and (top["lo"], top["hi"]) == (pytest.approx(-.09), pytest.approx(.095))
    assert (low["lean"], a["lean"], mid["lean"], top["lean"]) == (-2, -1, -1, 0)                   # 49% with a standard error of 0.8 points can't be told from even
    assert fund is hard is none is None


WEEK = {"first": 2018, "split": .47, "b": [0] * 12, "check": {q: {"n": 1000, "said": .24, "came": c, "tenths": [[.1, .11]] * 9 + [[.35, .34]]} for q, c in (("up", .241), ("down", .279))},
        "years": [[2018, .23, .21, .238, .282], [2025, .24, .28, .28, .23]]}
ROW = {"wk": [.2341, .1957], "g": 66, "v": "Watch", "m": "HK", "pts": {"moment": 10, "strength": 15, "news": 5, "safety": 12}, "plan": {"e": 50, "s": 48.5, "t1": 51, "t": 52, "rr": 1.33}, "f": {"atrp": .02}, "state": "normal", "hard": [], "danger": [], "gates": [], "no": [],
       "ev": {"g": .008, "se": .002, "u": None, "st": [["market", .005], ["strong", .0035], ["gap", -.0005], ["hot", -.002], ["plan", -.001]], "net": .0043}, "od": {"up": .05, "gain": [.55, .545, .54, .53, .52, .51, .50, .47, .44, .41, .36]}, "cost": {"b": .00185, "s": .00185, "rt": .0037}}
R = {"id": "HK:1", "market": "HK", "currency": "HKD", "price": 50, "is_etf": False, "board_lot": 100, "price_step": .05, "short_term": {"round_trip_cost": .0037}}


def test_own_fees_change_the_cost_and_never_the_score(tmp_path):
    """the mistake found on December 29, 2026: one page said 56 Avoid with the reader's fees and 69 Watch without them"""
    usual, dear = js("audit", {"rise": [{"r": R, "row": ROW, "S": S}, {"r": R, "row": ROW, "S": S, "fees": {"brokerage": .01, "minComm": 100}}]}, tmp_path)["rise"]
    assert usual["own"] is None and dear["own"]["roundTrip"] > .02 and dear["own"]["net"] == pytest.approx(.008 - dear["own"]["roundTrip"])
    assert (usual["score"], usual["label"], usual["card"], usual["cell"]) == (dear["score"], dear["label"], dear["card"], dear["cell"])
    assert "too expensive for you" in dear["cost"] and "expensive" not in usual["cost"] and "0.37%" in usual["cost"] and "0.37%" in dear["cost"]


def test_the_block_on_a_stocks_page(tmp_path):
    ok, lev, even = js("audit", {"rise": [{"r": R, "row": ROW, "S": {**S, "week": WEEK}}, {"r": R, "row": {**ROW, "hard": ["leveraged"]}, "S": S}, {"r": R, "row": {**ROW, "g": 35, "ev": {**ROW["ev"], "st": [["market", .005]]}}, "S": S}]}, tmp_path)["rise"]
    t = re.sub(r"<[^>]*>", " ", ok["card"])
    u = round(100 * ok["move"]["up"])
    t = re.sub(r"\s+", " ", t)
    # its own chances first; the number of the whole group once, and called that
    assert "▲ 23%" in t and "▼ 20%" in t and "57%" in t and "For all Hong Kong shares since 2018 it was 24 and 28" in t and "47 of 100 big moves of Hong Kong shares went up" in t.replace(" </b>", "")
    assert u == 49 and "a number for the whole group, not this share's own" in t and f"about {u} ended higher" in t and f"{100 - u} did not" in t and "it can go either way" in t and "so this one is 3 better" in t
    assert t.index("▲ 23%") < t.index("whole group") and f"▲ {u}%" not in t and "in the worst year, 2018, we said that 24 of 100 would end 3% or more lower, and 28 did" in t
    assert "▲ 23%" in re.sub(r"<[^>]*>", "", ok["cell"]) and "57% in between" in re.sub(r"<[^>]*>", "", ok["cell"]) and f"{u}%" not in ok["cell"]
    assert "HKD 48.2" in t and "HKD 51.9" in t and "−3.6%" in t and "+3.8%" in t                   # 80% range: ATR 2% x (-1.8, 1.9) around 50
    up, down = t.split("What speaks for a rise")[1].split("What speaks for a drop")
    assert "+0.50%" in up and "+0.35%" in up and "−" not in up and "−0.20%" in down and "−0.05%" in down and "−0.10%" not in down      # the stop's cost is no reason for the price
    assert "44.0%" in t and "44.3%" in t and "not far" not in t and "80%" in t
    assert "no number" in lev["card"] and "▲" not in lev["card"] and "–" in lev["cell"]
    assert "not in the 49" not in t and "is for an ordinary week" not in t
    assert "A little more likely to drop" in even["card"] and "nothing we can measure" in even["card"] and "for the average Hong Kong share" in even["card"]


def test_what_the_number_has_in_it_at_the_turn_of_the_year(tmp_path):
    """the market's own New Year effect is in nobody's number; a Buy says that the number is for holding all 5 days, and how often its own rule won"""
    us = STATS["markets"]["US"]
    r = {**R, "id": "US:X", "market": "US", "currency": "USD", "board_lot": 1, "price_step": .01}
    ev = {**ROW["ev"], "st": [["losers", .0088], ["market", .0027]]}
    buy, watch, usual = js("audit", {"rise": [{"r": r, "S": us, "row": {**ROW, "m": "US", "g": g, "v": v, "pts": {**ROW["pts"], "moment": 28 if v == "Buy" else 10, "strength": 18}, "rec": "other", "cost": {"b": .0005, "s": .0005, "rt": .001}, "buy": .0036, "sell": {"s": 40, "line": [51, 50.5]}, "ev": ev, "state": st}} for g, v, st in ((77, "Buy", "yearend"), (62, "Watch", "yearend"), (62, "Watch", "normal"))]}, tmp_path)["rise"]
    n = [round(100 * x["move"]["up"]) for x in (buy, watch, usual)]
    K = us["kinds"]["other"]
    won = sorted({f"{100 * K[k]['gain']:.0f}" for k in ("old", "now")})                       # both periods: 64 to 65
    assert f"{' to '.join(won)} of 100 past Buys ended with a gain" in buy["card"] and f"(not in the {n[0]})" in buy["card"] and "keeping it all 5 trading days" in buy["card"]
    assert f"The {n[1]} is for an ordinary week" in watch["card"] and "past Buys" not in watch["card"] and f"(not in the {n[1]})" in watch["card"]
    assert "ordinary week. What" not in usual["card"] and "(not in the" not in usual["card"]


def test_a_share_that_has_just_fallen_a_lot(tmp_path, research):
    """the reader's question of December 30, 2026: Fiserv, a Buy, had lost 14% in 20 trading days, and the card had nothing to say about it"""
    us, hk = (STATS["markets"][m]["fallen"] for m in ("US", "HK"))
    row = lambda x: {**ROW, "f": {**(ROW.get("f") or {}), "r20": x}}         # noqa: E731
    fell, rose, little, fund = js("audit", {"rise": [{"r": r, "row": row(x), "S": STATS["markets"]["HK"]} for r, x in ((R, -.144), (R, .2), (R, -.09), ({**R, "is_etf": True}, -.144))]}, tmp_path)["rise"]
    assert "It fell 14% in 20 trading days." in fell["card"] and f"{hk['n']:,}" in fell["card"] and f"{100 * hk['up']:.1f}%" in fell["card"] and f"{100 * hk['same_days']:.1f}%" in fell["card"]
    assert fell["score"] == rose["score"] and not any("It fell" in x["card"] for x in (rose, little, fund))
    assert all(f["n"] > 100000 and abs(f["up"] - f["same_days"]) < .01 and abs(f["t"]) < 2 for f in (us, hk))        # the sentence says "about the same"
    n, k = 600, 50
    D = {"c": np.full((n, k), 100.), "o": np.full((n, k), 100.), "S": np.ones((n, k), bool), "yr": np.full(n, 2020), "T": np.arange(18262, 18262 + n), "r20": np.zeros((n, k))}
    D["r20"][:, :5] = -.2
    D["c"][:, :5] = 100 * 1.01 ** np.arange(n)[:, None]                      # made-up fallen shares that all rise, the others stand still
    D["o"][:, :5] = D["c"][:, :5]
    f = research.fallen(D)
    assert f["up"] == 1 and f["same_days"] == pytest.approx(.1) and f["n"] == 5 * (n - 5)


def test_a_buy_says_how_often_it_goes_wrong():
    t = (ROOT / "site" / "quicktrade.js").read_text()
    assert "of 100 past Buys ended with a gain, but a small one on average" in t and "the average Buy lost money" in t and "1 trade in 20 lost ${pct(-q.worst20, 1)} or more" in t
    assert "going by the past cases alone" in t and "in real life we are less sure than that" in t


def test_an_owner_is_told_to_keep_the_stop_of_the_buying_day():
    # the levels follow the price (Fiserv, December 30, 2026: 46.51, then 45.43 when the price came near its last low)
    t = (ROOT / "site" / "quicktrade.js").read_text()
    assert "Never move your stop lower because the price fell." in t and "never lower a stop because the price fell" in t


def test_lists_show_rise_and_drop_and_costs_moved_out():
    q, t = ((ROOT / "site" / f).read_text() for f in ("quick.js", "quicktrade.js"))
    head, body = q.split('<table class="qtable slist sl-score">')[1].split("</thead>")[0], q.split('<table class="qtable slist sl-score">')[1].split("</thead>")[1].split("</tbody>")[0]
    assert "Rise or drop in a week?" in head and "after costs" not in head and "LS.rise(r, g, G)" in body and "ev.net" not in body
    assert "riseHTML(g, r, row)" in t and t.index("${riseHTML(g, r, row)}") < t.index("${checksHTML(g, r, row)}") < t.index("${scoreTable}")
    assert "LS.rise(x, g, G)" in (ROOT / "site" / "app.js").read_text()


def test_a_loss_is_called_a_loss_only_when_luck_is_unlikely(tmp_path):
    """Hong Kong's Watch: more of a rise than the average stock, and after costs too close to zero to say"""
    g = {"score": 66, "raw": 66, "cap": None, "gates": [], "hard": [], "points": {}, "label": "Watch", "net": .001}
    hk, us = js("audit", {"card": [{"m": m, "g": g, "row": {"state": "normal", "ev": {"st": []}}, "sc": None} for m in ("HK", "US")]}, tmp_path)["card"]
    for m, x in (("HK", hk), ("US", us)):
        H = STATS["markets"][m]
        b, M = next(q for q in H["test_oos"] if q["label"] == "Watch"), H["moves"]["stock"]
        head = x["record"].split("Score at purchase")[0].split("Watch ")[1]
        assert ("rose more than the average" in head) == (b["extra_t"] >= 2) and ("no better than the average" in head) == (abs(b["extra_t"]) < 2) and "lost" not in head
        i = next(k for k, a in enumerate(M["at"]) if 60 <= a < 65)
        assert f"{100 * (M['up'] + M['add'][i]):.0f}%" in x["record"] and f"{100 * M['up']:.0f}%" in x["record"]
        o = H["kinds"]["other"]                                               # the record of the Buys names the test on years nobody had looked at
        assert ("years that we did not use to choose which shares to buy" in x["record"]) == o["ok"] and (not o["ok"] or f"{o['old']['n']:,}" in x["record"])
    b = next(q for q in STATS["markets"]["HK"]["test_oos"] if q["label"] == "Watch")
    assert ("too close to zero to call it a gain or a loss" in hk["record"]) == (-2 < b["net_t"] < 2 and b["net"] <= 0 and b["extra"] > 0 and b["extra_t"] >= 2)
    assert ("did not reliably rise more than the average share" in hk["record"]) == (b["net"] <= 0 and b["extra_t"] < 2)
    assert json.loads(json.dumps(STATS["markets"]["HK"]))["moves"]
