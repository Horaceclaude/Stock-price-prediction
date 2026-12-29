"""The front page, the search, the watchlist and the reading pages: other names find a company (Google, 騰訊), a code that is not covered
leads to the company's other listing, lists warn about what nobody trades, the numbers on a phone keep their names, the guide says an honest
reading time, and the track record opens with what its figures say. No browser: Node runs the parts that need none, the rest reads the files."""
import importlib.util
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).parent.parent
SITE = ROOT / "site"
NODE = shutil.which("node")
needs_node = pytest.mark.skipif(NODE is None, reason="Node.js not installed")
INDEX = [dict(s, m=s["id"][:2], t=s.get("t", "S"), s=s["id"][3:]) for s in [
    {"id": "HK:4335", "n": "INTEL-T", "s1": 7e-5}, {"id": "US:INTC", "n": "INTEL CORP", "s1": .03}, {"id": "HK:0241", "n": "ALI HEALTH-500", "s1": .03},
    {"id": "HK:0939", "n": "CCB", "s1": .01}, {"id": "HK:3988", "n": "BANK OF CHINA", "s1": .01}, {"id": "HK:0700", "n": "TENCENT", "s1": .02}, {"id": "HK:1698", "n": "TME-SW", "s1": .02},
    {"id": "US:GOOGL", "n": "Alphabet Inc.", "s1": .02}, {"id": "US:META", "n": "Meta Platforms, Inc.", "s1": .02}, {"id": "US:MCD", "n": "MCDONALDS CORP", "s1": .01},
    {"id": "US:BABA", "n": "Alibaba Group Holding Ltd", "s1": .02}, {"id": "US:T", "n": "AT&T INC.", "s1": .01}, {"id": "US:JPM", "n": "JPMORGAN CHASE & CO", "s1": .01},
    {"id": "HK:9888", "n": "BIDU-W", "s1": .02}, {"id": "US:SPY", "n": "SPDR S&P 500 ETF Trust", "t": "ETF", "s1": .01}]]
CHINESE = {"HK:0700": "騰訊控股", "HK:0939": "建設銀行", "HK:3988": "中國銀行", "HK:4335": "英特爾－Ｔ", "HK:1698": "騰訊音樂－ＳＷ", "HK:9888": "百度集團－ＳＷ"}


