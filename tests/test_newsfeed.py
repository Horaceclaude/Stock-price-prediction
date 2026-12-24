"""The collector of news and videos (engine/newsfeed.py, engine/newsnames.py): which headline belongs to which stock, one story once,
newest first, 30 days, nothing lost or invented, and the same input gives the same files."""
import gzip
import json
import re
import shutil
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from engine import newsfeed as NF
from engine import newsnames as NN

NOW = datetime(2026, 12, 23, 12, 7, tzinfo=timezone.utc)
ROWS = [("US:NVDA", "NVDA", "NVIDIA CORP", "S", ""), ("US:AAPL", "AAPL", "Apple Inc.", "S", ""), ("US:QCOM", "QCOM", "QUALCOMM INC/DE", "S", ""), ("US:GS", "GS", "GOLDMAN SACHS GROUP INC", "S", ""),
        ("US:V", "V", "VISA INC.", "S", ""), ("US:TGT", "TGT", "TARGET CORP", "S", ""), ("US:INTC", "INTC", "INTEL CORP", "S", ""), ("HK:4335", "4335", "INTEL-T", "S", ""), ("US:GILD", "GILD", "GILEAD SCIENCES, INC.", "S", ""),
        ("HK:0700", "0700", "TENCENT", "S", "騰訊控股"), ("HK:0001", "0001", "CKH HOLDINGS", "S", "長和"), ("HK:0670", "0670", "CHINA EAST AIR", "S", "中國東方航空股份"), ("HK:0175", "0175", "GEELY AUTO", "S", "吉利汽車"),
        ("HK:9988", "9988", "BABA-W", "S", "阿里巴巴－Ｗ"), ("US:BABA", "BABA", "Alibaba Group Holding Ltd", "S", ""), ("US:GLD", "GLD", "SPDR Gold Shares", "ETF", ""), ("US:SPY", "SPY", "SPDR S&P 500 ETF Trust", "ETF", "")]


@pytest.fixture
def data(tmp_path):
    d = tmp_path / "data"
    d.mkdir()
    (d / "index.json").write_text(json.dumps([{"id": i, "s": s, "n": n, "m": i[:2], "t": t, "sec": "Gold" if s == "GLD" else "US large caps" if s == "SPY" else ""} for i, s, n, t, _ in ROWS]))
    (d / "experts.json").write_text(json.dumps({"generated": "2026-12-23T11:00+00:00", "zh": {i: z for i, *_, z in ROWS if z}, "securities": {"US:NVDA": {"videos": [
        {"channel": "CNBC Television", "title": "Nvidia CEO on demand", "url": "https://www.youtube.com/watch?v=abc", "published": "2026-12-20", "kind": "video"},
        {"channel": "CNBC Television", "title": "Too old", "url": "https://www.youtube.com/watch?v=old", "published": "2026-11-01", "kind": "video"}]}}}))
    return d


class Answer:
    def __init__(self, code, body=b"", headers=None):
        self.status_code, self.content, self.headers, self.encoding = code, body, headers or {}, "utf-8"
        self.text = body.decode("utf-8", "replace") if code == 200 and body[:2] != b"\x1f\x8b" else ""


class Web:
    """The sources: files of GDELT by address, feeds by address; everything else is missing."""

    def __init__(self, pages=None):
        self.pages, self.asked = pages or {}, []

    def get(self, url, headers=None, timeout=0):
        self.asked.append((url, headers))
        x = self.pages.get(url)
        return x if isinstance(x, Answer) else Answer(200, x) if x is not None else Answer(404)


def article(title, domain="cnbc.com", at="2026-12-23T11:40:00Z", lang="en", path=None, outlet=""):
    return {"date": at, "url": f"https://www.{domain}/{path or re.sub('[^a-z0-9]+', '-', title.lower())[:60] or abs(hash(title))}", "domain": domain, "outletName": outlet, "title": title, "lang": lang}


def gal(quarter, rows, minute=1):
    return {NF.GAL.format(quarter + timedelta(minutes=minute)): gzip.compress("\n".join(json.dumps(r, ensure_ascii=False) for r in rows).encode())}


