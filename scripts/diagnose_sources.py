"""Which free sources answer GitHub's servers, and how: bigger price batches, and lists of analyst actions and headlines.
Run by hand from the "Diagnose data" workflow (what: sources). One polite request per address, with the honest User-Agent."""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from engine import config  # noqa: E402

UA = {"User-Agent": config.USER_AGENT, "Accept": "*/*"}


def show(name, url, params=None, n=700):
    t = time.time()
    try:
        r = requests.get(url, params=params, headers=UA, timeout=25)
        body = r.text
        print(f"\n### {name}: HTTP {r.status_code}, {len(r.content)} bytes, {time.time() - t:.1f} s, {r.headers.get('content-type')}\n{body[:n]}")
        return r
    except requests.RequestException as exc:
        print(f"\n### {name}: {type(exc).__name__} {str(exc)[:200]}")
        return None
    finally:
        time.sleep(1.2)


def main():
    root = json.loads(requests.get("https://horaceclaude.github.io/Stock-price-prediction/data/index.json", timeout=60).text)
    us = [(r.get("y") or r["s"]).replace(".", "-") for r in root if r["m"] == "US"]
    for path in ("v7", "v8"):
        for size in (20, 40, 100, 200):
            t = time.time()
            r = requests.get(f"https://query1.finance.yahoo.com/{path}/finance/spark", headers=UA, timeout=40,
                             params={"symbols": ",".join(us[:size]), "range": "1d", "interval": "1m", "includePrePost": "false", "indicators": "close", "includeTimestamps": "true"})
            try:
                j = r.json()
                got = len((j.get("spark") or {}).get("result") or []) if "spark" in j else len(j)
            except ValueError:
                got = r.text[:200]
            print(f"{path} spark, {size} symbols: HTTP {r.status_code}, {len(r.content)} bytes, {time.time() - t:.1f} s, securities in the answer: {got}")
            time.sleep(1.2)
    show("yahoo quoteSummary upgrades", "https://query2.finance.yahoo.com/v10/finance/quoteSummary/AAPL", {"modules": "upgradeDowngradeHistory"})
    show("yahoo rss one", "https://feeds.finance.yahoo.com/rss/2.0/headline", {"s": "CEG", "region": "US", "lang": "en-US"}, 2500)
    show("yahoo rss many", "https://feeds.finance.yahoo.com/rss/2.0/headline", {"s": "CEG,APO,ZTS,KKR,HBAN", "region": "US", "lang": "en-US"}, 1500)
    show("yahoo rss hk", "https://feeds.finance.yahoo.com/rss/2.0/headline", {"s": "0700.HK", "region": "US", "lang": "en-US"}, 1500)
    show("yahoo search news", "https://query1.finance.yahoo.com/v1/finance/search", {"q": "CEG", "newsCount": "20", "quotesCount": "0"}, 1500)
    show("google news rss", "https://news.google.com/rss/search", {"q": '"Constellation Energy" ("price target" OR downgrade) when:14d', "hl": "en-US", "gl": "US", "ceid": "US:en"}, 2500)
    show("google news rss hk", "https://news.google.com/rss/search", {"q": '"Zai Lab" stock when:14d', "hl": "en-US", "gl": "US", "ceid": "US:en"}, 1200)
    show("nasdaq ratings", "https://api.nasdaq.com/api/analyst/CEG/ratings")
    show("nasdaq target", "https://api.nasdaq.com/api/analyst/CEG/targetprice")
    for name, url in (("marketbeat rss", "https://www.marketbeat.com/feed/"), ("benzinga ratings rss", "https://www.benzinga.com/analyst-ratings/downgrades/feed"),
                      ("benzinga pt rss", "https://www.benzinga.com/analyst-ratings/price-target/feed"), ("benzinga analyst feed", "https://www.benzinga.com/analyst-ratings/feed"),
                      ("investing analyst rss", "https://www.investing.com/rss/news_1061.rss"), ("investing stock news rss", "https://www.investing.com/rss/news_25.rss"),
                      ("defenseworld rss", "https://www.defenseworld.net/feed"), ("streetinsider", "https://www.streetinsider.com/freefeed.php?cid=3"),
                      ("streetinsider downgrades", "https://www.streetinsider.com/rss/cid=3"), ("gurufocus rss", "https://www.gurufocus.com/news/rss"),
                      ("seekingalpha", "https://seekingalpha.com/api/sa/combined/CEG.xml"), ("tipranks fly", "https://www.tipranks.com/news/the-fly/feed"),
                      ("247wallst", "https://247wallst.com/feed/"), ("stockanalysis ratings", "https://stockanalysis.com/api/symbol/s/CEG/ratings"),
                      ("cnbc quote", "https://quote.cnbc.com/quote-html-webservice/restQuote/symbolType/symbol?symbols=AAPL|CEG|700-HK&requestMethod=itv&noform=1&partnerId=2&fund=1&exthrs=1&output=json"),
                      ("cboe delayed", "https://cdn.cboe.com/api/global/delayed_quotes/quotes/AAPL.json"),
                      ("stooq batch", "https://stooq.com/q/l/?s=aapl.us+ceg.us+0700.hk&f=sd2t2ohlcv&h&e=csv")):
        show(name, url)


if __name__ == "__main__":
    main()
