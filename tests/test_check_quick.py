"""The second calculation of the quick-trade scores (scripts/check_quick.py): it agrees with the scores at the close and during the day, it finds a
wrong number wherever it stands, and a name with a wrong number loses its score instead of showing it.
Needs Node.js (present on GitHub's runners); skipped where it is missing."""
import json
import re
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest

from scripts import check_quick as CQ
from tests.test_live_grades import at, news, quotes, site
from tests.test_livescore import one_sided
from tests.test_site_js import NODE

pytestmark = pytest.mark.skipif(NODE is None, reason="Node.js not installed")
ROOT = Path(__file__).resolve().parents[1]


def build(root):
    subprocess.run([NODE, str(ROOT / "scripts" / "quick_grades.js"), str(root), str(root)], check=True, capture_output=True, cwd=ROOT)
    return json.loads((root / "quick_grades.json").read_text())


def call(*args):
    return subprocess.run([sys.executable, str(ROOT / "scripts" / "check_quick.py"), *map(str, args)], capture_output=True, text=True, cwd=ROOT)


@pytest.fixture(scope="module")
def shop(tmp_path_factory):
    """Both markets in one folder, with papers, dividends and results of every kind."""
    d = tmp_path_factory.mktemp("shop")
    papers = {f"US:S{k}": [{"d": "2026-12-21", "t": "17:10", "k": kind, "u": f"https://www.sec.gov/Archives/edgar/data/1/{k:018d}/x.htm"}] for k, kind in
              ((0, "results"), (1, "legal"), (2, "dilute"), (3, "takeover"), (4, "people"), (20, "results"), (50, "results"))}
    us = site(d, "US", n=56, name="us", filings=papers, div={"US:S7": [[20430, .8]], "US:SPY": [[20440, 1.7]]})
    hk = site(d, "HK", n=52, name="hk")
    index = []
    for x in (us, hk):
        index += json.loads((x / "index.json").read_text())
    for sub in ("stocks", "prices"):
        for f in (hk / sub).iterdir():
            shutil.copy(f, us / sub / f.name)
    F, H = json.loads((us / "filings.json").read_text()), json.loads((hk / "filings.json").read_text())
    F["checked"] += [i for i in H["checked"] if i != "HK:0009"]
    F["dividends"] = {"HK:0004": [{"x": "2026-12-23", "a": 1.5}], "HK:0005": [{"x": "2026-12-28", "a": None}], "HK:0006": [{"x": "2026-12-23", "a": None}]}
    F["changes"] = {"HK:0010": [{"k": "rights", "x": "2026-12-29", "n": 11, "per": 1, "p": .9, "d": "2026-12-11", "u": "https://www1.hkexnews.hk/a.pdf"}],      # inside the trade
                    "HK:0011": [{"k": "gift", "x": "2026-12-18", "d": "2026-12-01", "u": None}], "HK:0012": [{"k": "gift", "x": "2026-12-18", "f": .97, "d": "2026-12-01", "u": None}],
                    "HK:0013": [{"k": "split", "x": "2026-12-18", "d": "2026-12-01", "u": None}], "HK:0014": [{"k": "rights", "x": "2027-02-01", "d": "2026-12-01", "u": None}]}
    (us / "filings.json").write_text(json.dumps(F))
    (us / "index.json").write_text(json.dumps(index))
    for i, more in (("US_S9", {"short_term": {"next_results_date": "2026-12-28"}}), ("US_S10", {"stale_days": 4}), ("US_S11", {"fiscal_year_end": "2025-10-31"})):
        f = us / "stocks" / f"{i}.json"
        r = json.loads(f.read_text())
        for k, v in more.items():
            r[k] = {**r[k], **v} if isinstance(v, dict) else v
        f.write_text(json.dumps(r))
    build(us)
    return us


def fresh(shop, tmp_path):
    d = tmp_path / "shop"
    shutil.copytree(shop, d)
    return d


def test_both_programs_agree_at_the_close(shop):
    out, G = CQ.closing(shop)
    assert out["wrong"] == {} and set(out["markets"]) == {"US", "HK"} and len(G["rows"]) == 110
    assert out["markets"]["US"]["numbers"] > 55 * 57 and out["markets"]["US"]["second"] == 0
    kinds = {g["od"]["sit"] for g in G["rows"].values()}
    assert len(kinds) >= 5 and "due" in kinds, kinds                                       # the comparison covered different kinds of moments


