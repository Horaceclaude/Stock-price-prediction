"""Expert videos: feed parsing, recognizing securities, tone rules, stated values and the after-mention record."""
import json
import shutil
import subprocess
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from engine.data import youtube as Y
from engine.pipeline import experts as X

FEED = b"""<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns:yt="http://www.youtube.com/xml/schemas/2015" xmlns:media="http://search.yahoo.com/mrss/" xmlns="http://www.w3.org/2005/Atom">
 <title>Some Channel</title>
 <entry>
  <yt:videoId>abcDEF12345</yt:videoId>
  <title>Why Broadcom Stock Is Worth $650</title>
  <published>2026-12-01T10:00:00+00:00</published>
  <media:group><media:description>Our analyst explains.
Use code SAVE20 for 20% off https://example.com</media:description>
   <media:community><media:statistics views="1234"/></media:community></media:group>
 </entry>
 <entry>
  <yt:videoId>bad id "with quotes"</yt:videoId>
  <title>Ignored</title><published>2026-12-02T10:00:00+00:00</published>
 </entry>
</feed>"""

SECS = [
    {"id": "US:NVDA", "symbol": "NVDA", "name": "NVIDIA CORP", "market": "US", "is_etf": False},
    {"id": "US:AVGO", "symbol": "AVGO", "name": "Broadcom Inc.", "market": "US", "is_etf": False},
    {"id": "US:NDAQ", "symbol": "NDAQ", "name": "Nasdaq, Inc.", "market": "US", "is_etf": False},
    {"id": "US:JPM", "symbol": "JPM", "name": "JPMORGAN CHASE & CO", "market": "US", "is_etf": False},
    {"id": "US:WAT", "symbol": "WAT", "name": "WATERS CORP /DE/", "market": "US", "is_etf": False},
    {"id": "US:SPY", "symbol": "SPY", "name": "SPDR S&P 500 ETF Trust", "market": "US", "is_etf": True},
    {"id": "HK:0823", "symbol": "0823", "name": "LINK REIT", "market": "HK", "is_etf": False},
    {"id": "HK:0700", "symbol": "0700", "name": "TENCENT", "market": "HK", "is_etf": False},
    {"id": "HK:2778", "symbol": "2778", "name": "CHAMPION REIT", "market": "HK", "is_etf": False},
]


def ids(sentence, al):
    return {sid for sid, _, _ in X.find_mentions(sentence, al)}


def test_parse_feed_keeps_only_well_formed_videos():
    v = Y.parse_feed(FEED)
    assert len(v) == 1 and v[0]["video_id"] == "abcDEF12345" and v[0]["views"] == 1234
    assert v[0]["url"] == "https://www.youtube.com/watch?v=abcDEF12345"


def test_recognising_securities_without_false_alarms():
    al = X.build_aliases(SECS)
    assert ids("Nvidia faces a test", al) == {"US:NVDA"}
    assert ids("Shares of $NVDA rose", al) == {"US:NVDA"}
    assert ids("Tencent results beat", al) == {"HK:0700"}
    assert ids("Buy 0700.HK on dips", al) == {"HK:0700"}
    assert ids("The Link REIT dividend", al) == {"HK:0823"}
    assert ids("SPY is the biggest ETF", al) == {"US:SPY"}
    assert ids("Venture capital's weakest link", al) == set()          # an everyday word, not Link REIT
    assert ids("as the AI storm roils the waters", al) == set()        # not Waters Corp
    assert ids("the Export World Champion trap", al) == set()          # not Champion REIT
    assert ids("The Nasdaq fell 2% today", al) == set()                # the index, not the exchange company
    assert ids("JPMorgan Equity Premium Income ETF JEPI", al) == set() # a fund by that company, not its stock
    s = "Ben Wilson, co-head of North America M&A at JPMorgan, joins the show"
    (sid, a, _), = X.find_mentions(s, al)
    assert sid == "US:JPM" and X.is_affiliation(s, a)


def test_guest_credits_are_not_calls_on_the_guests_employer():
    secs = SECS + [{"id": "US:WFC", "symbol": "WFC", "name": "WELLS FARGO & COMPANY/MN", "market": "US", "is_etf": False},
                   {"id": "US:GS", "symbol": "GS", "name": "GOLDMAN SACHS GROUP INC", "market": "US", "is_etf": False}]
    al = X.build_aliases(secs)
    info = {s["id"]: {"market": "US", "price": 100.0} for s in secs}

    def found(title):
        return set(X.analyze_video({"title": title, "description": ""}, al, set(), info))

    assert found("Fed Must Keep Financial Conditions Tight — Kelsey Berro, JPMorgan Asset Management") == set()
    assert found("Bank Stocks Look Cheap — Mike Mayo, Wells Fargo") == set()
    assert found("Rate Outlook | Interview with Jan Hatzius (JPMorgan)") == set()
    assert found("Nvidia's Governance Crisis Threatens Its Dominance — Sarah Kunst, Cleo Capital") == {"US:NVDA"}
    # a list of companies after a dash is not a person and their employer
    assert found("Earnings Week — Wells Fargo, JPMorgan") == {"US:WFC", "US:JPM"}
    assert found("Broadcom, JPMorgan and Nvidia report this week") == {"US:AVGO", "US:JPM", "US:NVDA"}
    assert found("He also covers JPMorgan's note on Nvidia") == {"US:NVDA"}        # a bank's research, not its stock
    assert found("It hoped to become the Goldman Sachs of Turkey, then Nvidia fell") == {"US:NVDA"}
    assert found("JPMorgan's profit jumped") == {"US:JPM"}
    assert found("Fed’s Inflation Expectation ‘Pretty Nasty,’ JPMorgan’s Michele Says") == set()   # a strategist
    assert found("JPMorgan’s Profit Jumps on Trading") == {"US:JPM"}
    assert found("JPMorgan’s Shares Fall After Results") == {"US:JPM"}


