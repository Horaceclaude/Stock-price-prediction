"""The Trading Signals Brief (site/brief.js): every number against reference values worked out here on their own, every label rule at
its edges, short histories, prices that never move, the time line and the headline. Needs Node.js; skipped where it is missing."""
import json
import re
import shutil
import subprocess
from pathlib import Path

import numpy as np
import pytest

NODE = shutil.which("node")
pytestmark = pytest.mark.skipif(NODE is None, reason="Node.js not installed")
RUN = Path(__file__).parent / "js" / "run.js"
DAY0 = 20000                                                # a day number (Oct 4, 2024)


def js(data, tmp_path):
    i, o = tmp_path / "in.json", tmp_path / "out.json"
    i.write_text(json.dumps(data))
    subprocess.run([NODE, str(RUN), "brief", str(i), str(o)], check=True, timeout=120)
    return json.loads(o.read_text())


def card(c, h=None, lo=None, v=None, market="US", **kw):
    c = [float(x) for x in c]
    n = len(c)
    d = {"t": [DAY0 + k for k in range(n)], "o": c, "h": [float(x) for x in (h if h is not None else [x * 1.01 for x in c])],
         "l": [float(x) for x in (lo if lo is not None else [x * 0.99 for x in c])], "c": c, "v": [float(x) for x in (v if v is not None else [1e6] * n)]}
    x = {"r": {"market": market, "price": c[-1], "short_term": {}}, "market": market, "fund": False, "P": {"d": d, "div": kw.pop("div", [])}, "live": False, "full": d, "thin": False,
         "plan": None, "filings": {"rows": [], "checked": True}, "news": {"at": 5, "pts": []}, "due": None}
    x.update(kw)
    return x


def row(b, key):
    return next(r for r in b["rows"] if r["key"] == key)


def walk(n=320, seed=3, drift=0.0005):
    rng = np.random.default_rng(seed)
    c = 50 * np.exp(np.cumsum(rng.normal(drift, 0.015, n)))
    h, lo = c * (1 + rng.uniform(0.001, 0.02, n)), c * (1 - rng.uniform(0.001, 0.02, n))
    return c, h, lo, rng.integers(5e5, 3e6, n)


def ref_rsi(c, n):
    up, dn = np.maximum(np.diff(c), 0), np.maximum(-np.diff(c), 0)
    g, b, out = up[:n].mean(), dn[:n].mean(), []
    out.append(100 - 100 / (1 + g / b))
    for k in range(n, len(up)):
        g, b = (g * (n - 1) + up[k]) / n, (b * (n - 1) + dn[k]) / n
        out.append(100 - 100 / (1 + g / b))
    return out


def test_every_number_matches_a_reference(tmp_path):
    c, h, lo, v = walk()
    b = js({"cards": [card(c, h, lo, v)]}, tmp_path)["cards"][0]
    for p in row(b, "ma")["pairs"]:
        assert p["F"] == pytest.approx(c[-p["f"]:].mean()) and p["S"] == pytest.approx(c[-p["s"]:].mean())
        assert p["side"] == np.sign(p["F"] - p["S"])
        # the day of the last cross, counted by hand
        dif = np.array([c[k - p["f"] + 1:k + 1].mean() - c[k - p["s"] + 1:k + 1].mean() for k in range(p["s"] - 1, len(c))])
        flips = np.nonzero(np.sign(dif[1:]) != np.sign(dif[:-1]))[0]
        assert p["cross"] == (flips[-1] + 1 + p["s"] - 1 if len(flips) else None)
    q, w = row(b, "boll"), c[-20:]
    assert q["up"] == pytest.approx(w.mean() + 2 * w.std()) and q["lo"] == pytest.approx(w.mean() - 2 * w.std())
    assert q["B"] == pytest.approx((c[-1] - q["lo"]) / (q["up"] - q["lo"]))
    r = ref_rsi(c, 12)
    assert q["rsi"] == pytest.approx(r[-1]) and q["rsi0"] == pytest.approx(r[-2])
    z = row(b, "vol")
    m = ((c - lo) - (h - c)) / (h - lo) * v
    assert z["cmf"] == pytest.approx(m[-20:].sum() / v[-20:].sum()) and z["ratio"] == pytest.approx(v[-1] / v[-21:-1].mean())
    s = row(b, "lvl")
    lows = [lo[-n:].min() for n in (10, 20, 60, 250)]
    assert s["sup"]["p"] in [pytest.approx(x) for x in lows] and s["sup"]["p"] < c[-1] < s["res"]["p"]
    assert b["again"]                                                                        # the same numbers give the same words