@pytest.mark.parametrize("where,change", [(("plan", "s"), .995), (("plan", "t1"), 1.01), (("plan", "e"), 1.01), (("plan", "rr"), 1.05), (("f", "atr"), 1.01), (("f", "r5"), 1.1), (("f", "s200"), 1.001), (("f", "rs"), .9),
                                          (("od", "p1"), 1.01), (("od", "up"), 1.2), (("ev", "g"), 1.05), (("ev", "conf"), 1.02), (("ev", "win"), 1.01), (("cost", "rt"), 1.1), (("pts", "moment"), 1.02), (("mv", 0), 1.01), (("mv", 1), 1.01), (("mv", 2), 1.03), (("mv", 3), 1.03), (("wk", 0), 1.01), (("wk", 1), 1.01), (("f", "sd"), 2), (("raw",), 1.05), (("g",), 1.05), (("lp",), 1.2)])
def test_every_wrong_number_is_found(shop, where, change):
    """one number of one name changed by a little: the check names this security, and says which number it is"""
    out, G = CQ.closing(shop)
    i = next(k for k, g in G["rows"].items() if k.startswith("US") and g["g"] > 25 and g["lp"] > 3 and g["od"]["up"] > .01 and .1 < g["ev"]["conf"] < .9 and g["f"]["rs"] and (where[0] != "wk" or g.get("wk")))
    row = json.loads(json.dumps(G["rows"][i]))
    at_ = row
    for k in where[:-1]:
        at_ = at_[k]
    at_[where[-1]] = at_[where[-1]] + change if where[-1] == "sd" else at_[where[-1]] * change if len(where) > 1 else round(at_[where[-1]] * change + .5)
    X = CQ.LOOK and {k: v for k, v in CQ.measure_all(CQ.reader(shop), [x["id"] for x in json.loads((shop / "index.json").read_text())], json.loads((shop / "filings.json").read_text())["dividends"], CQ.Days(), {}).items()}
    S = json.loads((ROOT / "scripts" / "quick_stats.json").read_text())
    wrong, _ = CQ.judge({i: row}, X, "US", json.loads((shop / "filings.json").read_text()), S, CQ.Days())
    assert list(wrong) == [i] and wrong[i], where


def test_a_wrong_measured_speed_is_found(shop, tmp_path):
    """the card "Rise speed vs. drop speed" stands on numbers of its own file: one of them changed by a little"""
    for where, change in ((("w", "60", 3), 1.0001), (("w", "250", 7), 1.001), (("w", "20", 1), 2)):
        d = fresh(shop, tmp_path / str(where[1]))
        f = d / "score" / "US_S31.json"
        doc = json.loads(f.read_text())
        doc["moves"][where[0]][where[1]][where[2]] *= change
        f.write_text(json.dumps(doc))
        out, _ = CQ.closing(d)
        assert list(out["wrong"]) == ["US:S31"] and f"over {where[1]} days" in out["wrong"]["US:S31"][0], where


def test_a_label_or_limit_that_does_not_fit_is_found(shop):
    out, G = CQ.closing(shop)
    X = CQ.measure_all(CQ.reader(shop), [x["id"] for x in json.loads((shop / "index.json").read_text())], json.loads((shop / "filings.json").read_text())["dividends"], CQ.Days(), {})
    S, F = json.loads((ROOT / "scripts" / "quick_stats.json").read_text()), json.loads((shop / "filings.json").read_text())
    i = max((k for k in G["rows"] if k.startswith("US") and not G["rows"][k]["hard"] and G["rows"][k]["v"] != "Buy"), key=lambda k: G["rows"][k]["raw"])
    for more in ({"v": "Buy"}, {"g": 88, "v": "Buy", "raw": 88}, {"due": {"date": "2026-12-24"}}, {"state": "fall5"}):
        wrong, _ = CQ.judge({i: {**G["rows"][i], **more}}, X, "US", F, S, CQ.Days())
        assert i in wrong, more


def test_a_wrong_name_loses_its_score_and_the_page_knows_why(shop, tmp_path):
    d = fresh(shop, tmp_path)
    G = json.loads((d / "quick_grades.json").read_text())
    G["rows"]["US:S30"]["plan"]["s"] *= .97
    (d / "quick_grades.json").write_text(json.dumps(G))
    r = call(d)
    now, seen, about = (json.loads((d / f).read_text()) for f in ("quick_grades.json", "quick_check.json", "score/about.json"))
    assert r.returncode == 0 and "US:S30" not in now["rows"] and len(now["rows"]) == 109 and not (d / "score" / "US_S30.json").exists()
    assert now["check"] == seen == about["check"] and "stop" in seen["wrong"]["US:S30"][0] and seen["held"] == [] and about["rows"] == {}
    assert now["generated"] == G["generated"] == json.loads((d / "score" / "US_S31.json").read_text())["generated"]