Q = datetime(2026, 12, 23, 11, 45, tzinfo=timezone.utc)


def collect(data, tmp_path, pages, now=NOW, seconds=30, out="live"):
    c = NF.Collector(data, tmp_path / out, now, session=Web(pages))
    c.seed()
    c.tidy_up()
    c.feeds()
    c.gdelt(NF.time.time() + seconds)
    c.save()
    return c


def load(tmp_path, sid, out="live", more=False):
    p = tmp_path / out / "news" / (sid.replace(":", "_") + ("-2" if more else "") + ".json")
    return json.loads(p.read_text()) if p.exists() else None


# ------------------------------------------------------------------ whose news is it?
NAMES = NN.Names([{"id": i, "s": s, "n": n, "m": i[:2], "etf": t == "ETF", "zh": z, "sec": ""} for i, s, n, t, z in ROWS])


@pytest.mark.parametrize("title, ids", [
    ("Nvidia falls 4% after chip bill", {"US:NVDA": 1}),
    ("Intel wins orders in China", {"US:INTC": 1, "HK:4335": 1}),                      # one company, two listings
    ("騰訊回購股份", {"HK:0700": 1}), ("腾讯回购股份", {"HK:0700": 1}),                      # traditional and simplified
    ("业绩增长和利润改善", {}), ("長和擬分拆業務上市", {"HK:0001": 1}),                       # 长和 inside 增长和
    ("中东航运风险升温", {}), ("东航11月载客量增长", {"HK:0670": 1}),
    ("高通胀压力下加息", {}), ("高通发布新芯片", {"US:QCOM": 1}),
    ("吉利德新型疗法获FDA批准", {"US:GILD": 1}), ("吉利11月销量增长", {"HK:0175": 1}),
    ("US Visa New Rule: visiting family in US?", {}), ("Visa shares climb on holiday sales", {"US:V": 1}),
    ("Goldman Sachs says oil could fall", {}), ("Goldman Sachs to cut 1,000 jobs", {"US:GS": 1}),
    ("Is SPY still the best S&P 500 ETF to own?", {"US:SPY": 1}),
])
def test_names(title, ids):
    assert NAMES.find(title) == ids


def test_publishers_name_is_cut_off():
    assert NN.headline("Nvidia slides after bill - Moneycontrol.com", "", "moneycontrol.com") == "Nvidia slides after bill"
    assert NN.headline("输达评级被降- CFi.CN 中财网", "中財網", "cfi.cn") == "输达评级被降"
    assert NN.headline("Coca-Cola to buy bottler", "Reuters", "reuters.com") == "Coca-Cola to buy bottler"


def test_what_is_no_news():
    assert NF.judge("NVIDIA Corp - NVDA - Stock Price & News", "https://fool.com/quote/x", 2, False) is None
    assert NF.judge("00005 匯豐控股 個股報價", "https://hket.com/x", 2, True) is None
    assert NF.judge("Nvidia", "https://technews.tw/tag/x", 2, False) is None
    assert NF.judge("NVDA INVESTOR ALERT: Law Offices remind investors of the deadline", "https://prnewswire.com/x", 2, False) == "m"
    assert NF.judge("Walk in the park with my Apple watch today", "https://bbc.com/x", 1, False) is None      # a general paper, nothing about business
    assert NF.judge("Apple shares fall after outage", "https://bbc.com/x", 1, False) == ""


