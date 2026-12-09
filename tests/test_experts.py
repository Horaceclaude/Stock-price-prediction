"""Expert videos: feed parsing, recognising securities, tone rules, stated values and the after-mention record."""
import numpy as np
import pandas as pd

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
        return set(X.analyse_video({"title": title, "description": ""}, al, set(), info))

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
    m = X.analyse_video(v, al, set(), info)
    assert m["US:AVGO"]["tone"] == "positive" and abs(m["US:AVGO"]["value"]["upside"] - (650 / 300 - 1)) < 1e-9
    v = {"title": "Funds keep buying, but Nvidia faces scrutiny", "description": ""}
    assert X.analyse_video(v, al, set(), info)["US:NVDA"]["tone"] == "neutral"   # 'buying' belongs to another clause
    assert X.analyse_video(v, al, {"US:NVDA"}, info) == {}                       # a channel's own company is skipped


def test_record_after_mentions():
    days = pd.bdate_range("2026-01-01", periods=120)
    stock = pd.Series(100 * np.exp(np.linspace(0, 0.2, 120)), index=days)       # rises
    index_ret = pd.Series(0.0001, index=days)                                   # market almost flat
    arch = pd.DataFrame([{"video_id": "x", "channel": "Ch", "published": "2026-01-01", "id": "US:A", "tone": "positive"}])
    rec = X.track_record(arch, {"US:A": stock}, {"US": np.exp(index_ret.cumsum())}, {"US:A": "US"})
    e = rec["Ch"]["positive"]["1m"]
    assert e["n"] == 1 and e["mean_excess"] > 0 and e["hit_rate"] == 1.0
    assert rec["All channels"]["positive"]["3m"]["n"] == 1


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
    long = ", ".join(["markets were busy"] * 15) + ", Nvidia slipped after the report, " + ", ".join(["more news"] * 15)
    assert len(long) > 2 * X.EVIDENCE_CHARS and len(X.sentences("Daily wrap", long)) == 2   # one long sentence
    m = X.analyse_video({"title": "Daily wrap", "description": long}, al, set(), {"US:NVDA": {"market": "US", "price": 1.0}})
    ev = m["US:NVDA"]["evidence"]
    assert "Nvidia" in ev and ev.startswith("…") and ev.endswith("…") and len(ev) <= X.EVIDENCE_CHARS + 2