def test_a_day_on_which_a_share_becomes_another_thing(shop):
    """New World Development, January 8, 2027: 11 new shares at HK$0.90 for each one held. By the terms the price more than halves that day, and nobody loses
    anything by it: no plan may run across it. The same for a change that has passed and isn't in the older prices yet."""
    rows = json.loads((shop / "quick_grades.json").read_text())["rows"]
    ahead, since = rows["HK:0010"], rows["HK:0011"]
    price = json.loads((shop / "stocks" / "HK_0010.json").read_text())["price"]
    assert ahead["change"]["ahead"] == 1 and ahead["g"] <= 49 and ahead["v"] == "Avoid" and f"about {(price + 9.9) / 12:.3g}"[:9] in " ".join(ahead["hard"])
    assert since["change"]["ahead"] == 0 and since["g"] <= 49 and "older prices are not corrected" in " ".join(since["hard"])
    assert all("change" not in rows[i] and not any("price scale" in t for t in rows[i]["hard"]) for i in ("HK:0012", "HK:0013", "HK:0014", "HK:0015"))
    for t in ahead["hard"] + since["hard"]:
        pro, plain = t.split("\u2063")
        assert not any(one_sided(pro, plain)), t
    # and the pages show no target, stop or chance for them: the card, the list, the brief; the card for selling says until when it holds
    out = subprocess.run([NODE, "-e", f"""const Q = require({json.dumps(str(ROOT / "site/quickgrade.js"))}), G = JSON.parse(require("fs").readFileSync({json.dumps(str(shop / "quick_grades.json"))})), S = G.history.markets.HK;
      console.log(JSON.stringify(["HK:0010", "HK:0011", "HK:0012"].map((i) => {{ const r = {{ ...G.rows[i], hard: [] }}; return !!Q.moveOf(S, {{ is_etf: false }}, r); }})));"""], capture_output=True, text=True, timeout=60)
    assert json.loads(out.stdout or "null") == [False, False, True], out.stderr[-500:]
    src = {f: (ROOT / "site" / f"{f}.js").read_text() for f in ("quicktrade", "quick", "brief", "sell", "livescore")}
    assert "if (row.change) return `<div" in src["quicktrade"] and "g.change ? `<td" in src["quick"] and "!row.change && window.QTUI" in src["brief"] and "if (scaled()) return;" in src["sell"] and "if (g.change) return" in src["livescore"]


def test_half_corrected_prices_are_found():
    """China Resources Land, December 30, 2026: the price source corrected six days for the rights issue, and left the older ones as they were."""
    raw = [26.68, 26.98, 27.66, 27.64, 26.96, 26.62, 26.42, 26.2, 26.18, 26.58, 26.88, 26.9, 26.78, 26.86]
    days = list(range(20800, 20800 + len(raw) + 1))
    P = lambda f: {"t": days, **{k: [round(p * (f if n >= 8 else 1), 4) for n, p in enumerate(raw)] + [26.76] for k in "ohlc"}, "v": [1] * len(days)}      # noqa: E731
    r = {"market": "HK", "is_etf": False}
    assert "the older ones are not" in CQ.half_corrected(P(.97554), r)[0] and CQ.half_corrected(P(1), r) == []
    whole = P(1)
    for k in "ohlc":
        whole[k] = [round(p * .97554, 4) for p in raw] + [26.76]                       # all of them corrected: as it should be
    assert CQ.half_corrected(whole, r) == []


def test_too_many_wrong_names_mean_that_the_program_is_wrong(shop, tmp_path):
    d = fresh(shop, tmp_path)
    G = json.loads((d / "quick_grades.json").read_text())
    for k in range(30, 34):
        G["rows"][f"US:S{k}"]["od"]["p1"] += .01
    (d / "quick_grades.json").write_text(json.dumps(G))
    assert call(d).returncode == 0
    now = json.loads((d / "quick_grades.json").read_text())
    assert now["check"]["held"] == ["US"] and {i[:2] for i in now["rows"]} == {"HK"} and len(now["rows"]) == 53