# ------------------------------------------------------------------ one story once, newest first
def test_same_story_is_one_item_with_the_first_source_in_front(data, tmp_path):
    rows = [article("Nvidia falls as Congress passes chip export bill for China", "marketwatch.com", "2026-12-23T11:44:00Z"),
            article("Nvidia falls as Congress passes chip export bill for China", "cnbc.com", "2026-12-23T11:31:00Z"),
            article("Exclusive - Nvidia falls as Congress passes chip export bill for China", "reuters.com", "2026-12-23T11:39:00Z"),
            article("Nvidia falls 4% as Congress passes chip export bill for China", "fortune.com", "2026-12-23T11:50:00Z"),
            article("Nvidia falls 9% as Congress passes chip export bill for China", "forbes.com", "2026-12-23T11:52:00Z")]
    collect(data, tmp_path, gal(Q, rows))
    items = [x for x in load(tmp_path, "US:NVDA")["items"] if x["k"] == "a"]
    assert [x["s"] for x in items] == ["Forbes", "Fortune", "CNBC"]                    # another number is another story
    assert items[-1]["n"] == 2 and sorted(o[0] for o in items[-1]["o"]) == ["MarketWatch", "Reuters"]
    assert [x["d"] for x in items] == sorted((x["d"] for x in items), reverse=True)


def test_known_links_are_not_added_again_and_nothing_is_written_twice(data, tmp_path):
    pages = gal(Q, [article("Nvidia falls after chip bill"), article("Apple supplier raises its forecast")])
    collect(data, tmp_path, pages)
    before = {p.name: p.read_bytes() for p in (tmp_path / "live/news").glob("*.json")}
    c = collect(data, tmp_path, {}, NOW)
    after = {p.name: p.read_bytes() for p in (tmp_path / "live/news").glob("*.json")}
    assert before.keys() == after.keys() and all(before[k] == after[k] for k in before if k != "state.json")
    book = c.book("US:NVDA")
    assert not book.add({"t": "Nvidia falls after chip bill", "s": "CNBC", "d": "2026-12-23T11:40Z", "u": NF.clean_link("http://cnbc.com/nvidia-falls-after-chip-bill/?utm_source=x"), "k": "a", "l": "en", "w": 1})


def test_same_input_gives_the_same_files(data, tmp_path):
    rows = [article(f"Nvidia wins order number {i} worth ${i} billion", at=f"2026-12-23T11:{i % 60:02d}:00Z") for i in range(40)]
    a, b = (collect(data, tmp_path, gal(Q, rows), out=o) for o in ("one", "two"))
    assert load(tmp_path, "US:NVDA", "one") == load(tmp_path, "US:NVDA", "two") and a.notes == b.notes


def test_sites_that_are_not_on_the_list_and_old_pages_are_left_out(data, tmp_path):
    rows = [article("Nvidia falls after chip bill", "some-blog.example"), article("Nvidia rises on demand from China", path="2026/11/02/nvidia"), article("Nvidia rises on demand from India", path="2026/12/22/nvidia")]
    collect(data, tmp_path, gal(Q, rows))
    assert [x["t"] for x in load(tmp_path, "US:NVDA")["items"] if x["k"] == "a"] == ["Nvidia rises on demand from India"]


# ------------------------------------------------------------------ 30 days, two files, hours
def test_long_lists_go_into_two_files_and_old_items_leave(data, tmp_path):
    rows = [article(f"Nvidia supplier {i} reports sales of {i} units", at=(Q - timedelta(minutes=i)).strftime("%Y-%m-%dT%H:%M:%SZ")) for i in range(1, 260)]
    collect(data, tmp_path, gal(Q, rows))
    main, rest = load(tmp_path, "US:NVDA"), load(tmp_path, "US:NVDA", more=True)
    assert len(main["items"]) >= 100 and main["older"] == len(rest["items"]) and len(main["items"]) + len(rest["items"]) == 260        # and one video
    assert min(x["d"] for x in main["items"]) > max(x["d"] for x in rest["items"])
    assert sum(n for _, n in main["hr"]) == 259
    later = NOW + timedelta(days=30)
    collect(data, tmp_path, {}, later)
    assert load(tmp_path, "US:NVDA")["items"] == [] and load(tmp_path, "US:NVDA", more=True) is None


def test_hours_count_only_articles_of_the_open_list(data, tmp_path):
    collect(data, tmp_path, gal(Q, [article("Nvidia falls after chip bill"), article("NVDA INVESTOR ALERT: class action lawsuit filed against Nvidia", "prnewswire.com")]))
    d = load(tmp_path, "US:NVDA")
    assert d["hr"] == [[NF.hour("2026-12-23T11:40Z"), 1]] and {x["k"] for x in d["items"]} == {"a", "m", "v"}