def test_tone_rules():
    assert X.tone("We are buying Apple shares") == "positive"
    assert X.tone("Microsoft is not a buy here") == "negative"
    assert X.tone("Tesla looks overvalued") == "negative"
    assert X.tone("Is Nvidia a buy?") == "question"
    assert X.tone("Tune in to find out if Marvell remains a buy") == "question"
    assert X.tone("Tech sell-off hits Nvidia") == "neutral"
    assert X.tone("Why was the merger called off | FT #shorts") == "neutral"
    assert X.tone("The short-term outlook for Apple") == "neutral"


def test_stated_values():
    assert X.stated_value("Why Broadcom Stock Is Worth $650") == (650.0, False)
    assert X.stated_value("Why we're holding our $250 fair value on Nvidia") == (250.0, False)
    assert X.stated_value("I valued the company at $1.5 trillion") == (1.5e12, True)
    assert X.stated_value("Revenue grew 20%") is None


def test_video_tone_uses_the_clause_and_stated_value():
    al = X.build_aliases(SECS)
    info = {"US:AVGO": {"market": "US", "price": 300.0, "market_cap": 1.4e12}, "US:NVDA": {"market": "US", "price": 130.0}}
    v = {"title": "Why Broadcom Stock Is Worth $650", "description": ""}
    m = X.analyze_video(v, al, set(), info)
    assert m["US:AVGO"]["tone"] == "positive" and abs(m["US:AVGO"]["value"]["upside"] - (650 / 300 - 1)) < 1e-9
    v = {"title": "Funds keep buying, but Nvidia faces scrutiny", "description": ""}
    assert X.analyze_video(v, al, set(), info)["US:NVDA"]["tone"] == "neutral"   # 'buying' belongs to another clause
    assert X.analyze_video(v, al, {"US:NVDA"}, info) == {}                       # a channel's own company is skipped


def record_of(n, tone="positive", drift=0.2):
    """the record of a channel with n finished calls (and of two more, for the "All ..." rows), on a stock that rises or falls steadily"""
    days = pd.bdate_range("2026-01-01", periods=120)
    stock = pd.Series(100 * np.exp(np.linspace(0, drift, 120)), index=days)
    index_ret = pd.Series(0.0001, index=days)                                   # market almost flat
    arch = pd.DataFrame([{"video_id": f"x{i}", "channel": "Ch", "published": "2026-01-01", "id": "US:A", "tone": tone} for i in range(n)],
                        columns=["video_id", "channel", "published", "id", "tone"])
    return X.track_record(arch, {"US:A": stock}, {"US": np.exp(index_ret.cumsum())}, {"US:A": "US"})


def test_record_after_mentions():
    e = record_of(20)["Ch"]["positive"]["1m"]
    assert e["n"] == 20 and e["mean_excess"] > 0 and e["hit_rate"] == 1.0
    assert record_of(20, "negative")["Ch"]["negative"]["1m"]["hit_rate"] == 0.0 and record_of(20, "negative", -0.2)["Ch"]["negative"]["1m"]["hit_rate"] == 1.0
    assert record_of(20)["All channels"]["positive"]["3m"]["n"] == 20


def test_no_hit_rate_and_no_average_below_20_finished_cases():
    """Tonight's first finished call must not become "100% right": below 20 only the number of cases leaves the engine."""
    assert X.MIN_CASES == 20 and record_of(0) == {}
    for n in (1, 2, 19):
        rec = record_of(n)
        assert set(rec) == {"Ch", "All channels", "All YouTube channels"}
        assert all(h == {"n": n} for tones in rec.values() for e in tones.values() for h in e.values()), n
        assert X.source_accuracy(rec, "Ch", "positive") == (0.5, n)
        c = X.consensus([("Ch", "positive")], rec)                              # and it moves no other figure
        assert c["p_beat_market"] == 0.5 and c["proven_sources"] == 0 and c["calls"][0]["checked"] == n
    for n in (20, 21):
        e = record_of(n)["Ch"]["positive"]["1m"]
        assert e["n"] == n and e["hit_rate"] == 1.0 and X.consensus([("Ch", "positive")], record_of(n))["proven_sources"] == 1
    old = {"Ch": {"positive": {"1m": {"n": 19, "hit_rate": 1.0, "mean_excess": 0.1}}}}                  # a record kept from an older run
    assert X.source_accuracy(old, "Ch", "positive") == (0.5, 19)