def test_bad_prices_are_found(shop, tmp_path):
    """a split nobody noted, a close outside the day's range, a price of the plan that isn't the last close, and a second source that says otherwise"""
    d = fresh(shop, tmp_path)

    def change(i, f):
        p = d / "prices" / f"{i.replace(':', '_')}.json"
        P = json.loads(p.read_text())
        f(P["d"])
        p.write_text(json.dumps(P))

    def split(x):
        for k in "ohlc":
            x[k][:-60] = [v * 4 for v in x[k][:-60]]
    change("US:S40", split)
    change("US:S41", lambda x: x["h"].__setitem__(-3, x["c"][-3] * .95))
    r = json.loads((d / "stocks" / "HK_0020.json").read_text())
    (d / "stocks" / "HK_0020.json").write_text(json.dumps({**r, "price": r["price"] * 1.05}))
    build(d)
    c = {i: json.loads((d / "prices" / f"{i.replace(':', '_')}.json").read_text())["d"]["c"] for i in ("US:S42", "US:S43", "US:S44", "HK:0021")}
    (d / "second_prices.json").write_text(json.dumps({"read_utc": "2026-12-22T21:40:00Z", "source": "Tencent", "rows": {
        "US:S42": [c["US:S42"][-1] * 1.03, "2026-12-22", 1, 1, 1, 1, "16:00"], "US:S43": [c["US:S43"][-1] * 1.0001, "2026-12-22", 1, 1, 1, 1, "16:00"],
        "US:S44": [99999, "2026-12-23", c["US:S44"][-1], 1, 1, 1, "10:00"], "HK:0021": [5, "2026-12-18", 5, 1, 1, 1, "16:08"]}}))         # the next day already: its close before counts; an old day: no comparison
    out, _ = CQ.closing(d)
    assert "like a split" in " ".join(out["wrong"].pop("US:S40")) and "outside the day's range" in " ".join(out["wrong"].pop("US:S41"))
    assert "is not the last close" in " ".join(out["wrong"].pop("HK:0020")) and "Tencent says" in " ".join(out["wrong"].pop("US:S42"))
    assert not {"US:S43", "US:S44", "HK:0021"} & set(out["wrong"]) and out["markets"]["US"]["second"] == 3 and out["markets"]["HK"]["second"] == 0


@pytest.mark.parametrize("market,date,hm", [("US", "2026-12-23", "11:00"), ("US", "2026-12-23", "16:20"), ("HK", "2026-12-23", "14:20"), ("US", "2026-12-23", "08:00")])
def test_both_programs_agree_during_the_day(shop, tmp_path, market, date, hm):
    live, n = tmp_path / "live", at(market, date, hm)
    (live / market).mkdir(parents=True)
    ids = [i for i in json.loads((shop / "quick_grades.json").read_text())["rows"] if i.startswith(market)]
    q = quotes(shop, market, date, hm, moves={i: .04 * ((k % 9) - 4) / 4 for k, i in enumerate(ids)}, session="regular" if hm != "16:20" else "post")
    q["q"] = {i: v for i, v in q["q"].items() if i.startswith(market) and i != ids[12]}                              # one name without a price
    if hm == "08:00":
        q["q"] = {}
    more = {ids[5]: [{"d": date, "t": "10:30", "k": "results", "u": "a"}], ids[6]: [{"d": date, "t": "23:00" if hm != "11:00" else "10:59", "k": "legal", "u": "b"}]}
    for f, x in (("quotes", q), ("news", news(n, more))):
        (live / market / f"{f}.json").write_text(json.dumps(x))
    subprocess.run([NODE, str(ROOT / "scripts" / "live_grades.js"), str(shop), str(live), market, str(n)], check=True, capture_output=True, cwd=ROOT)
    f = live / market / "grades.json"
    G, r = json.loads(f.read_text()), call(shop, live, market)
    res = json.loads(r.stdout.strip().splitlines()[-1])
    assert r.returncode == 0 and res["n_wrong"] == 0 and res["checked"] == G["n"]["live"] + G["n"]["wait"] >= len(ids) - 1, r.stdout + r.stderr
    done = json.loads(f.read_text())
    assert done.pop("check") == {"numbers": res["numbers"], "names": res["checked"], "wrong": 0} and done == G
    if hm != "11:00":
        return
    # a wrong number: this name shows the score of the last close, marked as not updated; with too many of them nothing is published
    shut = json.loads((shop / "quick_grades.json").read_text())["rows"][ids[3]]
    G["rows"][ids[3]]["ev"]["win"] += .02
    f.write_text(json.dumps(G))
    assert call(shop, live, market).returncode == 0
    bad = json.loads(f.read_text())["rows"][ids[3]]
    assert bad.pop("lv")["why"] == "check" and bad == shut
    for i in ids[20:24]:
        G["rows"][i]["f"]["atr"] *= 1.05
    f.write_text(json.dumps(G))
    assert call(shop, live, market).returncode == 3 and json.loads(f.read_text()) == G


