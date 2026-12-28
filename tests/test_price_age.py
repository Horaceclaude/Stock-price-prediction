"""How old a price is, and what the page says about it (site/live.js, pagecore.js, livescore.js): a price from the middle of the day is
never called the closing price, an old one has its day and its time, and an open page notices by itself that nothing new comes in."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

SITE = Path(__file__).resolve().parents[1] / "site"
NODE = shutil.which("node")
pytestmark = pytest.mark.skipif(not NODE, reason="Node.js not installed")


def js(body, tz="Asia/Hong_Kong"):
    """The value that `body` (JavaScript, with return) gives; V = site/live.js, C = site/pagecore.js."""
    code = f"""global.window = {{}}; global.document = undefined;
      const V = require({json.dumps(str(SITE / 'live.js'))}), C = require({json.dumps(str(SITE / 'pagecore.js'))}), W = window.LIVE;
      const sec = (s) => Date.parse(s) / 1000, at = (s) => new Date(s);
      (async () => {{ {body} }})().then((x) => {{ console.log(JSON.stringify(x)); process.exit(0); }});"""
    out = subprocess.run([NODE, "-e", code], check=True, capture_output=True, text=True, timeout=60, env={"TZ": tz, "PATH": "/usr/bin:/bin"})
    return json.loads(out.stdout.strip().splitlines()[-1])


# market, last reading, now -> is it only the last good price? (UTC; New York is 5 hours behind, Hong Kong 8 ahead)
CASES = [
    ("US", "2026-12-23T20:00:20Z", "2026-12-23T20:20:00Z", False),       # 15:00 New York, 20 minutes ago
    ("US", "2026-12-23T20:00:20Z", "2026-12-23T20:21:00Z", True),
    ("US", "2026-12-23T20:00:20Z", "2026-12-23T21:01:00Z", True),        # just after the close: still old, not "the closing price"
    ("US", "2026-12-23T20:00:20Z", "2026-12-24T09:30:00Z", True),        # and the next morning
    ("US", "2026-12-23T20:55:20Z", "2026-12-23T21:10:00Z", False),       # 15:55: the readings after the close are still on their way
    ("US", "2026-12-23T20:55:20Z", "2026-12-23T21:16:00Z", True),        # they never came
    ("US", "2026-12-23T21:00:20Z", "2026-12-24T14:45:00Z", False),       # read after the close: that is the closing price, also the next morning
    ("US", "2026-12-23T21:00:20Z", "2026-12-24T14:55:00Z", True),        # until 20 minutes of the next day have passed without a reading
    ("US", "2026-12-24T17:30:00Z", "2026-12-24T18:20:00Z", True),        # half day, closed at 13:00
    ("US", "2026-12-24T18:00:20Z", "2026-12-28T14:00:00Z", False),       # over Christmas and the weekend
    ("HK", "2026-12-23T02:40:20Z", "2026-12-23T04:05:00Z", True),        # 10:40, now lunch
    ("HK", "2026-12-23T04:15:20Z", "2026-12-23T04:55:00Z", False),       # 12:15: has the morning's last price (15 minutes late)
    ("HK", "2026-12-23T04:05:20Z", "2026-12-23T04:20:00Z", False),
    ("HK", "2026-12-23T04:05:20Z", "2026-12-23T04:35:00Z", True),
    ("HK", "2026-12-23T04:20:20Z", "2026-12-23T05:15:00Z", False),       # the afternoon's first prices come about 13:15
    ("HK", "2026-12-23T08:20:20Z", "2026-12-23T08:35:00Z", False),       # 16:20: the closing auction is not in it yet
    ("HK", "2026-12-23T08:20:20Z", "2026-12-23T08:45:00Z", True),
    ("HK", "2026-12-23T08:25:20Z", "2026-12-23T12:00:00Z", False),
    ("HK", "2026-12-24T03:00:20Z", "2026-12-24T05:00:00Z", True),        # half day, closed at 12:10
    ("HK", "2026-12-24T04:30:20Z", "2026-12-28T01:40:00Z", False),
    ("US", "2026-10-30T20:01:00Z", "2026-11-02T14:00:00Z", False),       # New York's clocks went back on November 1
    ("US", "2026-10-30T19:30:00Z", "2026-11-02T14:00:00Z", True),
]


def test_a_price_from_the_middle_of_the_day_is_not_the_closing_price():
    got = js(f"return {json.dumps(CASES)}.map(([m, r, n]) => V.isOld(m, sec(r), at(n)))")
    assert [(*c[:3], g) for c, g in zip(CASES, got)] == [tuple(c) for c in CASES]


def test_a_time_that_is_not_from_today_has_its_day():
    got = js("""return [["HK", "2026-12-24T02:40:00Z", "2026-12-24T03:05:00Z"], ["HK", "2026-12-24T02:40:00Z", "2026-12-28T03:05:00Z"], ["US", "2026-12-23T20:00:00Z", "2026-12-24T03:05:00Z"],
                       ["US", "2026-12-23T20:00:00Z", "2026-12-24T06:05:00Z"]].map(([m, t, n]) => V.when(sec(t), m, at(n)))""")
    assert got == ["10:40 HKT", "Thu Dec 24, 10:40 HKT", "15:00 New York time", "Wed Dec 23, 15:00 New York time"]


def shown(q, now, open_="{ open: true }", ses="regular", date="2026-12-24"):
    return js(f"""const now = {json.dumps(now)}, q = Object.assign({{ price: 104, prev: 100, change: .04, session: "regular", source: "Yahoo Finance" }}, {json.dumps(q)});
        return C.shown({{ price: 100, price_date: "2026-12-23" }}, q, {open_}, 99, {{ name: "{ses}", date: "{date}" }}, Date.parse(now))""")


def test_a_live_price_that_is_late_says_how_old_it_is():
    q = {"date": "2026-12-24", "at": "10:40 HKT", "time": 1798080000, "readAt": "10:55 HKT", "stale": False}                 # Dec 24, 02:40 UTC
    x = shown(q, "2026-12-24T03:05:30Z")
    assert x["kind"] == "live" and x["at"] == "25 minutes old (10:40 HKT)" and x["clock"] == "10:40 HKT" and x["warn"] is None
    assert shown(q, "2026-12-24T02:49:00Z")["at"] == "10:40 HKT"
    assert shown({**q, "at": "21:40 New York time"}, "2026-12-24T03:05:00Z")["at"] == "25 minutes old (21:40 New York time)"
    assert shown(q, "2026-12-24T05:35:00Z")["at"] == "3 hours old (10:40 HKT)"
    assert shown(q, "2026-12-24T05:35:00Z", ses="lunch")["at"] == "10:40 HKT"


def test_the_old_price_warning_names_the_day_once():
    q = {"date": "2026-12-24", "at": "Thu Dec 24, 10:40 HKT", "time": 1798080000, "readAt": "Thu Dec 24, 10:55 HKT", "stale": True}
    x = shown(q, "2026-12-28T00:05:00Z", "{ open: false }", "before", "2026-12-28")
    assert x["kind"] == "last" and x["at"] == "Thu Dec 24, 10:40 HKT"
    for t in x["warn"]:
        assert t.count("Thu Dec 24") == 1 and "10:40 HKT" in t and "since 10:55 HKT" in t


def test_the_front_page_warns_after_the_close_too_until_the_official_close_is_there():
    got = js("""const h = { open: false, stale: true, readAt: "Wed Dec 23, 11:00 New York time", ended: "2026-12-23" };
        return [C.marketWarning(h, "2026-12-22"), C.marketWarning(h, "2026-12-23"), C.marketWarning({ ...h, stale: false }, "2026-12-22"), C.marketWarning({ open: false, missing: true, stale: false }, "2026-12-22")]""")
    assert all("Wed Dec 23, 11:00 New York time" in t for t in got[0]) and got[1:] == [None, None, None]


def test_closed_today_is_said_only_when_the_job_has_seen_it_today():
    got = js("""const line = (st, now) => V.marketLine("HK", st, at(now)), no = { no_trading_today: true, updated: "2026-12-23T03:00:00Z" };
        return [line(no, "2026-12-23T03:05:00Z"), line(no, "2026-12-24T01:00:00Z"), line({ no_trading_today: true }, "2026-12-23T03:05:00Z"), line({ ...no, no_trading_today: false }, "2026-12-23T03:05:00Z"),
        line({ ...no, ok: 0, failed: 561 }, "2026-12-23T03:05:00Z")]""")
    assert "no trading today" in got[0] and not any("no trading today" in x for x in got[1:]) and "opens today" in got[1]


# the page's own clock: fetch() is counted, the time is moved by hand
PAGE = """
  const files = {}, asked = []; let clock = Date.parse("2026-12-23T15:00:40Z");
  Date.now = () => clock;
  const D = Date; global.Date = class extends D { constructor(...a) { super(...(a.length ? a : [clock])); } static now() { return clock; } };
  global.location = { hostname: "x.github.io", pathname: "/r/" };
  const row = (read) => [104, 100, read - 20, 104, "regular", 101, 105, 100, 9, read];
  files["US/quotes.json"] = { generated: "2026-12-23T15:00:20Z", q: { "US:A": row(sec("2026-12-23T15:00:20Z")) } };
  files["status.json"] = { generated: "2026-12-23T15:00:20Z", markets: { US: { updated: "2026-12-23T15:00:20Z", next: "2026-12-23T15:05:20Z" } } };
  global.fetch = async (u) => { asked.push(u); const f = files[u.split("/live/")[1]]; return { ok: !!f, status: f ? 200 : 404, json: async () => f, text: async () => "", headers: { get: () => null } }; };
