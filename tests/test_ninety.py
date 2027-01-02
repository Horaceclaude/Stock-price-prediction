"""Can a quick trade win 90 times out of 100? The measurement (scripts/research/ninety.py), its stored results and the fold-out on the page."""
from __future__ import annotations

import importlib.util
import json
import re

import numpy as np
import pytest

from tests.test_quick_grade import ROOT, STATS
from tests.test_rise_or_drop import R, ROW
from tests.test_site_js import NODE, js

N = json.loads((ROOT / "scripts" / "ninety.json").read_text())
spec = importlib.util.spec_from_file_location("ninety", ROOT / "scripts" / "research" / "ninety.py")
M = importlib.util.module_from_spec(spec)
spec.loader.exec_module(M)


def test_selling_at_a_goal_by_hand():
    nan = np.nan
    o = np.array([[9.0], [10.0], [10.0], [10.6], [9.0]])
    h = np.array([[9.0], [10.05], [10.1], [10.8], [9.5]])
    c = np.array([[9.0], [10.0], [nan], [10.7], [9.0]])
    at = lambda g, n: [round(float(v[0]), 6) for v in M.sell_at(np.array([[0, 0]]), n, g, o, h, c)]      # noqa: E731
    assert at(.005, 4) == [.005, 1]                    # reached on the first day: sold at the goal
    assert at(.01, 4) == [.01, 2]                      # on the second day
    assert at(.05, 4) == [.06, 3]                      # opens above the goal: sold at the open
    assert at(.20, 4) == [-.1, 4]                      # never reached: the last close
    assert at(.20, 2) == [0, 2]                        # no price on the last day: the close before


def test_the_stored_results_hang_together():
    B = N["buys"]
    assert B["steps"] * B["up"] + (1 - B["steps"]) * B["down"] == pytest.approx(B["net"], abs=1e-4)
    for x in N["plans"]:
        for q in (x["buys"], x["any"]):
            assert q["gain"] * q["up"] + (1 - q["gain"]) * q["down"] == pytest.approx(q["net"], abs=2e-4) and q["net"] - q["fund"] == pytest.approx(q["lead"], abs=2e-4)
        assert abs(x["buys"]["gain"] - x["any"]["gain"]) < .015 and x["buys"]["lead_t"] < 2           # what the page says about all of them
    assert N["rules"]["first"]["later"] < .9 and N["rules"]["best"]["most"] < .9 and N["trees"]["top"]["came"] < N["trees"]["top"]["said"]
    assert [r[0] for r in N["index"]["rows"]] == list(M.HOLD)
    K = json.loads((ROOT / "scripts" / "quick_stats.json").read_text())["markets"]["US"]["kinds"]["other"]["now"]                          # the same Buys as in the record of the score
    assert B["steps"] == pytest.approx(K["gain"], abs=5e-4) and B["net"] == pytest.approx(K["net"], abs=1e-4) and N["plans"][0]["buys"]["n"] == K["n"]


def test_the_notes_say_what_was_measured():
    doc = (ROOT / "docs" / "QUICK_TRADE_GRADE.md").read_text()
    part = doc.split("## Can a quick trade win 90 times out of 100?")[1].split("\n## ")[0]
    for x in N["plans"]:
        b = x["buys"]
        row = f"| {100 * b['gain']:.1f}% | {100 * x['any']['gain']:.1f}% | {100 * b['up']:+.2f}% | {100 * b['down']:+.2f}% | {100 * b['net']:+.2f}% | {100 * b['fund']:+.2f}% ({b['lead_t']}) |"
        assert row in part, row
    for want in (f"{N['rules']['tried']:,} rules", f"{100 * N['trees']['top']['came']:.1f}% rose", f"{100 * N['buys']['week']:.1f}% were higher", f"{100 * N['rules']['best']['later']:.1f}%"):
        assert want in part, want


PAGE = """const window=globalThis;window.window=window;require("./site/lang.js");window.MOVEPACE=require("./site/movepace.js");window.QUICKGRADE=require("./site/quickgrade.js");require("./site/pacebox.js");
const P=window.PACEBOX,S=require("./scripts/quick_stats.json"),G={history:{markets:S.markets},ninety:require("./scripts/ninety.json"),sudden_most:.4},mv=[.0163,.0151,.27,.3];
console.log(JSON.stringify({box:P.ninety(G),none:P.ninety({}),buy:P.html({id:"US:X",market:"US"},{v:"Buy",mv},G),watch:P.html({id:"US:X",market:"US"},{v:"Watch",mv},G)}))"""


@pytest.mark.skipif(NODE is None, reason="Node.js is not installed")
def test_the_fold_out():
    import subprocess
    out = json.loads(subprocess.run([NODE, "-e", PAGE], cwd=ROOT, capture_output=True, text=True, check=True).stdout)
    text = re.sub(r"<[^>]+>", " ", out["box"])
    for want in ("We found no share with a 90% chance", "53 of 100 past Buys", "64 of 100 Buys ended with a gain", f"{N['rules']['tried']:,} rules", "about 19 average gains", "drawn at random win just as often", "after 10 years in 95%", "−48%"):
        assert want in text, want
    assert out["none"] == "" and out["box"].count("<tr>") == 1 + len(N["plans"]) and "undefined" not in json.dumps(out) and "NaN" not in json.dumps(out)
    assert "we said 17 in 100, and a sudden drop came after 21 in 100" in out["buy"] and "For past Buys" not in out["watch"]


@pytest.mark.skipif(NODE is None, reason="Node.js is not installed")
def test_a_buy_shows_its_own_record_beside_the_chance_to_rise(tmp_path):
    us = STATS["markets"]["US"]
    r = {**R, "id": "US:X", "market": "US", "currency": "USD", "board_lot": 1, "price_step": .01}
    row = lambda v, g: {**ROW, "m": "US", "g": g, "v": v, "rec": "other", "pts": {**ROW["pts"], "moment": 28 if v == "Buy" else 10, "strength": 18}, "cost": {"b": .0005, "s": .0005, "rt": .001}, "buy": .0036, "sell": {"s": 40, "line": [51, 50.5]}, "state": "normal"}      # noqa: E731
    buy, watch = js("audit", {"rise": [{"r": r, "S": us, "row": row("Buy", 77)}, {"r": r, "S": us, "row": row("Watch", 62)}]}, tmp_path)["rise"]
    assert "sold by" not in buy["cell"] and "sold by" not in watch["cell"]                  # the record of all Buys is the same number for each of them: on the card and in the Buys box, not in every row
    assert "ended with a gain" in buy["card"] and f"{100 * us['kinds']['other']['now']['gain']:.0f}" in buy["card"]
    assert "Of 8,651 past Buys, 53 in 100 were higher after 5 trading days, and of all US shares 53 in 100" in buy["card"] and "past Buys" not in watch["card"]
    # the stock page calls it without the scores' file and uses the one it has read: never read a field of the missing one
    t = (ROOT / "site" / "quicktrade.js").read_text()
    assert "(G || GRADES || {}).ninety" in t and "G.ninety" not in t