@pytest.mark.skipif(shutil.which("node") is None, reason="Node.js not installed")
def test_the_page_prints_no_rate_below_20_finished_cases():
    """site/experts.js: also when a data file still holds the rate (written before the engine had the limit)"""
    code = """
    global.window = global; global.L = require("%s/lang.js"); global.METRICS = require("%s/metrics.js"); require("%s/experts.js");
    const cell = (n) => ({ n, mean_excess: 0.123, median_excess: 0.1, hit_rate: 0.87 });
    const out = {}; for (const n of [0, 1, 2, 19, 20, 21]) out[n] = EXPERTS.recordTable({ Ch: { positive: { "1m": cell(n) } } });
    out.bare = EXPERTS.recordTable({ Ch: { positive: { "1m": { n: 7 } } }, "All channels": { negative: { "3m": { n: 3 } } } }); out.none = EXPERTS.recordTable({});
    console.log(JSON.stringify(out));""".replace("%s", str(Path(__file__).resolve().parents[1] / "site"))
    out = json.loads(subprocess.run([shutil.which("node"), "-e", code], capture_output=True, text=True, check=True, timeout=60).stdout)
    rows = lambda h: h[h.index("<tbody>"):h.index("</tbody>")]                  # noqa: E731
    for n in ("0", "1", "2", "19"):
        r = rows(out[n])
        assert f"too few cases yet ({n} of 20)" in r and r.count("too few cases yet") == 4 and "%" not in r and "right" not in r and "hit rate" not in r, n
        assert 'class="pos"' not in r and 'class="neg"' not in r
    for n in ("20", "21"):
        r = rows(out[n])
        assert "+12.3%" in r and f"hit rate 87%, n = {n}" in r and f"87% right out of {n}" in r and r.count("too few cases yet (0 of 20)") == 3
    assert "(7 of 20)" in out["bare"] and "(3 of 20)" in out["bare"] and "undefined" not in out["bare"] and "NaN" not in out["bare"] and out["none"] == ""


def test_archive_is_rechecked_with_tonights_rules(tmp_path):
    from datetime import date

    class NoYouTube:
        def get(self, *a, **k):
            return None

    def sec(sid, name):
        return {"id": sid, "symbol": sid[3:], "name": name, "market": "US", "price": 100.0, "currency": "USD",
                "market_cap": 1e11, "scorecard": {"rating": "Hold", "score": 50}, "is_etf": False}

    results = [sec("US:C", "CITIGROUP INC"), sec("US:NVDA", "NVIDIA CORP"), sec("US:GS", "GOLDMAN SACHS GROUP INC")]
    guest = "Rate Hikes Are About Credibility, Not Jobs — Veronica Clark, Citi Research"
    rows = [  # what an older version of the rules wrote
        {"video_id": "v1", "channel": "Bloomberg Television", "id": "US:C", "tone": "neutral", "title": guest, "evidence": guest},
        {"video_id": "v2", "channel": "Morningstar, Inc.", "id": "US:NVDA", "tone": "positive",
         "title": "Why we're holding our $250 fair value on Nvidia", "evidence": "Why we're holding our $250 fair value on Nvidia"},
        {"video_id": "v3", "channel": "Yahoo Finance", "id": "US:NVDA", "tone": "neutral", "title": "Market wrap",
         "evidence": "x" * X.EVIDENCE_CHARS},                                   # an old quote cut before the name
        {"video_id": "v4", "channel": "Yahoo Finance", "id": "US:ZZZZ", "tone": "neutral", "title": "ZZZZ", "evidence": ""},
        {"video_id": "v5", "channel": "Goldman Sachs", "id": "US:GS", "tone": "neutral",
         "title": "Goldman Sachs Exchanges", "evidence": "Goldman Sachs Exchanges"},  # the channel's own company
    ]
    for r in rows:
        r.update(published="2026-12-08", in_title=True, upside=None, url="https://www.youtube.com/watch?v=" + r["video_id"])
    (tmp_path / "experts").mkdir()
    pd.DataFrame(rows).to_csv(tmp_path / "experts" / "mentions.csv.gz", index=False, compression="gzip")

    out = X.run(NoYouTube(), results, {}, {}, tmp_path, today=date(2026, 12, 9))
    kept = pd.read_csv(tmp_path / "experts" / "mentions.csv.gz")
    assert sorted(kept["video_id"]) == ["v2", "v3", "v4"]
    assert out["rechecked_out"] == 2
    assert set(out["securities"]) == {"US:NVDA"} and out["securities"]["US:NVDA"]["positive"] == 1


def test_stored_quote_always_contains_the_mention():
    al = X.build_aliases(SECS)
    long = ", ".join(["markets were busy"] * 25) + ", Nvidia slipped after the report, " + ", ".join(["more news"] * 25)
    assert len(long) > X.QUOTE_CHARS + 100 and len(X.sentences("Daily wrap", long)) == 2   # one long sentence
    m = X.analyze_video({"title": "Daily wrap", "description": long}, al, set(), {"US:NVDA": {"market": "US", "price": 1.0}})
    ev = m["US:NVDA"]["evidence"]
    assert "Nvidia" in ev and ev.startswith("…") and ev.endswith("…") and len(ev) <= X.QUOTE_CHARS + 2


ZH_SECS = [
    {"id": "HK:0700", "symbol": "0700", "name": "TENCENT", "market": "HK", "is_etf": False, "name_zh": "騰訊控股"},
    {"id": "HK:1810", "symbol": "1810", "name": "XIAOMI-W", "market": "HK", "is_etf": False, "name_zh": "小米集團－Ｗ"},
    {"id": "HK:0019", "symbol": "0019", "name": "SWIRE PACIFIC A", "market": "HK", "is_etf": False, "name_zh": "太古股份公司Ａ"},
    {"id": "HK:0087", "symbol": "0087", "name": "SWIRE PACIFIC B", "market": "HK", "is_etf": False, "name_zh": "太古股份公司Ｂ"},
    {"id": "HK:0300", "symbol": "0300", "name": "MIDEA GROUP", "market": "HK", "is_etf": False, "name_zh": "美的集團"},
    {"id": "HK:0005", "symbol": "0005", "name": "HSBC HOLDINGS", "market": "HK", "is_etf": False, "name_zh": "匯豐控股"},
    {"id": "HK:0016", "symbol": "0016", "name": "SHK PPT", "market": "HK", "is_etf": False, "name_zh": "新鴻基地產"},
    {"id": "HK:3033", "symbol": "3033", "name": "CSOP HS TECH", "market": "HK", "is_etf": True, "name_zh": "南方恒生科技"},
    {"id": "US:QCOM", "symbol": "QCOM", "name": "QUALCOMM INC/DE", "market": "US", "is_etf": False},
    {"id": "US:PANW", "symbol": "PANW", "name": "Palo Alto Networks, Inc.", "market": "US", "is_etf": False},
    {"id": "US:CRWD", "symbol": "CRWD", "name": "CrowdStrike Holdings, Inc.", "market": "US", "is_etf": False},
    {"id": "HK:1398", "symbol": "1398", "name": "ICBC", "market": "HK", "is_etf": False, "name_zh": "工商銀行"},
    {"id": "HK:3328", "symbol": "3328", "name": "BANKCOMM", "market": "HK", "is_etf": False, "name_zh": "交通銀行"},
]


