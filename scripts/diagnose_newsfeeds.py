"""Which news sources answer GitHub's machines, and how many headlines name our stocks and funds? Run by hand from the "Diagnose data"
workflow (what: feedtest). One request per feed, and a sample of GDELT's public article list. It prints numbers and changes nothing."""
from __future__ import annotations

import gzip
import json
import re
import sys
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import live_prices as LP  # noqa: E402
from engine import names as NM  # noqa: E402

H = {"User-Agent": "news-headline-reader/1.0", "Accept": "*/*"}          # honest and general: no name, address or project
FEEDS = {
    "GDELT 15-minute feed": "https://data.gdeltproject.org/gdeltv3/gal/feed.rss",
    "PR Newswire": "https://www.prnewswire.com/rss/news-releases-list.rss",
    "PR Newswire finance": "https://www.prnewswire.com/rss/financial-services-latest-news/financial-services-latest-news-list.rss",
    "GlobeNewswire public companies": "https://www.globenewswire.com/RssFeed/orgclass/1/feedTitle/GlobeNewswire%20-%20News%20about%20Public%20Companies",
    "GlobeNewswire earnings": "https://www.globenewswire.com/RssFeed/subjectcode/13-Earnings%20Releases%20And%20Operating%20Results/feedTitle/GlobeNewswire%20-%20Earnings%20Releases%20And%20Operating%20Results",
    "Business Wire": "https://feed.businesswire.com/rss/home/?rss=G1QFDERJXkJeGVtRWA==",
    "HK government finance EN": "https://www.news.gov.hk/en/categories/finance/html/articlelist.rss.xml",
    "HK government finance ZH": "https://www.news.gov.hk/tc/categories/finance/html/articlelist.rss.xml",
    "HK government press ZH": "https://www.info.gov.hk/gia/rss/general_zh.xml",
    "FDA": "https://www.fda.gov/about-fda/contact-fda/stay-informed/rss-feeds/press-releases/rss.xml",
    "FTC": "https://www.ftc.gov/feeds/press-release.xml",
    "Justice Department": "https://www.justice.gov/news/rss?type=press_release&m=1",
    "Federal Reserve": "https://www.federalreserve.gov/feeds/press_all.xml",
    "SCMP Tech": "https://www.scmp.com/rss/36/feed",
    "SCMP Banking & Finance": "https://www.scmp.com/rss/11/feed",
    "SCMP China": "https://www.scmp.com/rss/4/feed",
    "BBC Business": "https://feeds.bbci.co.uk/news/business/rss.xml",
    "hket finance": "https://www.hket.com/rss/finance",
    "ETF Trends": "https://www.etftrends.com/feed",
    "YouTube Schwab Network": "https://www.youtube.com/feeds/videos.xml?channel_id=UCqoSrYgusd8ZddtMoWhjHYA",
    "YouTube Reuters": "https://www.youtube.com/feeds/videos.xml?channel_id=UChqUTb7kYRX8-EiaN3XFrSQ",
    "YouTube TVB News": "https://www.youtube.com/feeds/videos.xml?channel_id=UC_ifDTtFAcsj-wJ5JfM27CQ",
}


def feed(name, url):
    t = time.time()
    try:
        r = requests.get(url, headers=H, timeout=25)
    except requests.RequestException as exc:
        return f"{name}: {type(exc).__name__}"
    x = r.text
    items = re.findall(r"(?s)<(?:item|entry)[ >].*?</(?:item|entry)>", x)
    title = [re.sub(r"<!\[CDATA\[|\]\]>|<[^>]+>", "", m).strip()[:90] for m in re.findall(r"(?s)<title[^>]*>(.*?)</title>", " ".join(items[:3]))]
    when = re.findall(r"<(?:pubDate|published|updated|dc:date)>(.*?)<", " ".join(items))
    return f"{name}: HTTP {r.status_code}, {len(r.content)} bytes, {len(items)} items, {time.time() - t:.1f} s, first {when[:1]} last {when[-1:]} {title}"


def gal(at):
    url = f"https://data.gdeltproject.org/gdeltv3/gal/{at:%Y%m%d%H%M}00.gal.json.gz"
    try:
        r = requests.get(url, headers=H, timeout=40)
        if r.status_code != 200:
            return at, r.status_code, 0, []
        rows = [json.loads(x) for x in gzip.decompress(r.content).decode("utf-8", "replace").splitlines() if x.strip()]
        return at, 200, len(r.content), rows
    except (requests.RequestException, ValueError, OSError) as exc:
        return at, type(exc).__name__, 0, []


def main():
    now = datetime.now(timezone.utc)
    print("now", now.isoformat(timespec="seconds"))
    for k, u in FEEDS.items():
        print(feed(k, u), flush=True)
    base = LP.site_data_url()
    index = requests.get(base.rstrip("/") + "/index.json", timeout=60).json()
    al = NM.build_aliases([{"id": r["id"], "symbol": r["s"], "name": r["n"], "market": r["m"], "is_etf": r.get("t") == "ETF"} for r in index])
    kind = {r["id"]: r["m"] + (" fund" if r.get("t") == "ETF" else " stock") for r in index}
    # the last 30 minutes in full, and every 12th minute of the 24 hours before
    last = now.replace(second=0, microsecond=0) - timedelta(minutes=5)
    full, part = [last - timedelta(minutes=k) for k in range(30)], [last - timedelta(minutes=30 + 12 * k) for k in range(120)]
    with ThreadPoolExecutor(4) as pool:
        got = list(pool.map(gal, full + part))
    print("GDELT files:", Counter(str(g[1]) for g in got), "| last 30 minutes:", [(f"{g[0]:%H:%M}", g[1], g[2], len(g[3])) for g in got[:30]])
    rows = [r for g in got for r in g[3]]
    if not rows:
        return
    print("fields:", sorted(rows[0]), "example:", json.dumps(rows[0], ensure_ascii=False)[:700])
    print("bytes of the sample:", sum(g[2] for g in got), "articles:", len(rows), "languages:", Counter(r.get("lang") for r in rows).most_common(12))
    t, hits, by, sites, seen, shown = time.time(), Counter(), Counter(), Counter(), set(), []
    for r in rows:
        title = (r.get("title") or "").strip()
        if r.get("lang") not in ("en", "zh", "zh-Hant", "zh-hant", "zh-tw", "ENGLISH", "CHINESE", None) or not title or title.lower() in seen:
            continue
        seen.add(title.lower())
        named = {sid for sid, a, b in NM.find_mentions(NM.norm(title), al)}
        for sid in named:
            hits[sid] += 1
            by[kind[sid]] += 1
        if named:
            sites[r.get("domain")] += 1
            shown.append((r.get("domain"), title[:130], sorted(named)[:4]))
    print(f"different English or Chinese titles: {len(seen)}, naming one of ours: {len(shown)}, {time.time() - t:.1f} s")
    print("matches per kind:", dict(by), "| names with a match:", dict(Counter(kind[s] for s in hits)), "| most:", hits.most_common(25))
    print("sites:", sites.most_common(60))
    for x in shown[::max(1, len(shown) // 120)][:120]:
        print("  ", x)


if __name__ == "__main__":
    main()
