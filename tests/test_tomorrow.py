"""The predicted next closing price: the rule (site/tomorrow.js), its nightly numbers and its record (scripts/tomorrow.js), the same fit as in
the test on past years (scripts/research/tomorrow.py), and what the pages say about it (site/nextclose.js)."""
from __future__ import annotations

import datetime as dt
import gzip
import importlib.util
import json
import math
import re
import shutil
import subprocess
from pathlib import Path

import numpy as np
import pytest

from tests.test_livescore import same_numbers
from tests.test_site_js import NODE

ROOT = Path(__file__).resolve().parents[1]
pytestmark = pytest.mark.skipif(NODE is None, reason="Node.js is not installed")
LIB, TOOL = (json.dumps(str(ROOT / p)) for p in ("site/tomorrow.js", "scripts/tomorrow.js"))
STATS = json.loads((ROOT / "scripts" / "tomorrow_stats.json").read_text())
EPOCH = dt.date(1970, 1, 1)
num = lambda s: (dt.date.fromisoformat(s) - EPOCH).days      # noqa: E731
ms = lambda s: int(dt.datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp() * 1000)      # noqa: E731
sec = lambda s: ms(s) // 1000      # noqa: E731


def js(code):
    out = subprocess.run([NODE, "-e", code], cwd=ROOT, capture_output=True, text=True, timeout=60)
    assert out.returncode == 0, out.stderr[-1500:]
    return json.loads(out.stdout)