def test_chinese_names():
    al = X.build_aliases(ZH_SECS)

    def zids(text):
        return ids(X.norm(text), al)

    assert zids("騰訊業績勝預期") == {"HK:0700"}                 # 騰訊控股 shortened
    assert zids("小米新車熱賣") == {"HK:1810"}                   # 小米集團－Ｗ: suffix and 集團 removed
    assert zids("騰訊控股（００７００）績後急升") == {"HK:0700"}  # full-width code, as Chinese media write it
    assert zids("太古A(00019)可續持") == {"HK:0019"}             # 太古 alone is Swire A by convention
    assert zids("完美的一年") == set()                           # 美的 is also 'beautiful': not used alone
    assert zids("高通脹環境下") == set() and zids("高通業績") == {"US:QCOM"}   # 高通脹 = high inflation
    assert zids("新地標落成") == set() and zids("新地賣樓") == {"HK:0016"}     # 新地標 = new landmark
    assert zids("化工行業前景") == set() and zids("工行業績") == {"HK:1398"}   # 化工行業 = chemical industry
    assert zids("成交行情淡靜") == set() and zids("交行業績") == {"HK:3328"}   # 成交行情 = trading conditions
    assert zids("究竟CRWD、PANW與NET誰最具備實力") == {"US:CRWD", "US:PANW"}   # bare tickers in Chinese text
    assert zids("Palo Alto Networks(US.PANW)待430美元以下買入") == {"US:PANW"}


def test_chinese_tone():
    assert X.tone("分析師推介騰訊") == "positive"
    assert X.tone("唔好買入美團") == "negative"            # Cantonese 'don't buy'
    assert X.tone("不看好小米") == "negative"
    assert X.tone("不妨趁低吸納") == "positive"            # 不妨 = 'might as well', not a negation
    assert X.tone("非常看好匯豐") == "positive"            # 非常 = 'very'
    assert X.tone("未來看好港股") == "positive"            # 未來 = 'future'
    assert X.tone("江南布衣暫不宜沾") == "negative"
    assert X.tone("地產股點睇") == "question" and X.tone("可吼網安股？") == "question"
    assert X.tone("恒指10天線爭持") == "neutral"


def test_chinese_videos():
    al = X.build_aliases(ZH_SECS)
    info = {s["id"]: {"market": s["market"], "price": 100.0, "currency": "HKD" if s["market"] == "HK" else "USD",
                      "is_etf": s["is_etf"]} for s in ZH_SECS}

    def found(title, desc=""):
        return X.analyze_video({"title": title, "description": desc}, al, set(), info)

    m = found("Palo Alto Networks(US.PANW)待430美元以下買入")
    assert m["US:PANW"]["tone"] == "positive"                   # the call after the code belongs to the company
    m = found("太古A(00019)可續持 料可達115元左右")
    assert m["HK:0019"]["tone"] == "positive" and abs(m["HK:0019"]["value"]["upside"] - 0.15) < 1e-9
    assert set(found("匯豐料騰訊業績理想")) == {"HK:0700"}       # a bank's research, not its own shares
    assert set(found("匯豐業績勝預期")) == {"HK:0005"}
    assert found("Global X ETFs特約 Hot Talk：騰訊點睇") == {}  # a sponsored show
    assert X.tone("可關注騰訊") == "positive" and found("可關注騰訊")["HK:0700"]["tone"] == "neutral"          # a watch list is no advice to buy
    guests = "【嘉賓】\n匯豐環球研究分析師 陳大文\n南方東英分銷銷售部副總裁 張健朗\n\n【內容簡介】\n可關注南方恒生科技，騰訊可趁低吸納。"
    m = found("ETF攻略", guests)
    assert set(m) == {"HK:0700"}       # guest lines are not mentions; the fund house's own ETF is not a pick
    assert m["HK:0700"]["tone"] == "positive"


def test_stated_value_is_compared_with_tonights_price():
    from types import SimpleNamespace
    from engine.pipeline import experts as EXP
    info = {"price": 125.0, "market_cap": 3.0e12}
    now = EXP._upside_now(SimpleNamespace(stated=250.0, whole=False, upside=0.925), info)
    assert now["upside_basis"] == "today" and abs(now["upside"] - 1.0) < 1e-12        # $250 vs $125 today, not the old gap
    whole = EXP._upside_now(SimpleNamespace(stated=4.5e12, whole="True", upside=0.2), info)
    assert abs(whole["upside"] - 0.5) < 1e-12                                          # a whole-company value vs market value
    old = EXP._upside_now(SimpleNamespace(stated=float("nan"), whole=float("nan"), upside=0.925), info)
    assert old == {"upside": 0.925, "upside_basis": "then"}                            # archived before: say "then"


