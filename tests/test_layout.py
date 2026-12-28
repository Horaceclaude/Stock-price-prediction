"""The layout of the site: which page and tab an address means, that every block of a share's page has its place on exactly one
tab, that all pages can be reached from the menus, that an old price is never shown as the current one, and that the text
colors can be read in light and in dark. No browser: site/pagecore.js runs in Node, the rest reads the source files."""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

SITE = Path(__file__).parent.parent / "site"
NODE = shutil.which("node")
needs_node = pytest.mark.skipif(NODE is None, reason="Node.js not installed")
PAGES = ["", "quick", "experts", "watch", "invest", "learn", "pro", "math", "method", "track"]
TABS = ["overview", "trade", "year", "news", "company", "score"]


def read(name):
    return (SITE / name).read_text(encoding="utf-8")


def core(expression):
    """The value of a JavaScript expression in which C is site/pagecore.js."""
    code = f"const C = require({json.dumps(str(SITE / 'pagecore.js'))}); console.log(JSON.stringify({expression}));"
    out = subprocess.run([NODE, "-e", code], check=True, capture_output=True, text=True, timeout=30)
    return json.loads(out.stdout)


# ---------------------------------------------------------------------- addresses
@needs_node
def test_old_and_new_addresses():
    got = core("""["#/stock/HK:0939", "#/stock/HK%3A0939", "#/stock/HK:0939/trade", "#/stock/HK:0939/Trade/", "#/stock/US:ADBE/nothing",
                   "#/quick", "", "#", "#/", "#/math/3", "#/nonsense", "#qt-card", "#/watch", "#/watchlist"].map(C.address)""")
    share = {"page": "stock", "id": "HK:0939", "tab": "overview"}
    assert got[0] == got[1] == share
    assert got[2] == got[3] == {**share, "tab": "trade"}
    assert got[4] == {"page": "stock", "id": "US:ADBE", "tab": "overview"}      # an unknown tab opens the first one
    assert got[5] == {"page": "quick"}
    assert got[6] == got[7] == got[8] == {"page": "home"}
    assert got[9] == {"page": "math", "arg": "3"}
    assert got[10] == {"page": "unknown", "text": "nonsense"}
    assert got[11] is None                                                      # a block of the page, not a page
    assert got[12] == got[13] == {"page": "watch"}


@needs_node
def test_every_tab_has_an_address_that_leads_back_to_it():
    got = core("C.TABS.map(([k]) => [k, C.address(C.stockHref('US:BRK.B', k))])")
    assert [k for k, _ in got] == TABS
    assert all(a == {"page": "stock", "id": "US:BRK.B", "tab": k} for k, a in got)


# ---------------------------------------------------------------------- nothing is lost: each block is on one tab
def tab_sources():
    """The part of app.js that draws each tab."""
    app = read("app.js")
    body = app[app.index("const DRAW = {"):]
    marks = [re.search(rf"\n    (?:async )?{t}\(el, me\) {{", body) for t in TABS]
    assert all(marks), "a tab has no function in DRAW"
    at = [m.start() for m in marks]
    assert at == sorted(at)
    end = body.index("\n  };", at[-1])
    return {t: body[a:b] for t, a, b in zip(TABS, at, at[1:] + [end])}


CARDS = {"key-numbers": ("app.js", "keyNumbers", "keyNumbers(r"), "st-card": ("invest.js", "shortTermCard", "I.shortTermCard(r)"),
         "lev-card": ("invest.js", "leverageCard", "I.leverageCard(r)")}


@needs_node
def test_every_block_is_drawn_on_the_tab_its_links_open():
    place, src = core("C.PLACE"), tab_sources()
    app = read("app.js")
    assert set(place.values()) == set(TABS)
    for block, tab in place.items():
        made = [t for t in TABS if re.search(rf'id="{block}"', src[t])]
        if block == "qt-card":                      # made with the page, because the header shows its score
            assert re.search(r'querySelector\("#panel-trade"\)\.innerHTML = `<div id="qt-card">', app) and tab == "trade"
        elif block in CARDS:                        # drawn by a function that is called on this tab, and on no other
            file, function, call = CARDS[block]
            body = read(file)[read(file).index(f"function {function}("):]
            assert f'id="{block}"' in body[:body.index("\n  }")], block
            assert [t for t in TABS if call in src[t]] == [tab], block
        else:
            assert made == [tab], f"{block}: expected only on {tab}, found on {made}"