"""


def test_the_page_judges_its_prices_again_by_the_clock_without_asking_for_anything():
    got = js(PAGE + """
      let beats = 0; const seen = [], judge = async () => { beats++; const h = await W.health("US", undefined, "kept"), q = await W.quote({ id: "US:A", market: "US", price_date: "2026-12-22" }, "kept"); seen.push([h.stale, q.stale]); };
      await judge(); const n = asked.length; beats = 0;
      const stop = W.beat(judge);
      for (let k = 0; k < 24; k++) { clock += 60000; W._beat(); W._beat(); await new Promise((r) => setTimeout(r, 5)); }
      const during = beats; stop(); clock += 60000; W._beat();
      return { during, after: beats, asked: asked.length - n, seen };""")
    assert got["during"] == got["after"] == 24 and got["asked"] == 0                # once a minute, and never a request
    assert got["seen"][0] == [False, False] and got["seen"][15] == [False, False] and got["seen"][24] == [True, True]


def test_the_closing_price_names_its_source_only_when_it_is_known():
    """In the evening Hong Kong's pages named no source: the file has it now, an older file gets it from the last live price when that is the same price."""
    close = lambda src, q="null": js(f"""return C.shown({{ price: 100, price_date: "2026-12-24", price_source: {json.dumps(src)}, market: "US" }}, {q}, {{ open: false }}, 99, null)""")      # noqa: E731
    assert close("Yahoo Finance")["source"] == "Yahoo Finance" and close(None)["source"] == ""
    late = """{ price: 101, prev: 99, change: .02, date: "2026-12-24", session: "post", at: "17:00", readAt: "17:05", source: "Tencent" }"""
    x = close("Yahoo Finance", late)
    assert x["kind"] == "close" and x["source"] == "Yahoo Finance" and x["extra"]["source"] == "Tencent"            # two prices, each with its own source
    got = js(PAGE + """
      const t = sec("2026-12-24T04:08:10Z"), hk = (p, ses, src) => [p, 10.35, t, p, ses, 10.4, 10.5, 10.3, 9, t + 900].concat(src === undefined ? [] : [src]);
      files["HK/quotes.json"] = { generated: "2026-12-24T04:25:00Z", q: { "HK:1": hk(10.45, "regular"), "HK:2": hk(10.45, "regular", 1), "HK:3": hk(10.4, "regular") } };
      const ask = (id, day) => W.closeSource({ id, market: "HK", price: 10.449999809265137, price_date: day || "2026-12-24" });
      return [await ask("HK:1"), await ask("HK:2"), await ask("HK:3"), await ask("HK:4"), await ask("HK:1", "2026-12-23")];""")
    assert got == ["Yahoo Finance", "Tencent", "", "", ""]                                   # another price, no row, another day: not known


def test_health_after_the_close_and_on_a_day_without_trading():
    got = js(PAGE + """
      const out = [];
      out.push(await W.health("US", at("2026-12-23T15:10:00Z"), "kept"), await W.health("US", at("2026-12-23T22:10:00Z"), "kept"), await W.health("US", at("2026-12-26T12:00:00Z"), "kept"));
      files["status.json"].markets.US.no_trading_today = true; files["US/quotes.json"].q = {};
      out.push(await W.health("US", at("2026-12-23T17:10:00Z"), "kept"));
      return out;""")
    a, b, c, d = got
    assert a["open"] and not a["stale"] and a["readAt"].startswith("10:00 New York time") and a["ended"] == "2026-12-22"
    assert not b["open"] and b["stale"] and b["ended"] == "2026-12-23" and c["stale"] and c["ended"] == "2026-12-24" and c["readAt"].startswith("Wed Dec 23, 10:00 New York time")
    assert not d["open"] and not d["stale"]                                         # nobody trades: no price is missing, so there is no warning