def test_only_analyst_call_language_counts_and_the_exact_words_are_kept():
    al = X.build_aliases(SECS)
    deal = X.analyze_video({"title": "Microsoft to buy gaming studio as Nvidia shares slip", "description": ""}, al, set(), {})
    assert all(m["tone"] == "neutral" for m in deal.values())          # a takeover or a price move is not a call
    up = X.analyze_video({"title": "Morgan Stanley upgrades Nvidia to overweight, raises price target to $250",
                          "description": "The bank said the sell-off was overdone."}, al, set(),
                         {"US:NVDA": {"market": "US", "price": 125.0}})
    m = up["US:NVDA"]
    assert m["tone"] == "positive" and m["value"]["stated"] == 250.0
    assert m["evidence"] == "Morgan Stanley upgrades Nvidia to overweight, raises price target to $250"   # word for word
    assert "upgrades" in m["words"] and "overweight" in m["words"]
    down = X.analyze_video({"title": "Barclays downgrades Nvidia, cuts price target", "description": ""}, al, set(), {})
    assert down["US:NVDA"]["tone"] == "negative"


def test_news_feeds_join_the_nightly_step_with_exact_words(tmp_path):
    from datetime import date
    from engine.data import news as NEWS
    feed = NEWS.load_feeds()["feeds"][0]
    host = feed["domains"][0]
    rss = f"""<rss><channel>
<item><title>Morgan Stanley upgrades Nvidia to overweight, raises price target to $250</title>
<link>https://www.{host}/story/nvidia-upgrade</link><description>Shares jumped in premarket trading.</description>
<pubDate>Wed, 09 Dec 2026 12:00:00 GMT</pubDate></item>
<item><title>Citigroup to buy a payments start-up</title><link>https://www.{host}/story/citi-deal</link>
<description>The bank agreed to the deal.</description><pubDate>Wed, 09 Dec 2026 13:00:00 GMT</pubDate></item>
</channel></rss>""".encode()

    class FakeHttp:
        def get(self, url, *a, **k):
            return rss if url == feed["url"] else None

    def sec(sid, name, price):
        return {"id": sid, "symbol": sid[3:], "name": name, "market": "US", "price": price, "currency": "USD",
                "market_cap": 1e12, "scorecard": {"rating": "Reduce", "score": 44}, "is_etf": False}

    results = [sec("US:NVDA", "NVIDIA CORP", 125.0), sec("US:C", "CITIGROUP INC", 100.0)]
    # an archive written before news existed: no "kind" or "words" columns
    (tmp_path / "experts").mkdir()
    pd.DataFrame([{"video_id": "v2", "channel": "Morningstar, Inc.", "id": "US:NVDA", "tone": "positive", "published": "2026-11-23",
                   "in_title": True, "upside": 0.925, "url": "https://www.youtube.com/watch?v=v2",
                   "title": "Why we're holding our $250 fair value on Nvidia", "evidence": "Why we're holding our $250 fair value on Nvidia"}]
                 ).to_csv(tmp_path / "experts" / "mentions.csv.gz", index=False, compression="gzip")
    out = X.run(FakeHttp(), results, {}, {}, tmp_path, today=date(2026, 12, 10))
    src = next(c for c in out["channels"] if c["name"] == feed["name"])
    assert src["source"] == "news" and src["ok"] and src["url"].startswith("https://")
    vids = out["securities"]["US:NVDA"]["videos"]
    news_v = next(v for v in vids if v["kind"] == "news")
    assert news_v["tone"] == "positive" and news_v["evidence"].startswith("Morgan Stanley upgrades Nvidia")
    assert "upgrades" in news_v["words"] and abs(news_v["upside"] - 1.0) < 1e-9 and news_v["upside_basis"] == "today"
    old_v = next(v for v in vids if v["kind"] == "video")
    assert old_v["upside_basis"] == "today" and abs(old_v["upside"] - 1.0) < 1e-9 and old_v["words"] == []      # the archive had no value: read from the quote again
    assert "US:C" not in out["securities"] or out["securities"]["US:C"]["positive"] == 0     # a takeover is not a buy call
    arch = pd.read_csv(tmp_path / "experts" / "mentions.csv.gz")
    assert set(arch["kind"].dropna()) == {"news"} and arch["stated"].dropna().tolist() == [250.0]
    assert "All newsrooms" in out["track_record"] or out["track_record"] == {}


CALL_SECS = SECS + [{"id": f"US:{t}", "symbol": t, "name": n, "market": "US", "is_etf": False} for t, n in (
    ("GOOGL", "Alphabet Inc."), ("BA", "BOEING CO"), ("MSTR", "Strategy Inc"), ("MO", "ALTRIA GROUP, INC."), ("MRNA", "Moderna, Inc."), ("AMZN", "AMAZON COM INC"), ("ACN", "Accenture plc"), ("TSLA", "Tesla, Inc."),
    ("GS", "GOLDMAN SACHS GROUP INC"), ("PFE", "PFIZER INC"), ("NKE", "NIKE, Inc."), ("DELL", "Dell Technologies Inc."), ("CAT", "CATERPILLAR INC"), ("MU", "MICRON TECHNOLOGY INC"), ("BABA", "Alibaba Group Holding Ltd"))]