def research():
    spec = importlib.util.spec_from_file_location("research_tomorrow", ROOT / "scripts" / "research" / "tomorrow.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


# ---------------------------------------------------------------------- the numbers of each night
def days_of(market, first, last):
    """trading days by the site's own calendar"""
    return js(f"""const C = require({json.dumps(str(ROOT / "site/calendar.js"))}), out = [];
      for (let d = {num(first)}; d <= {num(last)}; d++) if (!C.closed(new Date(d * 864e5).toISOString().slice(0, 10), "{market}")) out.push(d); console.log(JSON.stringify(out));""")


@pytest.fixture(scope="module")
def site(tmp_path_factory):
    """a small website: three US funds, a US stock and its Hong Kong share, the Hong Kong index fund, two more Hong Kong stocks (one new)"""
    d, rng = tmp_path_factory.mktemp("site"), np.random.default_rng(5)
    us, hk = days_of("US", "2023-01-03", "2026-12-30"), days_of("HK", "2023-01-03", "2026-12-31")
    index = {}
    for f in ("prices", "stocks"):
        (d / f).mkdir()

    def add(i, t, o, c, v=None, etf=False, y=.02):
        m, s = i.split(":")
        index[i] = {"id": i, "s": s, "m": m, "t": "ETF" if etf else "stock"}
        o, c = [round(float(x), 4) for x in o], [round(float(x), 4) for x in c]
        (d / "prices" / f"{m}_{s}.json").write_text(json.dumps({"id": i, "d": {"t": list(map(int, t)), "o": o, "h": c, "l": c, "c": c, "v": [int(x) for x in (v if v is not None else [1000] * len(c))]}}))
        p = c[-1]
        (d / "stocks" / f"{m}_{s}.json").write_text(json.dumps({"id": i, "price": p, "short_term": {"horizons": {"1": {"sigma": y, "expected_gross": .0004, "includes_results": s == "0001",
                                                                                                                      "price_quantiles": {"0.1": p * math.exp(-.024), "0.9": p * math.exp(.026)}}}}}))
    usd = {}
    common = rng.normal(0, .008, (len(us), 2))
    for i, b in (("US:SPY", .5), ("US:FXI", 1.), ("US:KWEB", 1.3), ("US:JD", 1.2)):
        gap, ses = b * common[:, 0] + rng.normal(0, .003, len(us)), b * common[:, 1] + rng.normal(0, .004, len(us))
        c = 50 * np.exp(np.cumsum(gap + ses))
        usd[i] = (c * np.exp(-ses), c)
        add(i, us, *usd[i], etf=i != "US:JD")
    at = {t: k for k, t in enumerate(us)}
    news = np.array([sum(common[at[q]].sum() for q in range(a, b) if q in at) for a, b in zip([hk[0] - 1] + hk, hk)])     # what New York did since the last Hong Kong day
    for i, b, first, etf in (("HK:2800", .6, 0, True), ("HK:9618", 1.1, 0, False), ("HK:0001", .4, 0, False), ("HK:0002", .4, len(hk) - 50, False)):
        x = b * news + rng.normal(0, .01, len(hk))
        c = 20 * np.exp(np.cumsum(x))[first:]
        v = np.full(len(c), 1000)
        v[10::37] = 0                                           # days without a trade: they don't count
        add(i, hk[first:], c * .999, c, v, etf)
    (d / "index.json").write_text(json.dumps(list(index.values())))
    (d / "filings.json").write_text(json.dumps({"dividends": {"HK:9618": [{"x": "2027-01-04", "a": .5}], "HK:0001": [{"x": "2027-01-05", "a": .5}]},
                                                "changes": {"HK:0002": [{"k": "rights", "x": "2027-01-05"}, {"k": "gift", "x": "2026-12-10", "f": .97}], "HK:2800": [{"k": "split", "x": "2026-12-20"}]}}))
    subprocess.run([NODE, str(ROOT / "scripts" / "tomorrow.js"), "build", str(d)], check=True, capture_output=True, timeout=60)
    return d


def test_the_website_fits_the_same_weights_as_the_test_on_past_years(site):
    R, J = research(), json.loads((site / "tomorrow" / "HK.json").read_text())
    assert R.FUNDS == js(f"console.log(JSON.stringify(require({LIB}).FUNDS))") and R.INDEX == "HK:2800"
    P = lambda i: {k: np.array(v, float) for k, v in json.loads((site / "prices" / f"{i.replace(':', '_')}.json").read_text())["d"].items()}      # noqa: E731
    T, ids = P("HK:2800")["t"], ["HK:2800", "HK:9618", "HK:0001", "HK:0002"]
    C, V = np.full((len(T), 4), np.nan), np.zeros((len(T), 4))
    for j, i in enumerate(ids):
        d = P(i)
        k = np.searchsorted(T, d["t"])
        C[k, j], V[k, j] = d["c"], d["v"]
    r = np.full(C.shape, np.nan)
    r[:-1] = np.log(C[1:] / C[:-1])
    r[V == 0] = np.nan
    past = np.nan_to_num(np.vstack([np.full((1, 4), np.nan), r[:-1]]))
    m = lambda i: R.moves(T, P(i)["t"], P(i)["o"], P(i)["c"])      # noqa: E731
    X = np.column_stack([m(f) for f in R.FUNDS] + [past[:, 0]])
    s = len(T) - 1
    q = slice(max(0, s - R.DAYS), s - 1)
    w = R.weights(X[q], r[q], 0, {1: np.column_stack([m("US:JD"), past[:, 1]])[q]}, np.array([R.HOLD["funds"], R.HOLD["both"], R.HOLD["stocks"], R.HOLD["stocks"]]))
    for j, i in enumerate(ids[:3]):
        got = J["rows"][i]["w"]
        assert got == pytest.approx(list(w[j, :len(got)]), abs=2e-4, rel=2e-4), i
        assert len(got) == (10 if i == "HK:9618" else 7)
    assert "w" not in J["rows"]["HK:0002"]                       # 50 days of prices are too few to fit anything
    assert J["rows"]["HK:9618"]["g"] == 2 and J["rows"]["HK:9618"]["o"] == "US:JD" and J["rows"]["HK:9618"]["x"] == [["2027-01-04", .5]]
    assert J["rows"]["HK:0001"]["x"] == [["2027-01-05", .5]] and J["rows"]["HK:0001"]["f"] == 1            # needed once the market is open on the 4th
    assert J["day"] == "2026-12-31" and J["funds"]["US:SPY"]["s"] == [] and J["funds"]["US:SPY"]["pc"] == P("US:SPY")["c"][-1]
    u = json.loads((site / "tomorrow" / "US.json").read_text())
    assert u["day"] == "2026-12-30" and u["rows"]["US:SPY"]["b"] == 1 and .5 < u["rows"]["US:JD"]["b"] < 3.5


def test_no_forecast_across_a_day_on_which_a_share_becomes_another_thing(site):
    """a rights issue or a split on January 5: the forecast for January 4 stands, the one for January 5 can't be made from the old price"""
    J = json.loads((site / "tomorrow" / "HK.json").read_text())
    assert J["rows"]["HK:0002"]["c"] == ["2027-01-05", "rights"] and "c" not in J["rows"]["HK:2800"]
    before = forecast(J, "HK:0002", {}, {}, "2026-12-31T12:00:00Z")
    q = {i: ROWQ(20, 20, "2027-01-04T03:00:00Z", 20, "regular", 20) for i in ("HK:0002", "HK:0001")}
    assert before["price"] > 0 and before["target"] == "2027-01-04"
    assert forecast(J, "HK:0002", q, {}, "2027-01-04T03:05:00Z") == {"none": "change", "target": "2027-01-05", "day": "2027-01-05"}
    d = forecast(J, "HK:0001", q, {}, "2027-01-04T03:05:00Z")                                    # and a dividend a buyer no longer gets on the 5th is taken off already
    assert d["off"] == .5 and d["price"] == pytest.approx(19.5, abs=.01)


def forecast(D, i, quotes, us, now, key="forecast"):
    return js(f"const T = require({LIB}); console.log(JSON.stringify(T.{key}({json.dumps(D)}, {json.dumps(i)}, {json.dumps(quotes)}, {json.dumps(us)}, {ms(now)})))")


ROWQ = lambda price, prev, when, reg=None, session="regular", o=None: [price, prev, sec(when), reg, session, o, None, None, None, sec(when)]      # noqa: E731


# ---------------------------------------------------------------------- which day, from which price
@pytest.mark.parametrize("market,day,now,name,target", [
    ("HK", "2026-12-31", "2026-12-31T12:00:00Z", "closed", "2027-01-04"),       # Dec 31 was a half day; Jan 1 is a holiday, then a weekend
    ("HK", "2027-01-04", "2027-01-05T01:29:00Z", "closed", "2027-01-05"),       # 9:29 in Hong Kong: still today's close
    ("HK", "2027-01-04", "2027-01-05T01:30:00Z", "open", "2027-01-06"),
    ("HK", "2027-01-04", "2027-01-05T04:30:00Z", "open", "2027-01-06"),         # lunch
    ("HK", "2027-01-04", "2027-01-05T08:20:00Z", "wait", "2027-01-06"),
    ("HK", "2027-01-05", "2027-01-05T08:50:00Z", "closed", "2027-01-06"),
    ("HK", "2026-12-30", "2026-12-31T04:10:00Z", "wait", "2027-01-04"),         # 12:10 on a half day: over
    ("US", "2026-12-30", "2026-12-31T13:00:00Z", "closed", "2026-12-31"),
    ("US", "2026-12-30", "2026-12-31T15:00:00Z", "open", "2027-01-04"),
    ("US", "2026-12-30", "2026-12-31T21:10:00Z", "wait", "2027-01-04"),
    ("US", "2026-12-31", "2027-01-02T15:00:00Z", "closed", "2027-01-04"),
])
def test_the_day_the_forecast_is_for(market, day, now, name, target):
    p = js(f"console.log(JSON.stringify(require({LIB}).phase('{market}', '{day}', {ms(now)})))")
    assert (p["name"], p["target"]) == (name, target) and not p.get("behind")


def test_missing_closing_prices_give_no_forecast(site):
    U = json.loads((site / "tomorrow" / "US.json").read_text())
    assert forecast(U, "US:JD", {}, {}, "2027-01-05T13:00:00Z") == {"none": "behind", "target": "2027-01-05"}        # two days are missing
    assert forecast(U, "US:NONE", {}, {}, "2026-12-31T13:00:00Z") == {"none": "data"}
    old = json.loads(json.dumps(U))
    old["rows"]["US:JD"]["old"] = 6
    assert forecast(old, "US:JD", {}, {}, "2026-12-31T13:00:00Z")["none"] == "old"
    assert forecast(U, "US:JD", {}, {}, "2026-12-31T15:00:00Z")["none"] == "price"                                       # open, and no trade of today
    assert forecast(U, "US:JD", {"US:JD": ROWQ(50, 50, "2026-12-30T20:59:00Z")}, {}, "2026-12-31T21:05:00Z")["none"] == "close"


# ---------------------------------------------------------------------- the rule, by hand
def test_us_forecast_from_the_close_and_from_a_price_outside_trading_hours(site):
    U = json.loads((site / "tomorrow" / "US.json").read_text())
    r, E, S = U["rows"]["US:JD"], U["stats"]["US"]["ext"], U["stats"]["US"]["stocks"]
    now, p = "2026-12-31T13:45:00Z", r["p"]                                                                              # 8:45 AM in New York
    f = forecast(U, "US:JD", {}, {}, now)
    assert f["kind"] == "drift" and f["price"] == pytest.approx(p * math.exp(.0004), rel=1e-5) and f["target"] == "2026-12-31"
    assert (f["lo"], f["hi"]) == (pytest.approx(p * math.exp(-.024), rel=1e-4), pytest.approx(p * math.exp(.026), rel=1e-4))
    phi = lambda z: .5 * (1 + math.erf(z / math.sqrt(2)))      # noqa: E731
    assert f["up"] == pytest.approx(phi(S["chance"][0]), abs=1e-6)
    for move, k, w in ((.01, E["late"]["stocks"]["k"][0], 0), (-.12, E["late"]["stocks"]["k"][1], 2), (.04, sum(E["late"]["stocks"]["k"]) / 2, 1)):      # half, six and two usual days of 2%
        f = forecast(U, "US:JD", {"US:JD": ROWQ(p * math.exp(move), p, "2026-12-31T13:44:00Z", None, "pre")}, {}, now)
        W = E["late"]["stocks"]["width"][w]
        assert f["kind"] == "ext" and f["price"] == pytest.approx(p * math.exp(.0004 + k * move), rel=1e-5)
        assert math.log(f["hi"] / f["lo"]) == pytest.approx(.05 * W, rel=1e-3)
        a, b = E["late"]["stocks"]["chance"]
        assert f["up"] == pytest.approx(phi(a + b * k * move / (.02 * W)), abs=1e-5)
    # no trade of its own: the market's move times its beta
    spy = U["rows"]["US:SPY"]["p"]
    f = forecast(U, "US:JD", {"US:SPY": ROWQ(spy * 1.01, spy, "2026-12-31T13:44:00Z", None, "pre")}, {}, now)
    assert f["kind"] == "market" and f["price"] == pytest.approx(p * math.exp(.0004 + E["late"]["market"] * r["b"] * math.log(1.01)), rel=1e-5)
    # last evening's price still counts in the morning, that of the evening before doesn't; a jump of more than 60% is a wrong price
    q = lambda when, x=1.05: {"US:JD": ROWQ(p * x, p, when, p, "post", p)}      # noqa: E731
    assert forecast(U, "US:JD", q("2026-12-30T22:00:00Z"), {}, now)["price"] == pytest.approx(p * math.exp(.0004 + math.log(1.05) * js(f"""const T = require({LIB}); console.log({E['post']['stocks']['k'][0]} + ({E['post']['stocks']['k'][1]} - {E['post']['stocks']['k'][0]}) * Math.min(1, (Math.log(1.05) / .02 - 1) / 2))""")), rel=1e-5)
    assert forecast(U, "US:JD", q("2026-12-29T22:00:00Z"), {}, now)["kind"] == forecast(U, "US:JD", q("2026-12-30T22:00:00Z", 2.2), {}, now)["kind"] == "drift"


def test_while_the_market_is_open_the_forecast_starts_from_the_price_now(site):
    U = json.loads((site / "tomorrow" / "US.json").read_text())
    q = {"US:JD": ROWQ(51.3, 50, "2026-12-31T14:31:00Z", 51.3, "regular", 50)}
    early, late = (forecast(U, "US:JD", q, {}, t) for t in ("2026-12-31T14:31:00Z", "2026-12-31T20:59:00Z"))
    assert early["live"] and early["from"] == 51.3 and early["price"] == pytest.approx(51.3 * math.exp(.0004)) and early["target"] == "2027-01-04"
    width = lambda f: math.log(f["hi"] / f["lo"]) / .05      # noqa: E731
    assert width(early) == pytest.approx(math.sqrt(1 + .63), abs=.01) and width(late) == pytest.approx(1, abs=.01)          # almost the whole day still to come, or none of it
    after = forecast(U, "US:JD", {"US:JD": ROWQ(52, 50, "2026-12-31T21:04:00Z", 51.3, "post", 50)}, {}, "2026-12-31T21:05:00Z")      # 4:05 PM, closing prices not in yet
    assert not after["live"] and after["from"] == 51.3 and after["kind"] == "ext" and 51.3 < after["price"] < 52


def test_hong_kong_forecast_after_a_day_in_new_york(site):
    H = json.loads((site / "tomorrow" / "HK.json").read_text())
    now, S = "2027-01-04T01:00:00Z", H["stats"]["HK"]
    before = forecast(H, "HK:0001", {}, {}, "2026-12-31T08:45:00Z")
    p, w = H["rows"]["HK:0001"]["p"], H["rows"]["HK:0001"]["w"]
    assert before["kind"] == "drift" and before["price"] == p and before["change"] == 0                                   # nothing known yet: no change
    pc = {f: H["funds"][f]["pc"] for f in ("US:SPY", "US:FXI", "US:KWEB", "US:JD")}
    night, day = {"US:SPY": .004, "US:FXI": .012, "US:KWEB": .02, "US:JD": .015}, {"US:SPY": .006, "US:FXI": -.004, "US:KWEB": .01, "US:JD": .02}
    q = {f: ROWQ(pc[f] * math.exp(night[f] + day[f]) * 1.5, pc[f], "2026-12-31T23:00:00Z", pc[f] * math.exp(night[f] + day[f]), "post", pc[f] * math.exp(night[f])) for f in pc}
    x = [v for f in ("US:SPY", "US:FXI", "US:KWEB") for v in (day[f], night[f])] + [H["last"]]                             # the after-hours price is not used
    f = forecast(H, "HK:0001", {}, q, now)
    move = sum(a * b for a, b in zip(w, x))
    W = S["stocks"]["width"]
    assert f["kind"] == "night" and f["price"] == pytest.approx(p * math.exp(move), rel=1e-5) and f["target"] == "2027-01-04"
    assert math.log(f["hi"] / f["lo"]) == pytest.approx(.05 * W, rel=1e-3)
    a, b = S["stocks"]["chance"]
    assert f["up"] == pytest.approx(.5 * (1 + math.erf((a + b * move / (.02 * W)) / math.sqrt(2))), abs=1e-5)
    # listed in both cities: its US share too; and the dividend that leaves on that day is taken off
    r = H["rows"]["HK:9618"]
    move = sum(a * b for a, b in zip(r["w"], x + [day["US:JD"], night["US:JD"], r["l"]]))
    f = forecast(H, "HK:9618", {}, q, now)
    assert f["kind"] == "both" and f["off"] == .5 and f["price"] == pytest.approx(r["p"] * math.exp(move) - .5, rel=1e-5)
    # the next full update has the same session as closing prices: the same forecast
    H2 = json.loads(json.dumps(H))
    for u in pc:
        H2["funds"][u]["s"] = [["2026-12-31", pc[u] * math.exp(night[u]), pc[u] * math.exp(night[u] + day[u])]]
    assert forecast(H2, "HK:0001", {}, q, now)["price"] == pytest.approx(forecast(H, "HK:0001", {}, q, now)["price"], rel=1e-9)
    # before the opening in New York only the night is known: a smaller move, and the range as wide as without it
    pre = {u: ROWQ(pc[u] * math.exp(night[u]), pc[u], "2026-12-31T13:00:00Z", None, "pre") for u in pc}
    f = forecast(H, "HK:0001", {}, pre, "2026-12-31T13:05:00Z")
    assert f["part"] == 0 and f["price"] == pytest.approx(p * math.exp(sum(w[i] * x[i] for i in (1, 3, 5)) + w[6] * x[6]), rel=1e-5) and math.log(f["hi"] / f["lo"]) == pytest.approx(.05, rel=1e-3)
    # one fund without a new price: nothing is guessed
    assert forecast(H, "HK:0001", {}, {k: v for k, v in pre.items() if k != "US:FXI"}, "2026-12-31T13:05:00Z")["kind"] == "drift"


def test_the_shares_of_a_day_only_grow():
    for m, end in (("US", 960), ("HK", 970)):
        v = js(f"const T = require({LIB}); console.log(JSON.stringify([...Array(500).keys()].map((i) => T.spent('{m}', 560 + i))))")
        assert v[0] == 0 and v[-1] == 1 and all(b >= a for a, b in zip(v, v[1:])) and v[end - 560] == 1
    half = js(f"const T = require({LIB}); console.log(JSON.stringify([T.spentOn('US', '2026-12-24', 780), T.spentOn('US', '2026-12-24', 675), T.spent('US', 765)]))")
    assert half[0] == 1 and half[1] == pytest.approx(half[2])                                                                  # a half day has the same ups and downs in less time


# ---------------------------------------------------------------------- the record
def test_only_what_was_said_before_the_opening_is_recorded_and_compared(site, tmp_path):
    live, store = tmp_path / "live", tmp_path / "store"
    run = lambda *a: subprocess.run([NODE, str(ROOT / "scripts" / "tomorrow.js"), *map(str, a)], check=True, capture_output=True, text=True, timeout=60).stdout      # noqa: E731
    p = {i: json.loads((site / "prices" / f"US_{i}.json").read_text())["d"]["c"][-1] for i in ("SPY", "FXI", "KWEB", "JD")}
    (live / "US").mkdir(parents=True)
    (live / "US" / "quotes.json").write_text(json.dumps({"q": {f"US:{i}": ROWQ(v * 1.01, v, "2026-12-31T14:20:00Z", None, "pre") for i, v in p.items()}}))
    out = json.loads(run("last", site, live, sec("2026-12-31T14:25:00Z")))["forecasts"]
    assert out == {"US": ["2026-12-31", 4], "HK": ["2027-01-04", 4]}
    said = json.loads((live / "US" / "forecast.json").read_text())
    assert said["made"] == "2026-12-31T14:25Z" and said["rows"]["US:JD"][5] == "ext"
    run("last", site, live, sec("2026-12-31T14:35:00Z"))                                                                       # after the opening: the earlier one stays
    assert json.loads((live / "US" / "forecast.json").read_text()) == said
    # the day ends: closing prices of Dec 31, a split of JD (2 for 1) in the prices, SPY without a trade
    done = tmp_path / "done"
    subprocess.run(["cp", "-r", str(site), str(done)], check=True)
    new = {"SPY": p["SPY"], "FXI": p["FXI"] * 1.02, "KWEB": p["KWEB"] * .9, "JD": p["JD"] * 1.012 / 2}
    for i, c in new.items():
        f = done / "prices" / f"US_{i}.json"
        P = json.loads(f.read_text())
        if i == "JD":
            P["d"]["c"] = [x / 2 for x in P["d"]["c"]]
        for k, v in (("t", num("2026-12-31")), ("o", c), ("h", c), ("l", c), ("c", c), ("v", 0 if i == "SPY" else 5)):
            P["d"][k].append(v)
        f.write_text(json.dumps(P))
    D = json.loads((done / "tomorrow" / "US.json").read_text())
    (done / "tomorrow" / "US.json").write_text(json.dumps(dict(D, day="2026-12-31")))
    late = json.loads((live / "HK" / "forecast.json").read_text())
    (live / "HK" / "forecast.json").write_text(json.dumps(dict(late, made="2027-01-04T01:31Z")))                              # said after the opening: refused
    run("log", done, store, live)
    R = json.loads((done / "tomorrow" / "record.json").read_text())
    assert set(R) == {"US"} and R["US"]["days"] == 1 and R["US"]["n"] == 3 and R["US"]["since"] == "2026-12-31"
    assert R["US"]["right"] == pytest.approx(2 / 3, abs=1e-3) and R["US"]["up"] == pytest.approx(2 / 3, abs=1e-3) and R["US"]["inside"] == pytest.approx(2 / 3, abs=1e-3)      # KWEB fell 10%: wrong and outside
    miss = [abs(x - said["rows"][f"US:{i}"][1] / said["rows"][f"US:{i}"][0]) for i, x in (("FXI", 1.02), ("KWEB", .9), ("JD", 1.012))]
    assert R["US"]["miss"] == pytest.approx(sum(miss) / 3, rel=1e-3) and R["US"]["miss0"] == pytest.approx((.02 + .1 + .012) / 3, rel=1e-3)
    last = json.loads((done / "tomorrow" / "last.json").read_text())
    assert last["US:JD"][5] == pytest.approx(p["JD"] * 1.012, rel=1e-4) and "US:SPY" not in last                                # in the scale of the forecast, before the split
    log = gzip.decompress((store / "tomorrow_log" / "2026-12.csv.gz").read_bytes()).decode().splitlines()
    assert log[0].startswith("target,id,made,from,price,lo,hi,up,kind") and len(log) == 5
    run("log", done, store, live)                                                                                              # a second update of the same day changes nothing
    assert json.loads((done / "tomorrow" / "record.json").read_text()) == R


# ---------------------------------------------------------------------- the words
UI = f"""global.window = {{ SITE: {{ esc: (s) => String(s), isNum: (x) => typeof x === "number" && isFinite(x) }} }};
  require("./site/lang.js"); global.L = window.L; window.METRICS = require("./site/metrics.js"); window.QUICKGRADE = require("./site/quickgrade.js"); window.TOMORROW = require({LIB});
  const fs = require("fs"), DIR = process.env.DIR, Q = JSON.parse(process.env.Q), now = +process.env.NOW; Date.now = () => now;
  global.fetch = async (u) => {{ const f = DIR + "/" + u.replace("data/", ""); return fs.existsSync(f) ? {{ ok: true, json: async () => JSON.parse(fs.readFileSync(f)) }} : {{ ok: false }}; }};
  window.LIVE = {{ quotes: async (m) => (Q[m] ? {{ q: Q[m] }} : null) }}; require("./site/nextclose.js"); const N = window.NEXTCLOSE;
  const rec = process.env.REC ? JSON.parse(process.env.REC) : null;
  (async () => {{ await N.load(["US", "HK"]); const out = {{}}; for (const [id, m, cur, etf] of [["US:JD", "US", "USD", false], ["US:SPY", "US", "USD", true], ["HK:9618", "HK", "HKD", false], ["HK:0001", "HK", "HKD", false], ["HK:2800", "HK", "HKD", true], ["US:NONE", "US", "USD", false]])
    out[id] = {{ cell: N.cell({{ id, m, t: etf ? "ETF" : "stock" }}, null), box: N.box({{ id, market: m, currency: cur, is_etf: etf }}, null, {{ record: rec, last: rec && rec.last }}) }}; console.log(JSON.stringify(out)); }})();"""


@pytest.mark.parametrize("now,session", [("2026-12-31T08:50:00Z", None), ("2026-12-31T13:45:00Z", "pre"), ("2026-12-31T18:00:00Z", "regular"), ("2026-12-31T22:00:00Z", "post")])
def test_both_wordings_say_the_same_numbers_at_every_hour(site, now, session, monkeypatch, tmp_path):
    p = {i: json.loads((site / "prices" / f"US_{i}.json").read_text())["d"]["c"][-1] for i in ("SPY", "FXI", "KWEB", "JD")}
    q = {f"US:{i}": ROWQ(v * 1.013, v, now, None if session == "pre" else v * 1.01, session, None if session == "pre" else v * 1.004) for i, v in p.items()} if session else {}
    rec = {"US": {"since": "2026-12-28", "days": 3, "n": 1755, "right": .523, "inside": .801, "miss": .0151, "miss0": .0152}, "last": {"US:JD": ["2026-12-30", 50.1, 50.2, 49, 51.4, 51.9]}}
    for k, v in (("DIR", site), ("Q", json.dumps({"US": q})), ("NOW", ms(now)), ("REC", json.dumps(rec) if session == "pre" else "")):
        monkeypatch.setenv(k, str(v))
    out = js(UI)
    for i, x in out.items():
        same_numbers(x["cell"] + x["box"])
        text = re.sub(r"<[^>]*>", " ", x["cell"] + x["box"])
        assert "NaN" not in text and "undefined" not in text and "null" not in text, i
        if i == "US:NONE":
            assert "not available" in x["cell"] and "not available" in x["box"]
        else:
            assert "score doesn't use" in text and "outside" in text and (i[:2] == "HK" or "coin flip" in text)
    text = out["HK:0001"]["box"]
    assert ("our best estimate is: no change" in text) == (session is None) and "Results are due" in text
    assert "in the opening price already" in out["US:JD"]["box"] and "in the opening price already" in text
    if session == "pre":
        assert "Fewer than 20 days: too few to judge" in out["US:JD"]["box"] and "<b>outside</b>" in out["US:JD"]["box"] and "Results are due" not in out["US:JD"]["box"]


def test_the_published_results_of_the_test_are_complete_and_modest():
    for m in ("US", "HK"):
        for g, S in STATS["markets"][m].items():
            if g == "ext":
                continue
            assert S["n"] > 20000 and S["years"][0]["year"] == 2016 and all(.74 < y["inside"] < .86 for y in S["years"]), (m, g)
            assert .5 < S["right"] < .75 and S["miss"] <= S["miss0"] and S["open"] < S["right"], (m, g)
    E = STATS["markets"]["US"]["ext"]
    for ph in ("post", "early", "late"):
        assert 0 < E[ph]["market"] < 1
        for g in ("stocks", "funds"):
            R = E[ph][g]
            assert all(0 < k < 1.2 for k in R["k"]) and len(R["width"]) == 3 and all(.5 < w < 4 for w in R["width"]) and R["test"]["error"] < 1.01 and R["test"]["n"] > 5000, (ph, g)


def test_the_jobs_carry_the_new_files():
    y = {f: (ROOT / ".github" / "workflows" / f"{f}.yml").read_text() for f in ("site", "nightly_build")}
    for f in y.values():
        assert "scripts/tomorrow.js" in f and "scripts/tomorrow_stats.json" in f
    assert "tomorrow.js log build/data store last" in y["nightly_build"] and y["nightly_build"].index("tomorrow.js log") < y["nightly_build"].index("cp -r build/data store/site_data")
    assert 'tomorrow.js" build "$data"' in (ROOT / "scripts" / "score_and_news.sh").read_text() and "/site_data/tomorrow/" in (ROOT / "scripts" / "live_keeper.py").read_text()
    app = (ROOT / "site" / "app.js").read_text()
    for part in ("stock", "quick"):
        line = next(x for x in app.splitlines() if x.strip().startswith(part + ": ["))
        assert line.index('"quickgrade.js"') < line.index('"tomorrow.js"') < line.index('"nextclose.js"') < line.index('"quicktrade.js"')


# ---------------------------------------------------------------------- worked out a second time
def second():
    import sys
    sys.path.insert(0, str(ROOT / "scripts"))
    import check_tomorrow
    return check_tomorrow


def test_the_last_real_trade_counts_not_a_price_without_volume(site, tmp_path):
    """MicroPort (0853), December 31, 2026: no trade since August 31, but a price for every day since. A forecast from such a price is worth nothing."""
    d = tmp_path / "data"
    shutil.copytree(site, d)
    f = d / "prices" / "HK_0001.json"
    P = json.loads(f.read_text())
    P["d"]["v"][-9:] = [0] * 9
    f.write_text(json.dumps(P))
    subprocess.run([NODE, str(ROOT / "scripts" / "tomorrow.js"), "build", str(d)], check=True, capture_output=True, timeout=60)
    D = json.loads((d / "tomorrow" / "HK.json").read_text())
    assert D["rows"]["HK:0001"]["old"] == 9 and num(D["rows"]["HK:0001"]["d"]) == P["d"]["t"][-10] and "old" not in D["rows"]["HK:9618"]
    r = js(f"const T = require({LIB}), D = {json.dumps(D)}; console.log(JSON.stringify(['HK:0001', 'HK:9618'].map((i) => T.forecast(D, i, {{}}, {{}}, {ms('2026-12-31T12:00:00Z')}).none || 'yes')))")
    assert r == ["old", "yes"] and not any(q["wrong"] for q in second().behind(d).values())
    P["d"]["v"][-9:] = [None] * 9                                # an unknown volume is no proof that nobody traded
    f.write_text(json.dumps(P))
    subprocess.run([NODE, str(ROOT / "scripts" / "tomorrow.js"), "build", str(d)], check=True, capture_output=True, timeout=60)
    assert "old" not in json.loads((d / "tomorrow" / "HK.json").read_text())["rows"]["HK:0001"]


@pytest.mark.parametrize("m, i, key, change", [("HK", "HK:9618", "w", lambda v: v[:2] + [v[2] + .002] + v[3:]), ("HK", "HK:0001", "p", lambda v: v * 1.001), ("US", "US:JD", "b", lambda v: v + .01),
                                               ("US", "US:JD", "q", lambda v: [v[0] * 1.02, v[1]]), ("HK", "HK:0001", "x", lambda v: [[v[0][0], v[0][1] * 2]]), ("HK", "HK:0002", "c", lambda v: None),
                                               ("HK", "HK:9618", "l", lambda v: v + .0001), ("US", "US:FXI", "e", lambda v: -v), ("HK", "HK:0001", "g", lambda v: 1)])
def test_a_wrong_number_behind_a_forecast_is_found_and_its_forecast_not_shown(site, tmp_path, m, i, key, change):
    d = tmp_path / "data"
    shutil.copytree(site, d)
    assert not any(q["wrong"] for q in second().behind(d).values())
    f = d / "tomorrow" / f"{m}.json"
    D = json.loads(f.read_text())
    D["rows"][i][key] = change(D["rows"][i][key])
    f.write_text(json.dumps(D))
    assert set(second().behind(d)[m]["wrong"]) == {i}
    second().MOST_WRONG = .5                                     # this small site has only a few names
    try:
        second().sys.argv = ["check_tomorrow.py", str(d)]
        assert second().main() == 0
    finally:
        second().MOST_WRONG = .02
    D = json.loads(f.read_text())
    assert i not in D["rows"] and D["check"]["wrong"] == [i]
    assert js(f"const T = require({LIB}); console.log(JSON.stringify(T.forecast({json.dumps(D)}, '{i}', {{}}, {{}}, {ms('2026-12-31T12:00:00Z')})))") == {"none": "check"}


@pytest.mark.parametrize("now", ["2026-12-31T11:00:00Z", "2026-12-31T14:10:00Z", "2026-12-31T19:00:00Z", "2027-01-02T12:00:00Z"])
def test_the_kept_forecasts_are_worked_out_a_second_time(site, tmp_path, now):
    """before the opening in New York, with prices outside trading hours for some names, during its session and at the weekend"""
    live, t = tmp_path / "live", sec(now)
    D = {m: json.loads((site / "tomorrow" / f"{m}.json").read_text()) for m in ("US", "HK")}
    rng = np.random.default_rng(t)
    how = "pre" if t < sec("2026-12-31T14:30:00Z") else "regular" if t < sec("2026-12-31T21:00:00Z") else "post"
    at = min(t, sec("2027-01-01T00:55:00Z")) - 60
    q = {}
    for i in ("US:SPY", "US:FXI", "US:KWEB", "US:JD"):
        p = D["US"]["rows"][i]["p"]
        o, c = p * math.exp(rng.normal(0, .02)), p * math.exp(rng.normal(0, .05))
        q[i] = [round(c, 4), p, at, None if how == "pre" else round(c * 1.001, 4), how, None if how == "pre" else round(o, 4)]
    if how == "pre":
        del q["US:JD"]                                           # nobody trades it yet: the market's move counts
    for m in ("US", "HK"):
        (live / m).mkdir(parents=True)
        (live / m / "quotes.json").write_text(json.dumps({"q": q if m == "US" else {}}))
    subprocess.run([NODE, str(ROOT / "scripts" / "tomorrow.js"), "last", str(site), str(live), str(t)], check=True, capture_output=True, timeout=60)
    first = {m: json.loads((live / m / "forecast.json").read_text()) for m in ("US", "HK") if (live / m / "forecast.json").exists()}
    assert "HK" in first and ("US" in first) == (how == "pre")
    seen = second().kept(site, live, t)
    assert set(seen) == set(first) and all(q["names"] == len(first[m]["rows"]) and not q["wrong"] for m, q in seen.items()), seen
    first["HK"]["rows"]["HK:9618"][1] *= 1.0005                  # a wrong one is taken out of the record, the others stay
    (live / "HK" / "forecast.json").write_text(json.dumps(first["HK"]))
    assert set(second().kept(site, live, t)["HK"]["wrong"]) == {"HK:9618"}
    assert set(json.loads((live / "HK" / "forecast.json").read_text())["rows"]) == set(first["HK"]["rows"]) - {"HK:9618"}


def test_the_second_calculation_runs_in_every_job():
    assert 'check_tomorrow.py" "$data"' in (ROOT / "scripts" / "score_and_news.sh").read_text() and "check_tomorrow.py" in (ROOT / "scripts" / "live_keeper.py").read_text()
    for f in ("site", "nightly_build"):
        assert "scripts/check_tomorrow.py" in (ROOT / ".github" / "workflows" / f"{f}.yml").read_text()
    assert "check_tomorrow" in (ROOT / ".github" / "workflows" / "tests.yml").read_text()
    src = (ROOT / "scripts" / "check_tomorrow.py").read_text()
    assert "import numpy" not in src and "import pandas" not in src