# ------------------------------------------------------------------ gaps, refusals
def test_missing_quarters_are_filled_newest_first(data, tmp_path):
    pages = {**gal(Q, [article("Nvidia falls after chip bill")]), **gal(Q - timedelta(days=9), [article("Nvidia opens new office in Taiwan for 500 workers", at="2026-12-14T11:46:00Z")])}
    c = collect(data, tmp_path, pages)
    assert c.missing() == [q for q in c.missing() if NOW - q <= timedelta(hours=NF.LATE_H)] and len(c.missing()) > 0         # a late file may still come
    assert [x["d"][:10] for x in load(tmp_path, "US:NVDA")["items"]] == ["2026-12-23", "2026-12-20", "2026-12-14"]
    assert 0 < c.state["full"] < 0.01                                                    # hours without a file are not called complete


def test_a_failing_source_is_said_and_tried_again(data, tmp_path):
    pages = {NF.GAL.format(Q + timedelta(minutes=k)): Answer(503) for k in NF.MINUTES}
    c = collect(data, tmp_path, pages)
    assert c.state["gdelt"]["failed"] == "2026-12-23T12:07Z" and Q in c.missing()
    feeds = c.state["feeds"]
    assert all(f["why"] == "HTTP 404" and "read" not in f for f in feeds.values()) and len(feeds) >= 30


RSS = b"""<?xml version="1.0"?><rss><channel><title>x</title><item><title><![CDATA[Apple &amp; Nvidia sign chip deal]]></title><link>https://www.bbc.co.uk/news/1?at_medium=RSS</link><pubDate>Wed, 23 Dec 2026 10:00:00 GMT</pubDate></item>
<item><title>No date: Nvidia rises</title><link>https://www.bbc.co.uk/news/2</link></item></channel></rss>"""
ATOM = b"""<feed xmlns:media="x"><title>c</title><entry><title>What comes next for chip makers</title><link rel="alternate" href="https://www.youtube.com/watch?v=xyz"/><published>2026-12-23T09:00:00+00:00</published>
<media:group><media:description>Our guest explains why Nvidia fell this week and what the export bill changes.
https://example.com
Subscribe to us</media:description></media:group></entry></feed>"""


def test_feeds_and_videos(data, tmp_path):
    bbc = "https://feeds.bbci.co.uk/news/business/rss.xml"
    tube = "https://www.youtube.com/feeds/videos.xml?channel_id=UCqoSrYgusd8ZddtMoWhjHYA"
    c = collect(data, tmp_path, {bbc: Answer(200, RSS, {"ETag": '"1"'}), tube: ATOM})
    items = load(tmp_path, "US:NVDA")["items"]
    assert ("Apple & Nvidia sign chip deal", "BBC News", "a", 1) in [(x["t"], x["s"], x["k"], x["w"]) for x in items]
    v = next(x for x in items if x["u"].endswith("xyz"))
    assert v["k"] == "v" and v["w"] == 0 and v["x"] == "Our guest explains why Nvidia fell this week and what the export bill changes."       # named in the description only
    assert not any("No date" in x["t"] for x in items)                                    # no time, no guess
    seeded = next(x for x in items if x["u"].endswith("abc"))
    assert seeded["e"] == 1 and seeded["d"].startswith("2026-12-20") and not any("Too old" in x["t"] for x in items)
    web = Web({bbc: Answer(304)})
    c = NF.Collector(data, tmp_path / "live", NOW + timedelta(minutes=15), session=web)
    c.feeds()
    assert dict(web.asked)[bbc]["If-None-Match"] == '"1"' and c.state["feeds"][bbc]["read"] == "2026-12-23T12:22Z"