def calls_in(sentence, price=100.0, cap=1e12):
    al = X.build_aliases(CALL_SECS)
    out = X.analyze_video({"title": sentence, "description": ""}, al, set(), {s["id"]: {"market": s["market"], "price": price, "market_cap": cap, "currency": "USD"} for s in CALL_SECS})
    return {k: v["tone"] for k, v in out.items() if v["tone"] in ("positive", "negative", "mixed")}


def test_a_call_is_a_rating_plain_advice_or_a_price_target_for_that_very_share():
    calls = {"Morgan Stanley upgrades Nvidia to overweight": ("US:NVDA", "positive"), "UBS upgrades Nvidia, citing strong guidance": ("US:NVDA", "positive"),
             "Nvidia downgraded to underperform at BofA": ("US:NVDA", "negative"), "Jefferies reiterates outperform on Broadcom": ("US:AVGO", "positive"),
             "Barclays' Adam Seiden raised his recommendation on Caterpillar to overweight, citing a long cycle": ("US:CAT", "positive"),
             "Tune in to find out why Broadcom is still a buy even after Morningstar lowered its fair value estimate on stock": ("US:AVGO", "positive"),
             "He explains what would bring him back, and why he would rather buy Broadcom.": ("US:AVGO", "positive"), "Microsoft or not, Nike is not a buy here": ("US:NKE", "negative"),
             "Micron downgraded by Bernstein on expected DRAM chip pricing peak": ("US:MU", "negative"), "Why I'm Buying Tesla While Others Sell": ("US:TSLA", "positive"),
             "Bonus Episode: Why Broadcom Stock Is Worth $150": ("US:AVGO", "positive"), "Our $60 fair value on Nvidia": ("US:NVDA", "negative")}
    for s, (sid, want) in calls.items():
        assert calls_in(s) == {sid: want}, s


def test_what_stood_in_the_lists_of_december_2026_and_is_no_call():
    for s in ("Nvidia has more downside than upside potential, says Seaport's Jay Goldberg", "Vietnam will also buy 20 Boeing jets and spend billions on US agriculture.",
              "Strategy spent about $402 million buying Bitcoin between October 1 and December 13", "Google says its latest cyber model outperforms competition from Anthropic and OpenAI",
              "Google tells Android app developers to upgrade encryption", "Meera Chandan of JPMorgan examines the dollar’s bullish trend.", "The latest takeover approach from Altria Group and Japan Tobacco significantly undervalued it.",
              "Plus, how China could respond to U.S. chip curbs, three undervalued dividend stocks and what’s next for Moderna", "The rest of Sozzi's list: Micron's quarter and Amazon's chip buying", "Accenture & AI Consulting Opportunities",
              "Boeing Co. secured an order for 16 widebody jets from Taiwan’s Eva Airways Corp. in a deal valued at $6.8 billion", "Tesla's car and energy businesses may be worth $80 a share, an analyst says",
              "Nvidia debt downgraded, Nasdaq drops 1%", "What Nvidia's credit rating downgrade means for OpenAI", "Wall St falls on chip-export curbs, Nvidia downgrade", "S&P Downgrades Nvidia to AA-, Warns It May Go Lower", "S&P downgrades Nvidia, citing governance",
              "Goldman to Top US Equity Sale Ranks as Fees Fall Short of Record", "Pfizer’s 2027 guidance that fell short of Wall Street’s expectations.", "Why Nike may need to sell fewer Jordans", "BMO's Simeon Siegel on why Nike cannot sell more",
              "Tune in to find out if Marvell Technology remains a buy after earnings, why Morningstar downgraded its fair value estimate on Dell’s stock", "JPMorgan writes in a note downgrading another company to underweight"):
        assert calls_in(s, cap=1.3e11) == {}, s
    # and what older tests knew
    for s in ("with bullish forecasts from AI chip designer Broadcom lifting investor confidence.", "Broadcom upgrades its full-year revenue forecast", "Fitch upgrades Alibaba to A+", "Nvidia is expected to underperform the market",
              "Nvidia downgraded to hold", "Is Nvidia a buy?", "Dan Ives Raises His SpaceX Stock Price Target to $250 and Still Expects a Tesla Merger in 2027", "Nvidia price target cut to $190 as risks grow", "Prediction: Nvidia stock is worth $300 by 2035",
              "His Dell Shares Are Worth About $80 billion", "32 Years Ago, Warren Buffett Explained Why He Wouldn't Buy Nike Stock."):
        assert calls_in(s) == {}, s


def test_archived_calls_are_read_again_in_their_own_words():
    al = X.build_aliases(CALL_SECS)
    prices = {s["id"]: {"market": s["market"], "price": 100.0, "market_cap": 1e12} for s in CALL_SECS if s["id"] != "US:MO"}
    row = lambda v, sid, tone, words, up, ev, kind="news": {"video_id": v, "id": sid, "kind": kind, "tone": tone, "words": words, "upside": up, "stated": None if up is None else 100 * (1 + up), "whole": False, "evidence": ev, "title": "Market wrap"}
    arch = pd.DataFrame([
        row("n1", "US:AVGO", "positive", "bullish", None, "with bullish forecasts from AI chip designer Broadcom"), row("n2", "US:NVDA", "positive", "upgrades|bullish", None, "UBS upgrades Nvidia, bullish on data centers"),
        row("n3", "US:BABA", "positive", "upgrades", None, "Fitch upgrades Alibaba to A+"), row("n4", "US:MU", "positive", "", 0.4, "Micron price target $200"),
        row("v5", "US:TSLA", "positive", "bullish", None, "I'm bullish on Tesla", "video"), row("v6", "US:TSLA", "negative", "", -0.8, "Tesla's car and energy businesses may be worth $80 a share", "video"),
        row("v7", "US:MO", "positive", "bullish", None, "bullish on Altria", "video"), row("v8", "US:NVDA", "neutral", "", None, "Nvidia opens an office", "video")])
    out = X.recheck_calls(arch, al, prices).set_index("video_id")
    assert out["tone"].to_dict() == {"n1": "neutral", "n2": "positive", "n3": "neutral", "n4": "positive", "v5": "neutral", "v6": "neutral", "v7": "positive", "v8": "neutral"}      # v7 isn't in tonight's universe
    assert out.loc["n2", "words"] == "upgrades" and out.loc["n4", "upside"] == 0.4 and pd.isna(out.loc["v6", "upside"]) and pd.isna(out.loc["v6", "stated"])