def names():
    spec = importlib.util.spec_from_file_location("search_names", ROOT / "scripts" / "search_names.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m, m.build(INDEX, CHINESE)


def core(expression, **data):
    """The value of a JavaScript expression; C is site/pagecore.js, every name in data a constant."""
    code = f"const C = require({json.dumps(str(SITE / 'pagecore.js'))}); " + "".join(f"const {k} = {json.dumps(v)}; " for k, v in data.items())
    out = subprocess.run([NODE, "-e", code + f"console.log(JSON.stringify({expression}));"], check=True, capture_output=True, text=True, timeout=30)
    return json.loads(out.stdout)


# ---------------------------------------------------------------------- search
@needs_node
def test_the_names_people_use_find_the_company():
    _, nm = names()
    want = {"google": "US:GOOGL", "Google Inc": "US:GOOGL", "facebook": "US:META", "mcdonald's": "US:MCD", "McDonald’s": "US:MCD", "0700 tencent": "HK:0700", "tencent 0700": "HK:0700",
            "騰訊": "HK:0700", "腾讯": "HK:0700", "腾讯控股有限公司": "HK:0700", "wechat": "HK:0700", "China Construction Bank": "HK:0939", "construction bank china": "HK:0939", "建行": "HK:0939",
            "中国建设银行": "HK:0939", "bank china": "HK:3988", "jp morgan": "US:JPM", "J.P. Morgan": "US:JPM", "at&t": "US:T", "att": "US:T", "alibaba": "US:BABA", "阿里巴巴": "US:BABA",
            "百度": "HK:9888", "700": "HK:0700", "HK:0700": "HK:0700", "0700.HK": "HK:0700", "07": "HK:0700", "s&p 500": "US:SPY", "tencent share price": "HK:0700", "intel": "US:INTC"}
    got = core("Object.fromEntries(Q.map((q) => [q, (C.search(I, q, 12, N)[0] || {}).id]))", I=INDEX, N=nm, Q=list(want))
    assert got == want
    assert core("[C.search(I, 'zzzz', 12, N), C.search(I, ' ', 12, N), C.search(I, '...', 12, N)]", I=INDEX, N=nm) == [[], [], []]
    # the names have not arrived yet: codes and official names still work
    assert core("['tencent', '0700', 'AT&T', 'google'].map((q) => (C.search(I, q)[0] || {}).id)", I=INDEX) == ["HK:0700", "HK:0700", "US:T", None]


@needs_node
def test_a_code_that_is_not_covered_leads_to_the_other_listing_of_the_company():
    _, nm = names()
    assert nm["same"] == {"9988": "US:BABA", "BIDU": "HK:9888", "TME": "HK:1698"}                    # only pairs of which exactly one is covered
    got = core("['9988', '9988.HK', 'HK:9988', 'bidu', '0700', 'BABA', '1234'].map((q) => { const t = C.twin(I, q, N); return t && [t.code, t.row.id]; })", I=INDEX, N=nm)
    assert got == [["9988", "US:BABA"]] * 3 + [["BIDU", "HK:9888"], None, None, None]
    assert core("C.twin(I, '9988', null)", I=INDEX) is None


def test_the_other_names_stay_small_and_never_repeat_the_official_one():
    m, nm = names()
    assert m.bare("腾讯(?!音乐|网\\b)") == "腾讯" and m.bare("(?<![化加])工行") == "工行" and m.bare("Procter & Gamble") == "Procter & Gamble"
    for sid, text in nm["n"].items():
        official = m.key(next(x["n"] for x in INDEX if x["id"] == sid))
        for x in text.split(";"):
            assert x.strip() and "(" not in x and "\\" not in x
            assert m.key(x) != official
    assert len(nm["t"]) == len(nm["s"]) and "騰" in nm["t"]
    # every line of the news collector's list gives readable names
    assert not [x for v in m.NN.read_names().values() for x in v[1] if not m.bare(x)]


def test_every_build_of_the_website_makes_the_names():
    assert "search_names.py" in (ROOT / "scripts" / "score_and_news.sh").read_text(encoding="utf-8")
    for f in ("site.yml", "nightly_build.yml"):
        assert "scripts/search_names.py" in (ROOT / ".github" / "workflows" / f).read_text(encoding="utf-8"), f
    app = (SITE / "app.js").read_text(encoding="utf-8")
    assert "names.json" not in (SITE / "index.html").read_text(encoding="utf-8") and app.count("loadNames()") >= 2      # asked for by the search, not with the page


# ---------------------------------------------------------------------- lists
@needs_node
def test_what_nobody_trades_is_marked_and_a_calm_fund_is_not():
    rows = [{"t": "S", "s1": 3e-5}, {"t": "ETF", "s1": 1.4e-4}, {"t": "S", "s1": .02}, {"t": "S", "s1": .02, "td": 0}, {"t": "S", "s1": .02, "td": 29}, {"t": "S", "s1": .02, "td": 30},
            {"t": "S", "s1": 3e-5, "td": 60}, {"t": "S", "s1": None}]
    assert core("R.map(C.thin)", R=rows) == [True, False, False, True, True, False, False, False]


@needs_node
def test_an_old_price_is_never_shown_as_the_price_of_the_last_close():
    """MicroPort stood on the page with "Closing price, Mon, Dec 28, 2026"; its last trade was on August 31."""
    import numpy as np
    import pandas as pd
    from engine.pipeline.analyze import idle_days
    day = lambda v, h=None: {"t": list(range(20800, 20800 + len(v))), "v": v, "l": [6] * len(v), "h": h or [7 if x else 6 for x in v]}      # noqa: E731
    X = {"on": day([5, 0, 9]), "one": day([5, 9, 0]), "three": day([5, 0, 0, 0]), "gap": day([5, None, 0, 0]), "none": day([0, 0, 0]), "range": day([5, 0], [7, 7]), "late": day([5, None])}
    got = {k: core("C.idle(D)", D=d) for k, d in X.items()}
    assert got == {"on": None, "one": [1, "2026-12-14"], "three": [3, "2026-12-13"], "gap": [2, None], "none": None, "range": None, "late": None}
    for k, d in X.items():                                                                # the engine says the same as the page
        px = pd.DataFrame({"volume": [np.nan if x is None else x for x in d["v"]], "high": d["h"], "low": d["l"]}, index=pd.to_datetime(d["t"], unit="D"))
        assert idle_days(px) == got[k], k
    pro, plain = core("C.idleWarn(X)", X=[82, "2026-08-31"])
    assert pro == "Last trade: Aug 31, 2026. No trade in the 82 trading days since: this is an old price, not a current one."
    assert plain == "The last trade was on Aug 31, 2026. Nobody has traded it in the 82 trading days since then, so this is an old price, not the price now."
    about = core("C.idleAbout(X, 'Mon, Dec 28, 2026', 'HKD 6.075')", X=[82, "2026-08-31"])                        # a halted share had no closing auction
    assert about[1] == "HKD 6.075 is the last price our source gives. Nobody traded it on Mon, Dec 28, 2026, so that day had no real closing price. The last trade was on Aug 31, 2026." and "auction" in about[0]
    assert "at least 212 trading days" in core("C.idleWarn(X)", X=[212, None])[1] and core("C.lastTrade(X)", X=[1, "2026-12-14"]) == "last trade Dec 14, 2026"


def test_days_with_trades_are_counted():
    import numpy as np
    import pandas as pd
    from engine.pipeline.analyze import traded_days
    v = np.zeros(300)
    assert traded_days(pd.DataFrame({"volume": v})) is None                            # no volumes at all: unknown, not zero
    v[100] = 5
    assert traded_days(pd.DataFrame({"volume": v})) == 0
    v[-10:] = 7
    v[-3] = np.nan
    assert traded_days(pd.DataFrame({"volume": v})) == 9
    assert '"td": r.get("traded_60")' in (ROOT / "engine" / "run.py").read_text(encoding="utf-8")


def test_the_extra_numbers_of_a_row_are_hidden_on_a_phone_and_named_when_shown():
    css = (SITE / "style.css").read_text(encoding="utf-8")
    # ".rows td.num" shows every number; the rule that hides four of them must be as strong and come later
    show, hide = css.index(".rows td, .rows td.num"), css.index(".rows td.r-x { display: none; }")
    assert show < hide < css.index(".rows.more td.r-x { display: flex;")
    assert re.search(r"\.rows\.more td\.r-x \.ml \{ display: inline;", css)
    app = (SITE / "app.js").read_text(encoding="utf-8")
    assert app.count("${moreButton()}") == 2                                         # the front page and the Watchlist


def test_the_watchlist_says_when_prices_are_old():
    assert 'id="live-strip"' in (SITE / "watch.js").read_text(encoding="utf-8")


# ---------------------------------------------------------------------- addresses and times
@needs_node
def test_addresses_that_are_no_page():
    got = core("['#/watchlist', '#/news', '#/stock/', '#/stock/%20', '#/constructor'].map(C.address)")
    assert [x["page"] for x in got] == ["watch", "unknown", "unknown", "unknown", "unknown"]



# ---------------------------------------------------------------------- the reading pages
GUIDE = """
global.window = global; global.addEventListener = () => {};
const el = () => ({ style: {}, dataset: {}, classList: { add() {} }, setAttribute() {}, addEventListener() {}, appendChild() {}, querySelector: () => null, querySelectorAll: () => [] });
global.document = { ...el(), createElement: el, body: el(), getElementById: () => null };
global.L = require(S + "/lang.js"); for (const f of ["metrics", "words", "plain", "simple"]) require(S + "/" + f + ".js");
console.log(JSON.stringify({ html: PLAIN.guide(SIMPLE.proGuide()), minutes: PLAIN.MINUTES }));"""


def one_wording(html, drop):
    """The text of a page without the parts of the other wording."""
    while True:
        m = re.search(rf'<(span|p|li|div|tr)\b[^>]*class="(?:[^"]* )?{drop}(?: [^"]*)?"[^>]*>', html)
        if not m:
            return re.sub(r"\s+", " ", re.sub(r"&\w+;", " ", re.sub(r"<[^>]+>", " ", html)))
        depth, end = 1, m.end()
        for t in re.finditer(rf"<(/?){m[1]}\b[^>]*>", html[m.end():]):
            depth += -1 if t[1] else 1
            if not depth:
                end = m.end() + t.end()
                break
        assert not depth
        html = html[:m.start()] + html[end:]


@needs_node
def test_the_guide_says_how_long_it_takes_and_explains_the_tabs():
    out = subprocess.run([NODE, "-e", f"const S = {json.dumps(str(SITE))};" + GUIDE], check=True, capture_output=True, text=True, timeout=30)
    d = json.loads(out.stdout)
    count = lambda t: len([w for w in t.split() if re.search(r"\w", w)])
    plain = one_wording(d["html"], "lp")
    guide, glossary = plain[:plain.rindex("Glossary: every word")], plain[plain.rindex("Glossary: every word"):]
    assert abs(count(guide) / 200 - d["minutes"]["guide"]) <= 1 and abs(count(glossary) / 200 - d["minutes"]["glossary"]) <= 1, (count(guide), count(glossary), d["minutes"])
    assert f"about {d['minutes']['guide']} minutes" in plain
    assert "10 minutes" not in (SITE / "app.js").read_text(encoding="utf-8")
    for text in (plain, one_wording(d["html"], "ln")):
        part = text[text.index("tab by tab"):]
        part = part[:part.index("A share is")]                                       # near the start: before the first lesson
        for name in ("Overview", "Trade", "1 year", "News", "Company", "Score", "Watchlist", "Trading Signals Brief"):
            assert name in part, name


def verdict(us, hk):
    app = (SITE / "app.js").read_text(encoding="utf-8")
    body = app[app.index("  function verdict(us, hk) {"):app.index("  // ------------------------------------------------------------------ method & track pages")]
    code = f"""const L = require({json.dumps(str(SITE / 'lang.js'))}), isNum = (x) => typeof x === "number" && isFinite(x), num = (x, d) => x.toFixed(d), pct = (x, d) => (x * 100).toFixed(d) + "%";
      {body} console.log(JSON.stringify(verdict({json.dumps(us)}, {json.dumps(hk)})));"""
    return json.loads(subprocess.run([NODE, "-e", code], check=True, capture_output=True, text=True, timeout=30).stdout)


def market(r2, p, fail, passed, selected=("accruals",)):
    return {"status": "ok", "selected": list(selected), "evaluation": {"r2_oos": r2, "diebold_mariano": {"pvalue": p}, "band_80": {"fail_rate": fail, "pass": passed}}}


@needs_node
def test_the_track_record_opens_with_what_the_figures_say():
    first = lambda html: one_wording(html, "lp").split("How we know this")[0].strip()
    now = first(verdict(market(.0008, .481, .2109, False), market(-.0058, 3.6e-5, .1772, False, ())))
    assert re.sub(r" (?=[.,])", "", now) == ('No. At picking which shares would do best over a year, the forecasts were no better than a simple guess in the US and worse than a simple guess '
                                              'in Hong Kong. The ranges called "80% likely" were nearly right: the price ended inside them 79% of the time in the US and 82% in Hong Kong.')
    good = first(verdict(market(.02, .001, .2, True), market(.01, .01, .21, True)))
    assert good.startswith("Yes.") and "reliably better than a simple guess in the US and Hong Kong" in good
    part = first(verdict(market(.02, .001, .2, True), market(.01, .3, .35, False)))
    assert part.startswith("Only in part.") and "not right" in part
    assert verdict(None, {"status": "no data"}) == ""


def test_a_typing_slip_still_finds_the_company():
    ix = [{"id": "US:NVDA", "s": "NVDA", "n": "NVIDIA CORP", "m": "US", "mc": 3e12}, {"id": "HK:0700", "s": "0700", "n": "TENCENT", "m": "HK", "mc": 5e12}, {"id": "US:MSFT", "s": "MSFT", "n": "MICROSOFT CORP", "m": "US", "mc": 3e12},
          {"id": "US:AAPL", "s": "AAPL", "n": "Apple Inc.", "m": "US", "mc": 5e12}, {"id": "US:GOOGL", "s": "GOOGL", "n": "Alphabet Inc.", "m": "US", "mc": 3e12}, {"id": "US:TSLA", "s": "TSLA", "n": "Tesla, Inc.", "m": "US", "mc": 1e12},
          {"id": "US:KO", "s": "KO", "n": "COCA COLA CO", "m": "US", "mc": 3e11}]
    names = {"n": {"US:GOOGL": "Google;YouTube"}}
    for typed, code in {"nvidea": "NVDA", "tecnent": "0700", "mircosoft": "MSFT", "aplle": "AAPL", "goggle": "GOOGL", "tsela": "TSLA", "coca cloa": "KO"}.items():
        assert core(f"[C.search(ix, {json.dumps(typed)}, 3, names).length, (C.near(ix, {json.dumps(typed)}, 3, names)[0] || {{}}).s]", ix=ix, names=names) == [0, code], typed
    assert core("C.near(ix, 'zzqqy', 3, names)", ix=ix, names=names) == [] == core("C.near(ix, 'the', 3, names)", ix=ix, names=names)
    app = (SITE / "app.js").read_text()
    assert "Did you mean:" in app and "matches.length && !other && !guess" in app      # Enter opens a company only when its name was really found