def test_the_functions_of_the_old_long_page_are_still_called():
    src = tab_sources()
    for tab, names in {"overview": ["PCHART.render", "BRIEF.render", "SIMPLE.verdictCard", "PLAIN.summary"], "news": ["NEWS.render", "EXPERTS"]}.items():
        for n in names:
            assert n in src[tab], f"{n} is missing on the tab {tab}"


def test_trading_signals_brief_comes_right_after_the_chart():
    assert re.search(r'<div id="price-chart"></div>\s*<div id="signals-card"></div>', tab_sources()["overview"])


def test_news_card_is_the_first_block_of_the_news_tab():
    news = tab_sources()["news"]
    assert re.search(r'innerHTML = `\s*<div id="news-card"></div>', news)
    assert re.search(r'if \(window\.NEWS\) window\.NEWS\.render\(el\.querySelector\("#news-card"\), me\.r\)', news)


# ---------------------------------------------------------------------- menus
@needs_node
def test_all_pages_are_in_the_menus_of_the_phone_and_of_the_computer():
    html = read("index.html")
    top = html[html.index('<nav class="mainnav"'):html.index("</nav>", html.index('<nav class="mainnav"'))]
    sheet = html[html.index('id="more-sheet"'):html.index('<nav class="tabbar"')]
    bar = html[html.index('<nav class="tabbar"'):html.index("</nav>", html.index('<nav class="tabbar"'))]
    links = lambda t: set(re.findall(r'href="#/([a-z]*)"', t))
    assert links(top) == set(PAGES)
    assert links(sheet) | links(bar) == set(PAGES)
    assert core("['quick','experts','watch','invest','learn','pro','math','method','track'].map((p) => C.address('#/' + p).page)") == PAGES[1:]


def test_scripts_named_in_the_pages_exist():
    html, app = read("index.html"), read("app.js")
    first = re.findall(r'<script src="([^"]+)"', html)
    parts = app[app.index("const PARTS = {"):app.index("};", app.index("const PARTS = {"))]
    later = re.findall(r'"([\w./-]+\.js)"', parts)
    assert first and later
    assert [f for f in first + later if not (SITE / f).exists()] == []
    assert "school.js" in later and "school.js" not in first        # the lessons are read only on their own pages


def test_no_timer_runs_from_the_moment_a_script_is_read():
    """A timer at the top level of a script never ends: it would run on every page, and keep Node running in the tests."""
    for f in ("app.js", "quick.js", "watch.js", "pagecore.js", "experts.js", "invest.js"):
        assert not re.search(r"^(?:  )?setInterval\(", read(f), re.M), f


# ---------------------------------------------------------------------- the price in the header
R = '{ price: 100, price_date: "2026-12-22" }'
REGULAR = '{ name: "regular", date: "2026-12-23" }'


def quote(**kw):
    return json.dumps({"price": 104.0, "prev": 100.0, "change": 0.04, "date": "2026-12-23", "session": "regular", "at": "11:00 New York",
                       "readAt": "11:05 New York", "source": "Yahoo Finance", "stale": False, **kw})


@needs_node
def test_a_fresh_price_is_live_and_names_its_source():
    x = core(f"C.shown({R}, {quote()}, {{ open: true }}, 99, {REGULAR})")
    assert (x["price"], round(x["ch"], 9), x["kind"], x["source"], x["warn"]) == (104.0, 0.04, "live", "Yahoo Finance", None)


@needs_node
def test_an_old_price_is_never_called_current():
    x = core(f"C.shown({R}, {quote(stale=True)}, {{ open: true, stale: true }}, 99, {REGULAR})")
    assert x["kind"] == "last" and x["price"] == 104.0
    assert all("last good price" in t.lower() and "11:00 New York" in t for t in x["warn"])
    for h in ("{ open: true, missing: true }", "{ open: true, stale: true }", "{ open: true }"):      # the market trades, but there is no live price
        x = core(f"C.shown({R}, null, {h}, 99, {REGULAR})")
        assert x["kind"] == "last" and x["price"] == 100 and all("last good price" in t.lower() and "Dec 22, 2026" in t for t in x["warn"])


@needs_node
def test_outside_trading_hours_the_official_close_needs_no_warning():
    x = core(f"C.shown({R}, null, {{ open: false, missing: true }}, 80, {{ name: 'closed', date: '2026-12-23' }})")
    assert (x["price"], x["kind"], x["warn"]) == (100, "close", None) and x["ch"] == pytest.approx(0.25)
    assert core(f"C.shown({R}, null, {{ open: false }}, null, null)")["ch"] is None                 # no day before: no change is invented