def test_no_personal_data_in_requests(data, tmp_path):
    web = Web()
    c = NF.Collector(data, tmp_path / "live", NOW, session=web)
    c.feeds()
    c.gdelt(NF.time.time() + 5)
    assert web.asked and all("+http" not in h["User-Agent"] and "@" not in h["User-Agent"] and "Horace" not in str((u, h)) for u, h in web.asked)


# ------------------------------------------------------------------ what a fund follows
def test_news_about_what_a_fund_follows(data, tmp_path):
    c = collect(data, tmp_path, gal(Q, [article("Gold prices fall to three-week low as yields rise", "cnbc.com"), article("S&P 500 closes lower for a third day", "cnbc.com"), article("S&P 500 closes lower on Nvidia", "bbc.com")]))
    assert c.follows == {"US:GLD": ["gold"], "US:SPY": ["sp500"]}
    assert [x["t"] for x in json.loads((tmp_path / "live/news/topic/gold.json").read_text())["items"]] == ["Gold prices fall to three-week low as yields rise"]
    state = json.loads((tmp_path / "live/news/state.json").read_text())
    assert state["follows"]["US:GLD"] == ["gold"] and state["topics"]["gold"]


def test_every_fund_of_the_site_has_a_topic_that_exists():
    for key in {k for _, t in NN.FOLLOWS for k in t}:
        assert key.startswith("=") or key in NN.TOPICS, key


def test_lists_are_sound():
    src = NF.Sources()
    assert not set(json.loads(NF.SOURCES.read_text())["finance"]) & set(json.loads(NF.SOURCES.read_text())["general"])
    assert src.site("www.sc.stock.cnfol.com") == ("中金在線", 2) and src.site("k.sina.com.cn") is None and src.site("notcnbc.com") is None and src.site("m.163.com")[1] == 1
    for sid, (only, names, need, never) in NN.read_names().items():
        assert names or need or never, sid


def test_half_written_files_never_go_out(data, tmp_path):
    collect(data, tmp_path, gal(Q, [article("Nvidia falls after chip bill")]))
    assert not list((tmp_path / "live").rglob("*.tmp"))


@pytest.mark.skipif(not shutil.which("python3"), reason="no python3")
def test_needs_only_requests():
    """The live job installs nothing but "requests"."""
    code = "import sys; sys.modules['numpy'] = None; sys.modules['pandas'] = None; import engine.newsfeed"
    assert subprocess.run(["python3", "-c", code], cwd=Path(__file__).resolve().parents[1], capture_output=True).returncode == 0


# ------------------------------------------------------------------ beside the prices
def test_the_live_job_runs_it_beside_the_prices(tmp_path, monkeypatch):
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
    import live_keeper as LK

    class Site:
        folder, sha = tmp_path, ""
    started = []

    class Job:
        def __init__(self, cmd, cwd):
            started.append(cmd)
            self.code = None

        def poll(self):
            return self.code

        def terminate(self):
            self.code = -15

        def wait(self, t):
            return self.code
    monkeypatch.setattr(LK.subprocess, "Popen", Job)
    clock = [1000.0]
    monkeypatch.setattr(LK.time, "time", lambda: clock[0])
    c = LK.Collector(tmp_path / "live", Site())
    assert not c.tend() and not started                                                  # the site's data isn't there yet
    c.site.sha = "abc"
    assert not c.tend() and len(started) == 1 and "engine.newsfeed" in started[0]
    clock[0] += 700
    assert not c.tend() and len(started) == 1                                            # still at work: no second one
    c.job.code = 0
    assert c.tend() and len(started) == 2                                                # done: publish, and the next one starts
    clock[0] += LK.COLLECT_MAX_S + 1
    c.tend()
    assert len(started) == 3                                                             # one that hangs is stopped
    c.stop()
    assert c.job is None


def test_the_owner_hears_when_the_list_of_articles_is_silent():
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
    import live_keeper as LK
    now = datetime(2026, 12, 27, 3, 0, tzinfo=timezone.utc)
    assert LK.trouble(now, {}, {}, None, "2026-12-26T03:00Z") == []
    assert "GDELT" in LK.trouble(now, {}, {}, None, "2026-12-20T03:00Z")[0]