def test_moving_average_labels(tmp_path):
    n = 260
    up, down = np.linspace(50, 100, n), np.linspace(100, 50, n)
    turn = np.concatenate([np.linspace(100, 60, n - 4), [70, 80, 90, 100]])                   # a sudden jump: only the short pair has crossed
    old = np.concatenate([np.linspace(100, 50, 200), np.linspace(50, 58, 40)])               # two pairs up without a new cross, MA50 below MA200
    b = js({"cards": [card(x) for x in (up, down, turn, old)]}, tmp_path)["cards"]
    ma = [row(x, "ma") for x in b]
    assert [m["stance"] for m in ma[:2]] == ["Bullish", "Bearish"]
    assert "no new cross in the last 5 trading days" in ma[0]["text"][0] and ma[0]["text"][0].count(" is above ") == 3
    assert ma[2]["pairs"][0]["fresh"] and "Fresh golden cross: MA5" in ma[2]["text"][0]
    sides = [p["side"] for p in ma[3]["pairs"]]
    assert sum(sides) == 1 and not any(p["fresh"] for p in ma[3]["pairs"]) and ma[3]["stance"] == "Neutral"
    for m in ma:
        assert "golden" not in m["text"][0] or any(p["fresh"] and p["side"] > 0 for p in m["pairs"])


def test_a_dividend_is_not_a_death_cross(tmp_path):
    # flat at 100, a dividend of 10 paid 3 days ago: the price drops, the owner lost nothing
    c = np.array([100.0] * 297 + [90.0] * 3) + np.arange(300) * 0.001
    b = js({"cards": [card(c, div=[[DAY0 + 297, 10.0]]), card(c)]}, tmp_path)["cards"]
    assert all(p["side"] > 0 for p in row(b[0], "ma")["pairs"]) and "death" not in row(b[0], "ma")["text"][0]
    assert "death cross" in row(b[1], "ma")["text"][0]
    # on the ex-dividend day itself: below every low of 60 days only because of the dividend
    c = np.array([100.0] * 299 + [90.0])
    b = js({"cards": [card(c, div=[[DAY0 + 299, 10.0]]), card(c)]}, tmp_path)["cards"]
    assert row(b[0], "lvl")["stance"] == "Neutral" and row(b[1], "lvl")["stance"] == "Bearish"


def test_band_and_rsi_labels(tmp_path):
    base = 100 + np.sin(np.arange(200))
    hot = np.concatenate([base, [103, 105, 108]])
    cold = np.concatenate([base, [97, 94, 90, 85, 78, 80]])                                   # below the band yesterday, now turning up
    sinking = np.concatenate([base, [97, 94, 90, 85, 78]])
    b = js({"cards": [card(x) for x in (hot, cold, sinking, base)]}, tmp_path)["cards"]
    q = [row(x, "boll") for x in b]
    assert q[0]["stance"] == "Bearish" and q[0]["c"] > q[0]["up"] and q[0]["rsi"] > 70 and "overbought (>70)" in q[0]["text"][0]
    assert q[1]["stance"] == "Bullish" and q[1]["rsi"] > q[1]["rsi0"] and q[1]["rsi0"] < 30
    assert q[2]["stance"] == "Neutral" and "no recovery yet" in q[2]["text"][0]
    assert q[3]["stance"] == "Neutral" and "inside the Bollinger Bands" in q[3]["text"][0]


