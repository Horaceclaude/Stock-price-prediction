"""What the free news sources give for every security: terms, number of items, how far back, and the headlines themselves (packed
into the job's log, to test the news rules on them). Run by hand from the "Diagnose data" workflow (what: sources). Paced, with the
honest User-Agent."""
from __future__ import annotations

import base64
import json
import re
import sys
import time
import zlib
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from engine import config  # noqa: E402
from engine.data.news import _text  # noqa: E402

UA = {"User-Agent": config.USER_AGENT, "Accept": "*/*"}
S = requests.Session()
S.headers.update(UA)


def ask(url, params=None, timeout=25):
    try:
        return S.get(url, params=params, timeout=timeout)
    except requests.RequestException as exc:
        print(f"   {url}: {type(exc).__name__} {str(exc)[:160]}")
        return None


def words(html):
    return _text(re.sub(r"(?is)<(script|style).*?</\1>", " ", html))


def items(xml):
    out = []
    for it in re.findall(r"(?s)<item>(.*?)</item>", xml):
        g = lambda k: _text(re.sub(r"<!\[CDATA\[(.*?)\]\]>", r"\1", (re.search(rf"(?s)<{k}[^>]*>(.*?)</{k}>", it) or [None, ""])[1], flags=re.S))  # noqa: E731
        out.append({"t": g("title"), "d": g("pubDate"), "u": g("link"), "s": g("description"), "c": g("content:encoded"), "cat": len(re.findall("<category", it))})
    return out


def pack(name, data):
    b = base64.b64encode(zlib.compress(json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode(), 9)).decode()
    for i in range(0, len(b), 4000):
        print(f"@@{name} {b[i:i + 4000]}")


def main():
    root = requests.get("https://raw.githubusercontent.com/Horaceclaude/Stock-price-prediction/data/site_data/index.json", timeout=60).json()
    for name, url, pat in (("defenseworld robots", "https://www.defenseworld.net/robots.txt", ""), ("marketbeat robots", "https://www.marketbeat.com/robots.txt", ""),
                           ("yahoo feeds robots", "https://feeds.finance.yahoo.com/robots.txt", ""), ("investing robots", "https://www.investing.com/robots.txt", "rss"),
                           ("investing rss terms", "https://www.investing.com/webmaster-tools/rss", "RSS"), ("marketbeat terms", "https://www.marketbeat.com/terms-of-service/", "RSS|syndicat|automated|scrap"),
                           ("defenseworld terms", "https://www.defenseworld.net/terms-of-service", "RSS|syndicat|automated|scrap"), ("defenseworld privacy", "https://www.defenseworld.net/", "Terms|Privacy")):
        r = ask(url)
        time.sleep(1)
        if r is None:
            continue
        w = r.text if url.endswith("robots.txt") else words(r.text)
        print(f"\n### {name}: HTTP {r.status_code}, {len(r.content)} bytes")
        if url.endswith("robots.txt"):
            print("\n".join(x for x in w.splitlines() if not pat or re.search(pat, x, re.I) or x.lower().startswith("user-agent: *"))[:1500])
        else:
            for m in list(re.finditer(pat, w))[:12]:
                print("   ...", w[max(0, m.start() - 250):m.end() + 350])
    for name, url in (("dw1", "https://www.defenseworld.net/feed"), ("dw2", "https://www.defenseworld.net/feed?paged=2"), ("dw3", "https://www.defenseworld.net/feed/?paged=10"),
                      ("dws", "https://www.defenseworld.net/?s=CEG&feed=rss2"), ("dwt", "https://www.defenseworld.net/search/NYSE%3AKKR/feed/rss2/"),
                      ("inv", "https://www.investing.com/rss/news_1061.rss"), ("inv25", "https://www.investing.com/rss/news_25.rss"), ("mb", "https://www.marketbeat.com/feed/")):
        t = time.time()
        r = ask(url, timeout=60)
        if r is not None:
            xs = items(r.text)
            print(f"\n### {name}: HTTP {r.status_code}, {len(r.content)} bytes, {time.time() - t:.1f} s, items {len(xs)}" + (f", newest {xs[0]['d']}, oldest {xs[-1]['d']}" if xs else ""))
            for x in xs[:4]:
                print("   ", x["t"][:200], "|", x["d"])
            for x in xs:
                x["c"] = x["c"][:6000]
            pack(name, xs[:120])
        time.sleep(2)
    # every security's own feed: up to 4 requests a second
    ids = [(r["id"], (r.get("y") or r["s"]).replace(".", "-") if r["m"] == "US" else f"{int(r['s']):04d}.HK") for r in root if r["m"] == "US" or r.get("t") != "ETF"]
    t0, out, bad = time.time(), {}, {}

    def one(k):
        i, (sid, sym) = k
        time.sleep(max(0, t0 + i * 0.3 - time.time()))
        r = ask("https://feeds.finance.yahoo.com/rss/2.0/headline", {"s": sym, "region": "US", "lang": "en-US"})
        if r is None or r.status_code != 200:
            bad[sid] = r.status_code if r is not None else "none"
            return
        out[sid] = [[x["t"], x["d"], x["u"], x["s"][:500]] for x in items(r.text)]
    with ThreadPoolExecutor(6) as pool:
        list(pool.map(one, enumerate(ids)))
    print(f"\n### yahoo feeds: {len(out)} of {len(ids)} read in {time.time() - t0:.0f} s, not read {len(bad)}: {list(bad.items())[:10]}; with items: {sum(1 for v in out.values() if v)}")
    pack("yh", out)


if __name__ == "__main__":
    main()
