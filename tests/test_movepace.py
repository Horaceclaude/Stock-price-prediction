"""Rise speed vs. drop speed, and the chances of a sudden move (site/movepace.js, site/pacebox.js, scripts/research/drops.py)."""
import json
import math
import shutil
import subprocess
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
NODE = shutil.which("node")
STATS = json.loads((ROOT / "scripts" / "quick_stats.json").read_text())["markets"]
PAST = json.loads((ROOT / "scripts" / "sudden_moves.json").read_text())
pytestmark = pytest.mark.skipif(NODE is None, reason="needs node")


def node(code, data):
    done = subprocess.run([NODE, "-e", 'const I=JSON.parse(require("fs").readFileSync(0));' + code], input=json.dumps(data), capture_output=True, text=True, timeout=60, cwd=ROOT)
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)


def walk(seed, n=300, size=.02):
    return (50 * np.exp(np.cumsum(np.random.default_rng(seed).standard_t(4, n) * size))).round(4).tolist()


def test_the_average_day_is_rises_minus_drops_exactly():
    """p·U − q·D = the average day, for any prices: the proof of the card, checked on 200 random paths, flat days and gaps included"""
    C = [walk(s, size=.002 + .0002 * s) for s in range(200)]
    for k, c in enumerate(C):
        if k % 3 == 0:
            c[100:103] = [c[99]] * 3                                 # days without a change
        if k % 5 == 0:
            c[150] = None                                            # a day without a price: two changes are unknown
        if k % 7 == 0:
            c[200:] = [v * 3 for v in c[200:]]                       # a split nobody noted: not a change
    G = node('const M=require("./site/movepace.js");console.log(JSON.stringify(I.map(c=>[20,60,250].map(n=>M.gauge(M.changes(c),n)))))', C)
    for c, rows in zip(C, G):
        r = [b / a - 1 if a and b and abs(b / a - 1) <= .6 else None for a, b in zip([None] + c, c)]
        for n, g in zip((20, 60, 250), rows):
            x = [v for v in r[-n:] if v is not None]
            up, down = [v for v in x if v > 0], [-v for v in x if v < 0]
            assert (g["days"], g["ups"], g["downs"]) == (len(x), len(up), len(down))
            assert g["up"] == pytest.approx(math.fsum(up) / len(up), rel=1e-12) and g["down"] == pytest.approx(math.fsum(down) / len(down), rel=1e-12)
            assert g["average"] == pytest.approx(math.fsum(x) / len(x), abs=1e-15)
            assert g["ups"] / g["days"] * g["up"] - g["downs"] / g["days"] * g["down"] == pytest.approx(math.fsum(x) / len(x), abs=1e-15)
            # the share of the rises in all movement is Cutler's RSI ÷ 100, and with these speeds the break-even share of rising days is D ÷ (U + D)
            assert g["balance"] == pytest.approx(1 - 1 / (1 + sum(up) / sum(down)), rel=1e-12)
            assert (g["average"] > 0) == (g["ups"] / (g["ups"] + g["downs"]) > g["need"]) or abs(g["average"]) < 1e-12
            assert (g["drops"], g["rises"]) == (sum(v >= .03 for v in down), sum(v >= .03 for v in up))


def test_the_expected_numbers_by_a_second_way():
    """speeds as a product of powers and chances by the hyperbolic tangent, against the sums and the logistic curve of the page"""
    rng, cases = np.random.default_rng(3), []
    for m in ("US", "HK"):
        for fund in (False, True):
            for _ in range(40):
                own = rng.uniform(.002, .08, 4).tolist()
                cases.append({"m": m, "fund": fund, "x": {"own": own, "range": float(rng.uniform(.003, .1)), "market": rng.uniform(.005, .04, 3).tolist(), "due": bool(rng.random() < .3), "fell": bool(rng.random() < .3)}})
    got = node('const M=require("./site/movepace.js"),S=require("./scripts/quick_stats.json").markets;console.log(JSON.stringify(I.map(q=>M.expect(S[q.m].pace.b,q.x,q.fund))))', cases)
    for q, g in zip(cases, got):
        x, B = q["x"], STATS[q["m"]]["pace"]["b"]["fund" if q["fund"] else "stock"]
        ratio, more = [v / .03 for v in (*x["own"], x["range"])], [v / .03 for v in x["market"]]
        mid = math.log(math.prod(ratio)) / 5
        for k in ("up", "down", "drop", "rise"):
            b = B[k]
            v = math.exp(b[0] + b[6] * mid ** 2 + b[10] * x["due"] + b[11] * x["fell"]) * math.prod(a ** w for a, w in zip(ratio + more, b[1:6] + b[7:10]))
            assert g[k] == pytest.approx(v if k in ("up", "down") else (1 + math.tanh(math.log(v) / 2)) / 2, rel=1e-9), (q, k)