def test_volume_labels_and_thin_trading(tmp_path):
    c = np.linspace(50, 51, 100)
    top, bottom = dict(h=c, lo=c * 0.98), dict(h=c * 1.02, lo=c)                             # closes at the day's high / low: CMF +1 / -1
    weak = [1e6] * 99 + [5e5]
    b = js({"cards": [card(c, **top), card(c, **bottom), card(c, v=weak, **top), card(c, thin=True, **top), card(c, v=[0] * 100, **top)]}, tmp_path)["cards"]
    z = [row(x, "vol") for x in b]
    assert [x["stance"] for x in z] == ["Bullish", "Bearish", "Neutral", "Neutral", "Neutral"]
    assert z[0]["cmf"] == pytest.approx(1) and z[1]["cmf"] == pytest.approx(-1) and z[2]["ratio"] == pytest.approx(0.5) and "(weak)" in z[2]["text"][0]
    assert "hardly traded" in z[3]["tags"] and "Hardly traded" in b[3]["html"] and "Hardly traded" not in b[0]["html"]
    assert z[4]["none"] and "unavailable" in z[4]["text"][0]


def test_today_without_volume_uses_the_last_full_day(tmp_path):
    c, h, lo, v = walk()
    x = card(c, h, lo, v)
    x["P"] = {"d": {k: list(a) + [a[-1] + 1 if k == "t" else 0 if k == "v" else a[-1] * 1.01] for k, a in x["full"].items()}, "div": []}
    x["live"] = True
    b = js({"cards": [x]}, tmp_path)["cards"][0]
    assert row(b, "vol")["day"] == DAY0 + len(c) - 1 and row(b, "vol")["v"] == v[-1] and row(b, "boll")["text"][0].startswith("Price ")


def test_new_listings_and_prices_that_never_move(tmp_path):
    c, h, lo, v = walk(400)
    cards = [card(c[:n], h[:n], lo[:n], v[:n]) for n in (1, 2, 15, 21, 45, 60, 199, 200)] + [card([1620.0] * 300, h=[1620.0] * 300, lo=[1620.0] * 300)]
    b = js({"cards": cards}, tmp_path)["cards"]
    for x in b:
        assert x["again"] and len(x["rows"]) == 5
        for t in [t for r in x["rows"] for t in r["text"]] + x["headline"] + [x["html"]]:
            assert not re.search(r"NaN|undefined|null|Infinity|\[object", t), t
    assert row(b[2], "ma")["none"] and "at least 20" in row(b[2], "ma")["text"][0]
    assert "MA60 and MA200 left out: only 45 trading days" in row(b[4], "ma")["text"][0] and "MA200 left out" in row(b[6], "ma")["text"][0] and "left out" not in row(b[7], "ma")["text"][0]
    assert row(b[-1], "boll")["none"] and row(b[-1], "ma")["stance"] == "Neutral"
    # a headline speaks only of what there is data for
    assert b[0]["headline"][0] == "No clear signal: too little price history so far" and "too few days" in b[0]["headline"][1]
    quiet = js({"cards": [card([1620.0] * 300, h=[1620.0] * 300, lo=[1620.0] * 300, v=[0] * 300)]}, tmp_path)["cards"][0]
    assert "volume" not in quiet["headline"][0] and "buyers" not in quiet["headline"][1] and "RSI" not in quiet["headline"][0]


def test_key_levels_of_a_newer_listing_use_all_its_days(tmp_path):
    """40 days of prices: a high on the 10th day was left out, because only the last 10 and 20 days were searched ("no earlier high ... is above the price")."""
    def one(n, at):                                                # the price ends just under every high but one
        c, h = np.full(n, 50.0), np.full(n, 50.5)
        c[-1], h[at] = 50.4, 60.6
        return card(c, h=h)
    young, year, sixty = (row(b, "lvl")["text"] for b in js({"cards": [one(40, 9), one(400, 200), one(60, 9)]}, tmp_path)["cards"])
    assert "resistance 60.60 (40-day high" in young[0] and "60.60" in young[1]
    assert "resistance 60.60 (52-week high" in year[0] and "resistance 60.60 (60-day high" in sixty[0]                # as before