def test_factor_words_in_english_and_chinese():
    f = X.factors_in("Nvidia beats earnings estimates as AI chip demand surges; shares jump to a record high")
    assert set(f) == {"results", "growth", "theme", "price_action"} and "earnings" in f["results"]
    z = X.factors_in("騰訊業績勝預期，大行上調目標價，估值吸引")
    assert set(z) == {"results", "valuation", "analyst_calls"}
    assert X.factors_in("Fed signals rate cuts as inflation cools") == {"macro": ["Fed", "rate cuts", "inflation"]}


def test_factor_tally_counts_each_video_once_with_exact_quotes():
    arch = pd.DataFrame([
        {"video_id": "v1", "id": "US:NVDA", "channel": "A", "published": "2026-12-01", "title": "Nvidia earnings preview",
         "evidence": "Nvidia earnings could beat; valuation still high", "kind": "video"},
        {"video_id": "v1", "id": "US:AMD", "channel": "A", "published": "2026-12-01", "title": "Nvidia earnings preview",
         "evidence": "AMD earnings next week", "kind": "video"},
        {"video_id": "n2", "id": "US:AAPL", "channel": "B", "published": "2026-12-05", "title": "Apple shares fell after tariffs",
         "evidence": "Apple shares fell after tariffs", "kind": "news", "url": "https://www.example.com/a"},
        {"video_id": "v3", "id": "US:NVDA", "channel": "C", "published": "2026-10-01", "title": "Old video on valuation",
         "evidence": "valuation", "kind": "video"}])
    t = X.factor_tally(arch, since="2026-11-11")
    by = {r["key"]: r for r in t["factors"]}
    assert t["n_items"] == 2
    assert by["results"]["n_items"] == 1 and by["results"]["n_securities"] == 2 and by["results"]["share"] == 0.5
    assert by["macro"]["examples"][0]["quote"] == "Apple shares fell after tariffs"      # word for word
    assert "valuation" in by and by["valuation"]["n_items"] == 1                           # the October video is too old
    assert X.factor_tally(arch)["n_items"] == 3
    assert X.security_factors(arch[arch["id"] == "US:NVDA"])[0] == "valuation"


def test_consensus_weighs_sources_by_their_measured_record():
    import math
    rec = {"Good": {"positive": {"1m": {"n": 40, "hit_rate": 0.7}}},
           "Bad": {"negative": {"1m": {"n": 30, "hit_rate": 0.3}}}}
    p, n = X.source_accuracy(rec, "Good", "positive")
    assert n == 40 and abs(p - (28 + 10) / 60) < 1e-12                 # beta-binomial posterior mean
    assert X.source_accuracy(rec, "Nobody", "positive") == (0.5, 0)
    c = X.consensus([("Good", "positive"), ("Bad", "negative"), ("New", "positive")], rec)
    pg, pb = 38 / 60, (9 + 10) / 50
    logit = math.log(pg / (1 - pg)) - math.log(pb / (1 - pb))           # a wrong-way source's "sell" counts as a mild "buy"
    assert abs(c["log_odds"] - logit) < 1e-12 and abs(c["p_beat_market"] - 1 / (1 + math.exp(-logit))) < 1e-12
    assert c["proven_sources"] == 2 and c["n_calls"] == 3
    assert X.consensus([("New", "positive")], {})["p_beat_market"] == 0.5   # unproven: no information
    assert X.consensus([("New", "neutral")], {}) == {"n_calls": 0}


def test_factor_groups_count_each_item_once_and_skip_ambiguous_words():
    arch = pd.DataFrame([
        {"video_id": "v1", "id": "US:NVDA", "channel": "A", "published": "2026-12-01", "title": "AI boom: Nvidia CEO interview",
         "evidence": "AI demand", "kind": "video"},
        {"video_id": "v2", "id": "US:COST", "channel": "B", "published": "2026-12-02", "title": "Costco COST looks cheap on valuation",
         "evidence": "Costco COST looks cheap on valuation", "kind": "video"}])
    t = X.factor_tally(arch)
    assert t["groups"] == {"research": 0.5, "attention": 0.5}             # v1 has two attention topics, counted once
    assert "profitability" not in X.factors_in("Costco COST, Tesla TSLA")   # a ticker is not a topic
    assert X.factors_in("Netanyahu wins a Knesset confidence vote") == {}
    assert "results" not in X.factors_in("China's economic outlook; Reuters reported")