def test_what_makes_a_sudden_drop_more_likely():
    """twice the usual moves, a wild market and results ahead raise the chance; too few days with a price: no number"""
    base = {"own": [.012] * 4, "range": .016, "market": [.014] * 3, "due": False, "fell": False}
    asks = [base, {**base, "own": [.024] * 4, "range": .032}, {**base, "market": [.028] * 3}, {**base, "due": True}, {**base, "own": None}, {**base, "market": None}]
    for m in ("US", "HK"):
        a, wild, market, due, no, none = node(f'const M=require("./site/movepace.js"),b=require("./scripts/quick_stats.json").markets.{m}.pace.b;console.log(JSON.stringify(I.map(x=>M.expect(b,x,false))))', asks)
        assert a["drop"] < wild["drop"] and a["drop"] < due["drop"] and a["rise"] < wild["rise"] and a["down"] < wild["down"] and no is None is none, m
    few = [None] * 100 + walk(1, 200)
    assert node('const M=require("./site/movepace.js"),r=M.changes(I);console.log(JSON.stringify([M.own(r,299),M.own(M.changes(I.slice(100)),199)]))', few) == [None, None]


def test_the_chances_came_true():
    """each year judged only with the years before it: the chance that was said and what came, for all and in ten groups"""
    for m, S in STATS.items():
        for kind, C in S["pace"]["check"].items():
            for k in ("drop", "rise"):
                assert abs(C[k]["said"] - C[k]["came"]) < .04 and C[k]["n"] > 50000, (m, kind, k)
                came = [q for _, q in C[k]["tenths"]]
                assert len(came) == 10 and came == sorted(came) and came[-1] > 3 * came[0], (m, kind, k)             # a higher chance means more sudden moves
            for k in ("up", "down"):
                assert abs(C[k]["said"] / C[k]["came"] - 1) < .08, (m, kind, k)


def test_the_causes_add_up():
    keys = None
    for m in ("US", "HK"):
        for kind in ("stock", "fund"):
            for k, sign in (("drop", -1), ("rise", 1)):
                q = PAST["markets"][m][kind][k]
                assert sum(v[0] for v in q["causes"].values()) == q["n"] and sum(v[1] for v in q["causes"].values()) == pytest.approx(1, abs=.001)
                assert q["share"] == pytest.approx(q["n"] / q["days"], abs=1e-5) and all(v[2] is None or sign * v[2] >= .03 for v in q["causes"].values())
                keys = keys or set(q["causes"])
                assert set(q["causes"]) == keys
    page = (ROOT / "site" / "pacebox.js").read_text()
    assert keys == {"results", "bad", "market", "industry", "news", "jumpy", "back", "on", "none"} and all(f"    {k}: [" in page for k in keys)


PAGE = """const window=globalThis;window.window=window;require("./site/lang.js");window.MOVEPACE=require("./site/movepace.js");
const QG=require("./site/quickgrade.js");window.QUICKGRADE=QG;
let shown="";window.document={getElementById:()=>({set innerHTML(x){shown=x;}})};
window.fetch=async()=>({ok:true,json:async()=>({moves:I.moves})});
require("./site/pacebox.js");const P=window.PACEBOX,S=require("./scripts/quick_stats.json"),G={history:{markets:S.markets},sudden:require("./scripts/sudden_moves.json"),sudden_most:.4};
(async()=>{await P.fill(I.r);console.log(JSON.stringify({card:P.html(I.r,I.row,G),none:P.html(I.r,{},G),risky:P.html(I.r,{...I.row,mv:[.03,.03,.56,.6],risk:["a\\u2063b"]},G),cell:P.cell(I.row,G),far:P.cell({mv:[.03,.03,.56,.6]},G),past:shown,causes:P.causes(G,["US","HK"])}));})();"""


def test_what_the_card_says():
    moves = {"day": "2026-12-31", "w": {"20": [20, 8, 12, .0131645, .0228944, 5, 1, 8 / 20 * .0131645 - 12 / 20 * .0228944], "60": [60, 31, 29, .0222181, .0209874, 9, 7, .0013355], "250": [250, 125, 123, .0189258, .021058, 28, 22, -.0008977]},
             "last": [["2026-12-30", -.03625, -.00905, 0], ["2026-11-03", .12459, .00299, 1]]}
    out = node(PAGE, {"r": {"id": "US:FISV", "market": "US", "is_etf": False}, "row": {"mv": [.01499, .01413, .2306, .2479]}, "moves": moves})
    for want in ("23%", "25%", "1.50%", "1.41%", "about 6% bigger", "no stock is free of sudden drops"):
        assert want in out["card"], want
    assert "We can't say" in out["none"] and "Not for a quick trade" in out["risky"] and "Not for a quick trade" not in out["card"]
    assert "27" not in out["cell"] and "▼ 23%" in out["cell"] and "▲ 25%" in out["cell"] and "⚠" in out["far"] and "⚠" not in out["cell"]
    for want in ("it dropped faster than it rose", "8 / 12", "+1.32%", "−2.29%", "0.58", "−0.85%", "28 drops", "22 rises", "8/20 × 1.316% − 12/20 × 2.289% = −0.847%", "results that day or the day before", "+12.5%"):
        assert want in out["past"], want
    for want in ("116,821", "123,788", "40.7%", "Hong Kong", "not in our data"):
        assert want in out["causes"], want
    assert "undefined" not in json.dumps(out) and "NaN" not in json.dumps(out)