def test_levels_plan_and_breakouts(tmp_path):
    c = np.concatenate([np.full(200, 50.0), [55.0]])
    fall = np.concatenate([np.full(200, 50.0), [45.0]])
    plan = {"target": 60.0, "t1": 57.5, "stop": 52.25, "label": "Watch", "score": 61}
    b = js({"cards": [card(c, plan=plan), card(fall)]}, tmp_path)["cards"]
    s = row(b[0], "lvl")
    assert s["stance"] == "Bullish" and "target 57.50–60.00 (+4.5% to +9.1%), stop-loss 52.25 (−5.0%)" in s["text"][0] and "(Watch, 61/100)" in s["text"][1]
    assert {x[1] for x in s["lines"]} >= {"Target", "Stop-loss"} and row(b[1], "lvl")["stance"] == "Bearish"
    assert "target" not in row(b[1], "lvl")["text"][0]
    assert 'data-go="qt-card"' in b[0]["html"] and "{qt}" not in b[0]["html"]


def test_official_papers(tmp_path):
    from datetime import date, timedelta
    c = np.linspace(50, 51, 100)
    last = date(1970, 1, 1) + timedelta(days=DAY0 + 99)
    iso = lambda k: (last - timedelta(days=k)).isoformat()                                    # noqa: E731
    rows = [{"d": iso(2), "t": "16:05", "k": "results", "f": "8-K", "u": "https://www.sec.gov/x"}, {"d": iso(1), "t": "09:00", "k": "buyback"}]
    old = [{"d": iso(9), "t": "16:05", "k": "people"}]
    cut = "2024-12-20: A bank cut its price target from $10 to $9\u20632024-12-20: A bank cut the price it expects in about a year from $10 to $9"
    b = js({"cards": [card(c, filings={"rows": rows, "checked": True}), card(c, filings={"rows": old, "checked": True}, news={"at": 3, "pts": [["words in 12 headlines: 1 good one, 0 bad ones\u2063the same", 0.5, None], [cut, -2.5, None]]}), card(c, filings={"rows": [], "checked": False, "asked": "2026-12-20"}), card(c, fund=True)]}, tmp_path)["cards"]
    t = [row(x, "news") for x in b]
    assert "financial results (8-K), filed with the SEC." in t[0]["text"][0] and "buyback" not in t[0]["text"][0] and "https://www.sec.gov/x" in b[0]["html"]
    assert t[1]["stance"] == "Bearish" and t[1]["text"][0].startswith("Dec 20: A bank cut its price target from $10 to $9. No material filing found in the last 5 trading days (latest: management or board change")
    assert t[2]["none"] and "last checked 2026-12-20" in t[2]["text"][0] and "holdings" in t[3]["text"][0]