@needs_node
def test_trades_before_and_after_hours_stand_beside_the_close():
    post = core(f"C.shown({R}, {quote(date='2026-12-22', session='post')}, {{ open: false }}, 80, null)")
    assert post["price"] == 100 and post["kind"] == "close" and post["extra"]["kind"] == "post"
    assert post["extra"]["price"] == 104.0 and post["extra"]["ch"] == pytest.approx(0.04)
    pre = core(f"C.shown({R}, {quote(session='pre')}, {{ open: false }}, 80, null)")
    assert pre["price"] == 100 and pre["extra"]["kind"] == "pre" and pre["extra"]["ch"] == pytest.approx(0.04)


@needs_node
def test_the_change_of_a_us_stock_starts_at_the_official_close():
    # JPM on Dec 24, 2026: official close 308.99 on Dec 23; the live source gave 308.855, its last 5-minute trade
    r = '{ price: 308.99, price_date: "2026-12-23", market: "%s" }'
    q = dict(price=311.93, reg=311.50, prev=308.855, date="2026-12-24", session="post")
    x = core(f"C.shown({r % 'US'}, {quote(**q)}, {{ open: false }}, 300, null)")
    assert x["ch"] == pytest.approx(311.50 / 308.99 - 1) and x["extra"]["ch"] == pytest.approx(311.93 / 311.50 - 1)
    assert core(f"C.shown({r % 'US'}, {quote(**{**q, 'session': 'regular'})}, {{ open: true }}, 300, null)")["ch"] == pytest.approx(311.93 / 308.99 - 1)
    assert core(f"C.rowPrice({{ m: 'US', p: 308.99, pd: '2026-12-23' }}, {quote(**q)}, {{ open: false }}, null)")["ch"] == pytest.approx(311.50 / 308.99 - 1)
    day = lambda ours, last, m="US", **kw: core(f"C.dayBefore({quote(**{**q, **kw})}, {ours}, '{last}', '{m}')")
    assert day(308.99, "2026-12-23") == 308.99
    assert day(308.99, "2026-12-22") == 308.855                      # our close is one trading day too old
    assert day(308.99, "2026-12-24", date="2026-12-28") == 308.99    # Christmas and the weekend lie between
    assert day(77.25, "2026-12-23") == 308.855                       # a split: too far apart to be the same close
    assert day(310.49, "2026-12-23") == 308.855                      # a dividend of 1.50
    assert day(308.99, "2026-12-23", "HK") == 308.855                # Hong Kong's source gives the official one itself


@needs_node
def test_the_lists_follow_the_same_rule():
    x = '{ p: 100, pd: "2026-12-22" }'
    assert core(f"C.rowPrice({x}, {quote()}, {{ open: true }}, {REGULAR})")["kind"] == "live"
    assert core(f"C.rowPrice({x}, {quote(stale=True)}, {{ open: true }}, {REGULAR})")["kind"] == "last"
    assert core(f"C.rowPrice({x}, {quote(date='2026-12-21')}, {{ open: true }}, {REGULAR})")["price"] == 100      # older than the close
    # after the full update: from official close to official close, like the stock's own page (TBT, Dec 24, 2026: 39.37 after 39.16; the live source says 39.25)
    tbt = quote(price=39.40, reg=39.37, prev=39.25, date="2026-12-24", session="post")
    for q in (tbt, quote(price=39.37, prev=39.25, date="2026-12-24")):
        assert core(f"C.rowPrice({{ m: 'US', p: 39.37, pc: 39.16, pd: '2026-12-24' }}, {q}, {{ open: false }}, null)")["ch"] == pytest.approx(39.37 / 39.16 - 1)
        assert core(f"C.rowPrice({{ m: 'US', p: 39.37, pd: '2026-12-24' }}, {q}, {{ open: false }}, null)")["ch"] == pytest.approx(39.37 / 39.25 - 1)
    warn = core("""[{ open: true, missing: true }, { open: true, stale: true, readAt: "10:20 Hong Kong" }, { open: true }, { open: false, missing: true }, null]
                   .map((h) => C.marketWarning(h, "2026-12-22"))""")
    assert all("Last good prices" in t and "Dec 22, 2026" in t for t in warn[0]) and all("10:20 Hong Kong" in t for t in warn[1])
    assert warn[2:] == [None, None, None]