def test_the_owner_hears_about_it():
    from scripts import live_keeper as LK
    now = datetime(2026, 12, 23, 23, 30, tzinfo=timezone.utc)
    q = {"markets": {"US": {"names": 585, "wrong": 1}, "HK": {"names": 560, "wrong": 40}}, "wrong": {"US:FISV": ["stop: 1, not 2"], "HK:0001": ["x"]}, "held": ["HK"]}
    said = LK.trouble(now, {}, {}, check=q)
    assert len(said) == 2 and "FISV" in said[0] and "1 of 585" in said[0] and "no quick-trade scores are shown" in said[1] and LK.trouble(now, {}, {}, check={}) == []


def test_the_jobs_run_the_check():
    sh, night, keeper = ((ROOT / p).read_text() for p in ("scripts/score_and_news.sh", ".github/workflows/nightly_build.yml", "scripts/live_keeper.py"))
    assert sh.index("quick_grades.js\"") < sh.index("check_quick.py\"") < sh.index("tomorrow.js\"")
    assert night.index("second_prices.py build/data") < night.index("score_and_news.sh build/data") and "scripts/check_quick.py scripts/check_tomorrow.py scripts/second_prices.py" in night
    assert "scripts/check_quick.py" in (ROOT / ".github" / "workflows" / "site.yml").read_text() and "/site_data/quick_grades.json" in keeper
    body = keeper[keeper.index("def score("):keeper.index("def hand_over(")]
    assert body.index("live_grades.js") < body.index("check_scores(") < body.index('"why": "check"')


def test_the_page_says_what_was_checked(tmp_path):
    code = """const L = require("./site/livescore.js"); const g = JSON.parse(process.argv[1]), out = [];
      for (const c of g) { L._set({ version: 4, market: {}, rows: {}, check: c }); out.push([L.checkText(["HK", "US"]), L.failed("US:FISV"), L.failed("HK:0001")]); } console.log(JSON.stringify(out));"""
    c = {"markets": {"US": {"numbers": 33345, "second": 585, "names": 585, "wrong": 0}, "HK": {"numbers": 31920, "second": 551, "names": 560, "wrong": 0}}, "wrong": {}, "held": []}
    r = subprocess.run([NODE, "-e", code, json.dumps([c, {**c, "wrong": {"US:FISV": ["stop: 1, not 2"]}, "held": ["HK"]}, None])], capture_output=True, text=True, cwd=ROOT)
    good, bad, none = json.loads(r.stdout)
    for x in good[0] + bad[0]:
        assert "65,265" in x and "1,136" in x
    assert "No differences" in good[0][0] and "Everything matched" in good[0][1] and good[1:] == [None, None]
    assert all("all of Hong Kong, FISV" in x for x in bad[0]) and bad[1] == ["stop: 1, not 2"] and bad[2]
    assert "second" in none[0][0] and none[1] is None and re.search("not been worked out a second time", none[0][1])


def test_a_wrong_choice_of_the_days_buys_is_found():
    """At most six Buys, those with the highest 12-month return; the check knows it when another one was taken, one was left out, or there are too many."""
    able = {f"US:N{k}": (True, k / 10) for k in range(9)} | {"US:LOW": (False, 5.0), "US:NEW": (True, None)}
    of = 10
    rows = {i: {"v": "Buy" if ok and mom is not None and mom >= .3 else "Watch", **({"pk": [int(mom is not None and mom >= .3), 1, of]} if ok else {})} for i, (ok, mom) in able.items()}
    assert CQ.chosen(rows, able, True) == {} == CQ.chosen(rows, able, False)
    swap = {**rows, "US:N8": {"v": "Watch", "pk": [0, 1, of]}, "US:N0": {"v": "Buy", "pk": [1, 9, of]}}
    assert set(CQ.chosen(swap, able, True)) == {"US:N8", "US:N0"} and CQ.chosen(swap, able, False) == {}         # during the day a Buy may keep its place
    assert set(CQ.chosen({**rows, "US:N8": {"v": "Watch", "pk": [0, 1, of]}}, able, False)) >= {"US:N8"}          # left out, and a place is free
    many = {**rows, "US:N2": {"v": "Buy", "pk": [1, 7, of]}}
    assert "US:N2" in CQ.chosen(many, able, False) and "US:N2" in CQ.chosen(many, able, True)
    assert "US:LOW" in CQ.chosen({**rows, "US:LOW": {"v": "Buy", "pk": [1, 1, of]}}, able, True)           # it doesn't even meet the other conditions
    assert "US:N5" in CQ.chosen({**rows, "US:N5": {"v": "Watch"}}, able, True)