def test_the_news_label_needs_clear_points_and_names_the_reason(tmp_path):
    c, due = np.linspace(50, 51, 100), ["results due by 2024-12-20\u2063its results come out", -1, None, "due"]
    good, bad = ["headline tone: P 6, N 0\u2063six good words, no bad one", 2, None], ["price targets: 0 raised, 2 cut\u20632 target prices lowered", -0.67, "https://x.example/a"]
    N = [{"at": 7, "pts": [good]}, {"at": 6.4, "pts": [good]}, {"at": 6.33, "pts": [bad, good]}, {"at": 4, "pts": [due]}, {"at": 5.5, "pts": [due, good]}, {"at": 3.5, "pts": [good, bad]}, None]
    b = js({"cards": [card(c, news=x) for x in N]}, tmp_path)["cards"]
    t = [row(x, "news") for x in b]
    assert [x["stance"] for x in t] == ["Bullish", "Neutral", "Neutral", "Neutral", "Bullish", "Bearish", "Neutral"]
    assert t[0]["text"][0].startswith("Headline tone: P 6, N 0. ") and t[0]["text"][1].startswith("Six good words, no bad one. ")
    assert t[2]["text"][0].startswith("Headlines and analysts give 6.3 of 10 news points: too close to the middle for a label. ")
    assert t[3]["text"][0].startswith("No material filing")                          # a results date alone is neither good nor bad news
    assert t[5]["text"][0].startswith("Price targets: 0 raised, 2 cut. ") and "https://x.example/a" in b[5]["html"]
    word = lambda p, n: {"at": 7, "p": p, "n": n, "pts": [["headline tone: P 1\u2063words: 1 good one", 1, None, "words"], ["the price confirms\u2063the price agrees", 1, None]]}      # noqa: E731
    one, two = (row(q, "news") for q in js({"cards": [card(c, news=word(1, 0)), card(c, news=word(3, 1))]}, tmp_path)["cards"])
    assert one["stance"] == "Neutral" and one["text"][0].startswith("Headline tone: P 1: one word alone gives no label. ") and two["stance"] == "Bullish"
    fund = js({"cards": [card(c, fund=True, news=N[0])]}, tmp_path)["cards"][0]
    assert row(fund, "news")["stance"] == "Bullish" and row(fund, "news")["text"][0] == "Headline tone: P 6, N 0. A fund files no company news; its price follows the holdings it tracks."


def test_the_news_row_has_two_sentences_at_most(tmp_path):
    c, when = np.linspace(50, 51, 100), {"date": "2027-01-05", "sure": True}
    word = {"at": 7, "p": 1, "n": 0, "pts": [["headline tone: P 1\u2063words: 1 good one", 1, None, "words"]]}
    good = {"at": 7, "pts": [["headline tone: P 6, N 0\u2063six good words, no bad one", 2, None]]}
    for x in js({"cards": [card(c, news=n, due=d) for n in (word, good, None) for d in (when, None)]}, tmp_path)["cards"]:
        for t in row(x, "news")["text"]:
            assert len(re.findall(r"\.(?= [A-Z])|\.$", t)) <= 2 and t.endswith("."), t
    both = row(js({"cards": [card(c, news=good, due=when)]}, tmp_path)["cards"][0], "news")["text"]
    assert "; results due on " in both[0] and "; its next results come out on " in both[1]


def test_the_year_is_365_days_and_old_dates_carry_their_year(tmp_path):
    days = [t for t in range(DAY0, DAY0 + 600) if (t + 3) % 7 < 5]                    # weekdays
    c = np.full(len(days), 50.0)
    h, lo = c.copy(), c.copy()
    k = next(i for i, t in enumerate(days) if t > days[-1] - 365)
    h[k - 1], h[k], lo[k + 5] = 90, 80, 40                                            # one day too old; the first day of the year
    x = card(c, h, lo)
    x["P"]["d"]["t"] = days
    t = row(js({"cards": [x]}, tmp_path)["cards"][0], "lvl")
    assert t["res"]["p"] == 80 and "80.00 (52-week high, " in t["text"][0] and t["sup"]["p"] == 40
    iso = lambda d: __import__("datetime").date(1970, 1, 1) + __import__("datetime").timedelta(days=int(d))      # noqa: E731
    assert iso(days[k]).year != iso(days[-1]).year and f", {iso(days[k]).year})" in t["text"][0]