# ---------------------------------------------------------------------- search and words
@needs_node
def test_search():
    index = '[{ id: "HK:0939", s: "0939", n: "CCB", mc: 5 }, { id: "HK:9399", s: "9399", n: "OTHER", mc: 1 }, { id: "US:AAPL", s: "AAPL", n: "APPLE INC.", mc: 9 }, { id: "HK:0700", s: "0700", n: "TENCENT", mc: 8 }]'
    ids = lambda f, t: core(f"C.{f}({index}, {json.dumps(t)}).map((x) => x.id)")
    for same in ("939", "0939", "00939", "HK:0939", "0939.HK", " 0939 "):
        assert ids("search", same)[0] == "HK:0939", same
    assert ids("search", "apple") == ids("search", "aapl") == ["US:AAPL"]
    assert ids("search", "zzzz") == ids("search", "") == []
    assert ids("near", "AAPK") == ["US:AAPL"] and "HK:0700" in ids("near", "tencent holdings")


@needs_node
def test_time_is_never_given_in_long_minutes():
    got = core("[0, 5, 59, 60, 576, 2159, 4320].map((m) => C.ago(0, m * 60000))")
    assert got == ["just now", "5 min ago", "59 min ago", "1 hour ago", "10 hours ago", "2 days ago", "3 days ago"]


# ---------------------------------------------------------------------- colors
def palettes():
    css = read("style.css")
    grab = lambda head: dict(re.findall(r"(--[\w-]+):\s*([^;]+);", css[css.index(head):css.index("\n}", css.index(head))]))
    return grab(":root {"), grab(':root[data-theme="dark"] {')


def contrast(a, b):
    def light(c):
        v = [int(c[i:i + 2], 16) / 255 for i in (1, 3, 5)]
        v = [x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in v]
        return 0.2126 * v[0] + 0.7152 * v[1] + 0.0722 * v[2]
    x, y = sorted((light(a), light(b)), reverse=True)
    return (x + 0.05) / (y + 0.05)


def test_dark_sets_every_color_again():
    """All but the four colors of the ratings' circles and edges: they are the same in both, and no text may use them."""
    light, dark = palettes()
    same = {"--good", "--warning", "--serious", "--critical"}
    assert set(light) - set(dark) == same and set(dark) <= set(light) and len(dark) > 30
    for f in SITE.glob("*.css"):
        assert not re.search(r"(?<![\w-])color:\s*var\(--(good|warning|serious|critical)\)", f.read_text(encoding="utf-8")), f.name


@pytest.mark.parametrize("text,ground", [
    ("text-primary", "surface-0"), ("text-primary", "surface-1"), ("text-secondary", "surface-0"), ("text-secondary", "surface-1"),
    ("accent", "surface-1"), ("accent", "surface-0"), ("on-accent", "accent"), ("on-brand", "brand"), ("good-text", "surface-1"), ("bad-text", "surface-1"),
    ("warn-text", "warn-bg"), ("warn-text", "surface-1"), ("star", "surface-1"), ("text-primary", "tint"), ("text-primary", "row-on"),
    ("pill-na-ink", "pill-na"), ("pill-price-ink", "pill-price"), ("pill-total-ink", "pill-total"), ("pill-value-ink", "pill-value")])
def test_text_can_be_read(text, ground):
    for name, p in zip(("light", "dark"), palettes()):
        c = contrast(p["--" + text].strip(), p["--" + ground].strip())
        assert c >= 4.5, f"{name}: {text} on {ground} has {c:.2f}:1, at least 4.5:1 is needed"


def test_a_buy_below_its_stop_after_hours_is_named():
    """KKR, Dec 24, 2026: a Watch with the stop at 89.89 whose last trade after the closing was at 89.06."""
    g = "{ label: '%s', plan: { stop: 89.89 } }"
    at = lambda q, label="Watch", day="2026-12-24": core(f"C.belowStop({q}, {g % label}, '{day}')")  # noqa: E731
    low = quote(price=89.06, reg=94.18, date="2026-12-24", session="post")
    assert at(low) is True and at(low, "Buy") is True and at(low, "Avoid") is False and at("null") is False
    assert at(quote(price=90.0, date="2026-12-24", session="post")) is False and at(quote(price=89.06, date="2026-12-24")) is False       # above it; in trading hours the score uses that price itself
    assert at(quote(price=89.06, date="2026-12-24", session="pre")) is False and at(quote(price=89.06, date="2026-12-28", session="pre")) is True
    assert core(f"C.belowStop({low}, {{ label: 'Buy', plan: {{ s: 89.89 }} }}, '2026-12-24')") is True                                   # the short names of the list


def test_the_page_says_half_day_closing_times_and_the_plain_value_gap():
    app, simple = read("app.js"), read("simple.js")
    assert 'window.CALENDAR.half(r.price_date, r.market)) ? (hk ? "12:08–12:10" : "13:00")' in app
    assert "r.price / fv.value - 1" in simple and "our estimate of what a share is worth" in simple and "compared with the typical gap in this market" not in simple