def lists_of(tmp_path, rows, price, secs=(("HK:3759", "PHARMARON", "HK"), ("US:AVGO", "Broadcom Inc.", "US"), ("US:TSLA", "Tesla, Inc.", "US")), today=None):
    """experts.json from an archive only (no feed answers)."""
    from datetime import date

    class Silent:
        def get(self, *a, **k):
            return None
    res = [{"id": i, "symbol": i[3:], "name": n, "market": m, "price": price[i], "currency": "HKD" if m == "HK" else "USD", "market_cap": 1e12, "scorecard": {"rating": "Hold", "score": 50}, "is_etf": False} for i, n, m in secs if i in price]
    (tmp_path / "experts").mkdir(exist_ok=True)
    pd.DataFrame([{"in_title": True, "title": "Market wrap", "whole": False, "words": "", "url": "https://www.youtube.com/watch?v=" + r["video_id"], "kind": "video", **r} for r in rows]).to_csv(tmp_path / "experts" / "mentions.csv.gz", index=False, compression="gzip")
    out = X.run(Silent(), res, {}, {}, tmp_path, today=today or date(2026, 12, 25))
    return out["securities"], pd.read_csv(tmp_path / "experts" / "mentions.csv.gz").set_index("video_id")


def test_a_target_closer_than_10_percent_is_no_call(tmp_path):
    """The page's own rule. 首望 ("first target") only announces a target: HK:3759 stood under "What the experts recommend buying" with +7%."""
    row = lambda v, ev, up, stated, sid="HK:3759", ch="etnet", day="2026-12-08": {"video_id": v, "channel": ch, "id": sid, "tone": "positive", "published": day, "evidence": ev, "upside": up, "stated": stated}
    s, _ = lists_of(tmp_path, [row("a", "康龍化成(03759)首望40元", .0747, 40.0)], {"HK:3759": 37.2})
    v = s["HK:3759"]["videos"][0]
    assert s["HK:3759"]["positive"] == 0 and v["tone"] == "neutral" and v["stated"] == 40.0 and abs(v["upside"] - .0753) < 1e-3
    s, _ = lists_of(tmp_path, [row("a", "康龍化成(03759)首望40元", .0747, 40.0)], {"HK:3759": 34.0})      # far enough: a call
    assert s["HK:3759"]["positive"] == 1
    # the price has come close to the value since: no call for the lists any more, still one for the record of that night
    s, arch = lists_of(tmp_path, [row("b", "Why Broadcom Stock Is Worth $650", .63, 650.0, "US:AVGO", "Morningstar, Inc.")], {"US:AVGO": 620.0})
    assert s["US:AVGO"]["positive"] == 0 and arch.loc["b", "tone"] == "positive" and arch.loc["b", "upside"] == .63
    # plain advice counts without a target
    s, _ = lists_of(tmp_path, [row("a", "中芯(00981)可待51元吸納", None, None, "HK:0981")], {"HK:0981": 44.0}, (("HK:0981", "SMIC", "HK"),))
    assert s["HK:0981"]["positive"] == 1


def test_an_older_value_is_dropped_when_its_source_says_it_changed_it(tmp_path):
    """Morningstar's $650 of Dec 7 was shown as +63% although its newer video of Dec 14 says that the estimate was lowered."""
    old = {"video_id": "a", "channel": "Morningstar, Inc.", "id": "US:AVGO", "tone": "positive", "published": "2026-12-07", "evidence": "Bonus Episode: Why Broadcom Stock Is Worth $650", "upside": .63, "stated": 650.0}
    new = {**old, "video_id": "b", "published": "2026-12-14", "upside": None, "stated": None, "words": "buy",
           "evidence": "Tune in to find out why Broadcom is still a buy even after Morningstar lowered its fair value estimate on stock, why we didn’t change our fair values on Tesla after merger talks broke down"}
    P = {"US:AVGO": 398.0, "US:TSLA": 400.0}
    s, arch = lists_of(tmp_path, [old, new], P)
    v = {x["published"]: x for x in s["US:AVGO"]["videos"]}
    assert v["2026-12-07"]["upside"] is None and "stated" not in v["2026-12-07"] and v["2026-12-07"]["tone"] == "neutral"
    assert v["2026-12-14"]["tone"] == "positive" and s["US:AVGO"]["positive"] == 1            # "still a buy" stays
    assert arch.loc["a", "stated"] == 650.0                                                    # the archive keeps what was said
    for change in ({"published": "2026-12-01"}, {"channel": "Another"}, {"evidence": "Why Broadcom is still a buy"}, {"evidence": "Did Morningstar lower its fair value estimate on Broadcom?"},
                   {"evidence": "Why Broadcom is still a buy, and why Morningstar lowered its fair value estimate on Tesla"}):
        s, _ = lists_of(tmp_path, [old, {**new, **change}], P)
        assert any(x.get("stated") == 650.0 for x in s["US:AVGO"]["videos"]), change
    al = X.build_aliases(CALL_SECS)

    def changed(t, sid):
        n = X.find_mentions(t, al)
        return X.value_changed(X.marked(t, [(a, b) for i, a, b in n if i == sid], [(a, b) for i, a, b in n if i != sid]))
    assert changed(new["evidence"], "US:AVGO") and not changed(new["evidence"], "US:TSLA")
    # a newsroom reports many analysts: only the same firm's change counts
    news = {**old, "kind": "news", "channel": "Reuters", "evidence": "Citi raises Broadcom price target to $650"}
    for firm, kept in (("Goldman Sachs", True), ("Citi", False)):
        s, _ = lists_of(tmp_path, [news, {**news, "video_id": "b", "published": "2026-12-14", "upside": None, "stated": None, "evidence": f"{firm} cuts Broadcom price target after results"}], P)
        assert any(x.get("stated") == 650.0 for x in s["US:AVGO"]["videos"]) == kept, firm