def test_the_time_line(tmp_path):
    s = js({"stamps": [["HK", "2026-12-23", "2026-12-23T05:30:00Z", "2026-12-23T05:31:00Z"], ["US", "2026-12-23", "2026-12-23T18:05:00Z", "2026-12-23T18:06:00Z"], ["US", "2026-12-24", None, "2026-12-26T12:00:00Z"],
                       ["HK", "2026-12-24", None, "2026-12-24T06:00:00Z"], ["HK", "2026-12-24", None, "2026-12-25T03:00:00Z"], ["HK", "2026-12-22", None, "2026-12-23T03:00:00Z"]]}, tmp_path)["stamps"]
    assert s[0] == "Updated: Dec 23 13:30 HKT · Daily signals (separate from 5m chart) · market open"
    assert s[1] == "Updated: Dec 23 13:05 EST · Daily signals (separate from 5m chart) · market open"
    assert s[2] == "Official close: 2026-12-24 · Daily signals (separate from 5m chart) · market closed (weekend)"
    assert s[3].endswith("market closed (half day)") and s[4].endswith("market closed (holiday)") and "no newer price has reached this page yet" in s[5]


def test_the_headline_fits_for_every_mix_of_labels(tmp_path):
    S = ["Bullish", "Bearish", "Neutral"]
    heads = [[{"key": "ma", "stance": a, "pairs": [{"fresh": f, "side": 1 if a == "Bullish" else -1}]}, {"key": "boll", "stance": b}, {"key": "vol", "stance": "Neutral" if w else v, "weak": w}, {"key": "lvl", "stance": k}, {"key": "news", "stance": n}]
             for a in S for b in S for v in S for k in S for n in S for w in (True, False) for f in (True, False)]
    for pro, plain in js({"heads": heads}, tmp_path)["heads"]:
        for t in (pro, plain):
            assert 20 < len(t) <= 95 and "  " not in t and "..." not in t and "…" not in t and not t.endswith((",", " and", " with", " but")), t
    one = js({"heads": [[{"key": "ma", "stance": "Bullish", "pairs": [{"fresh": True, "side": 1}]}, {"key": "boll", "stance": "Bearish"}, {"key": "vol", "stance": "Neutral", "weak": True}]]}, tmp_path)["heads"][0]
    assert one[0] == "Bullish MA crossovers contrast with overbought RSI and weak volume"


def test_both_wordings_carry_the_same_numbers(tmp_path):
    cards = []
    for seed in range(12):
        c, h, lo, v = walk(300, seed, drift=(-1) ** seed * 0.002)
        cards.append(card(c, h, lo, v, market="HK" if seed % 2 else "US"))
    num = lambda t: sorted(re.findall(r"\d[\d,.]*\d|\d", t))                                   # noqa: E731
    for b in js({"cards": cards}, tmp_path)["cards"]:
        for r in b["rows"]:
            if r["key"] in ("ma", "vol", "boll"):
                pro, plain = (re.sub(r"MA(\d+)|CMF-20|RSI\(12\)|(\d+)-day", " ", t) for t in r["text"])
                assert num(pro) == num(plain), r["text"]
            assert not re.search(r"  | \.| ,|Where as|\.\.", " ".join(r["text"])), r["text"]


# ------------------------------------------------------------------ the tag of each row: what our own test found
def test_every_row_has_one_tag_with_the_tests_own_numbers(tmp_path):
    out = js({"cards": [], "test": True}, tmp_path)
    T, say = out["test"], {}
    for m in ("US", "HK"):
        for k in ("ma", "boll", "vol", "lvl"):
            for lab in ("Bullish", "Bearish"):
                n, d, t, d2, t2, was = T[m][k][lab]
                assert n > 10000 and abs(d) < 1 and abs(d2) < 1
                say[m, k, lab] = out["verdicts"][m][k][lab]
                assert say[m, k, lab] == ("effect" if abs(t) >= 3 and d * was > 0 else "hint" if abs(t) >= 2 else "")
    # the test's own result: 13 of 16 labels without a clear effect, two effects and one weak hint, all in Hong Kong
    assert {q: v for q, v in say.items() if v} == {("HK", "ma", "Bullish"): "effect", ("HK", "ma", "Bearish"): "effect", ("HK", "vol", "Bearish"): "hint"}
    up, down = np.linspace(50, 100, 260), np.linspace(100, 50, 260)
    lo = dict(h=down * 1.02, lo=down * 0.999)                                              # closes near the day's low
    b = js({"cards": [card(up, market=m) for m in ("US", "HK")] + [card(down, market=m, **lo) for m in ("US", "HK")]}, tmp_path)["cards"]
    tags = [{r["key"]: (r["stance"], r["proof"]["tag"]) for r in x["rows"]} for x in b]
    assert tags[0]["ma"] == ("Bullish", "Tested: no clear effect") and tags[1]["ma"] == ("Bullish", "Tested: small effect")
    assert tags[2]["ma"] == ("Bearish", "Tested: no clear effect") and tags[3]["ma"] == ("Bearish", "Tested: small effect")
    assert tags[2]["vol"] == ("Bearish", "Tested: no clear effect") and tags[3]["vol"] == ("Bearish", "Tested: small effect")
    for x in b:
        for r in x["rows"]:
            assert r["proof"]["tag"] in ("Tested: no clear effect", "Tested: small effect", "Not tested")
            assert (r["proof"]["tag"] == "Not tested") == (r["stance"] == "Neutral" or r["key"] == "news"), r
        assert x["html"].count('class="tb-tag tb-proof"') == x["html"].count('class="tb-why"') == 5
        assert not re.search(r"NaN|undefined|null|\[object", x["html"])
    pro, plain = row(b[1], "ma")["proof"]["text"]
    for t in (pro, plain):
        assert "255,529 cases" in t and "0.21%" in t and "0.18%" in t and "+4.9" in t and "+5.1" in t and "Jan 2020 to Dec 2026" in t and "0.40%" in t and "Hong Kong" in t
    assert "0.21% better" in plain and "0.12% worse" in row(b[3], "ma")["proof"]["text"][1]
    hint = row(b[3], "vol")["proof"]["text"]
    assert "weak hint" in hint[0] and "may be luck" in hint[1] and "from 2015 to 2019 it went the other way" in hint[1]
    assert "easily be luck" in row(b[0], "ma")["proof"]["text"][1] and "513,744 cases" in row(b[0], "ma")["proof"]["text"][0]


def test_what_was_not_tested_says_so(tmp_path):
    up = np.linspace(50, 100, 260)
    b = js({"cards": [card(up), card(up, fund=True), card(up, v=[1500] * 260), card(up, v=[13000] * 260, market="HK"), card(up, v=[17000] * 260, market="HK"), card(up[:45], h=up[:45], lo=up[:45] * 0.98),
                      card(up, h=up * 1.08, lo=up * 0.92), card(np.full(200, 50.0))]}, tmp_path)["cards"]
    t = [row(x, "ma")["proof"] for x in b]
    assert [q["tag"] for q in t] == ["Tested: no clear effect", "Not tested", "Not tested", "Not tested", "Tested: small effect", "Not tested", "Not tested", "Not tested"]
    assert "not on funds" in t[1]["text"][1] and all("US$200,000" in q["text"][1] for q in (t[2], t[3], t[6], row(b[5], "vol")["proof"])) and row(b[5], "vol")["stance"] == "Bullish" and "Neutral" in t[7]["text"][0]
    news = row(b[0], "news")["proof"]
    assert news["tag"] == "Not tested" and all("Dec 23, 2026" in q and "archive of old headlines" in q for q in news["text"])
    lvl = row(js({"cards": [card(up, h=up, lo=up * 0.98)]}, tmp_path)["cards"][0], "lvl")
    assert lvl["stance"] == "Bullish" and "60-day breakout or breakdown" in lvl["proof"]["text"][0] and "not the floor, ceiling, target and stop-loss prices" in lvl["proof"]["text"][1]
    none = js({"cards": [card(up, v=[0] * 260)]}, tmp_path)["cards"][0]
    assert row(none, "vol")["none"] and row(none, "vol")["proof"]["tag"] == "Not tested"
