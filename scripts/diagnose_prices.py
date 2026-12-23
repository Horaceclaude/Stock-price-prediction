"""Research (temporary branch): what the live job could get in one request besides prices (the day's real high, low and
volume), how old the prices are, and how fast the official company news of the day can be read. About 20 requests, paced."""
import json
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from engine import config  # noqa: E402

s = requests.Session()
H = {"User-Agent": config.USER_AGENT, "Accept": "*/*"}
fmt = lambda t: time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime(t)) if t else None  # noqa: E731
HK = ["0700.HK", "0005.HK", "9988.HK", "2800.HK", "0966.HK", "1810.HK", "3690.HK", "0939.HK", "0388.HK", "1299.HK",
      "0001.HK", "0002.HK", "0003.HK", "0006.HK", "0011.HK", "0012.HK", "0016.HK", "0017.HK", "0019.HK", "2618.HK"]
US = ["AAPL", "MSFT", "SPY", "VTV", "NVDA", "BRK-B", "KO", "PEP", "JPM", "XOM", "CCEP", "LLY", "SN", "BDX", "DGX", "TSM", "INFY", "PDD", "UBER", "QQQ"]


def show(name, url, params, syms):
    t0 = time.time()
    r = s.get(url, params=dict(params, symbols=",".join(syms)) if syms else params, headers=H, timeout=40)
    took = time.time() - t0
    now = time.time()
    try:
        j = r.json()
    except ValueError:
        print(f"## {name}: HTTP {r.status_code}, not JSON: {r.text[:200]!r}", flush=True)
        time.sleep(1.5)
        return
    res = (j.get("spark") or {}).get("result") if isinstance(j.get("spark"), dict) else None
    print(f"## {name}: HTTP {r.status_code}, {len(r.content)} bytes, {took:.1f}s, now {fmt(now)}", flush=True)
    if res is None and "spark" in j:
        print("   ", json.dumps(j)[:400])
    rows = [(x.get("symbol"), (x.get("response") or [{}])[0]) for x in res] if res else [(k, v) for k, v in j.items() if isinstance(v, dict)]
    for i, (sym, x) in enumerate(rows):
        meta = x.get("meta") or x
        ts = x.get("timestamp") or []
        ind = x.get("indicators") or {}
        q = (ind.get("quote") or [{}])[0]
        if i == 0:
            print("    keys of the answer:", sorted(k for k in x if k != "meta"), "| quote keys:", sorted(q), "| meta keys:", sorted(k for k, v in meta.items() if not isinstance(v, list))[:60])
        if i < 4 or i == len(rows) - 1:
            rt = meta.get("regularMarketTime")
            print(f"    {sym}: points {len(ts)}, first {fmt(ts[0]) if ts else None}, last {fmt(ts[-1]) if ts else None}; regularMarketTime {fmt(rt)} ({(now - rt) / 60:.1f} min old)" if rt else f"    {sym}: points {len(ts)}",
                  "| price", meta.get("regularMarketPrice"), "high", meta.get("regularMarketDayHigh"), "low", meta.get("regularMarketDayLow"), "volume", meta.get("regularMarketVolume"),
                  "| sum of bar volumes", sum(v for v in q.get("volume") or [] if v), flush=True)
    time.sleep(1.5)


v7, v8 = "https://query1.finance.yahoo.com/v7/finance/spark", "https://query1.finance.yahoo.com/v8/finance/spark"
for who, syms in (("HK", HK), ("US", US)):
    show(f"{who} v7 spark 1m close", v7, {"range": "1d", "interval": "1m", "indicators": "close", "includeTimestamps": "true", "includePrePost": "false"}, syms)
    show(f"{who} v8 spark 1m", v8, {"range": "1d", "interval": "1m", "includePrePost": "false"}, syms)
show("HK v7 spark 1m close,volume", v7, {"range": "1d", "interval": "1m", "indicators": "close,volume", "includeTimestamps": "true", "includePrePost": "false"}, HK[:3])
show("HK v7 spark 1m no indicator named", v7, {"range": "1d", "interval": "1m", "includeTimestamps": "true", "includePrePost": "false"}, HK[:3])
show("HK v7 spark 1m volume", v7, {"range": "1d", "interval": "1m", "indicators": "volume", "includeTimestamps": "true", "includePrePost": "false"}, HK[:3])
show("US v7 spark hourly 730d", v7, {"range": "730d", "interval": "60m", "indicators": "close", "includeTimestamps": "true", "includePrePost": "false"}, US)
show("US v7 spark hourly 2y", v7, {"range": "2y", "interval": "1h", "indicators": "close", "includeTimestamps": "true", "includePrePost": "false"}, US[:5])
for sym in ("AAPL", "0700.HK"):
    r = s.get(f"https://query1.finance.yahoo.com/v8/finance/chart/{sym}", params={"range": "730d", "interval": "60m", "includePrePost": "false"}, headers=H, timeout=60)
    j = r.json() if r.ok else {}
    x = ((j.get("chart") or {}).get("result") or [{}])[0]
    q = ((x.get("indicators") or {}).get("quote") or [{}])[0]
    ts = x.get("timestamp") or []
    print(f"## chart hourly 730d {sym}: HTTP {r.status_code}, {len(r.content)} bytes, points {len(ts)}, first {fmt(ts[0]) if ts else None}, last {fmt(ts[-1]) if ts else None}, last volumes {(q.get('volume') or [])[-5:]}",
          {k: (x.get('meta') or {}).get(k) for k in ('regularMarketVolume', 'regularMarketDayHigh', 'regularMarketDayLow', 'regularMarketTime')}, flush=True)
    time.sleep(1.5)

# official company news: how many requests and how long for "what is new today"
hkt = datetime.now(timezone(timedelta(hours=8)))
for day in (hkt.date(),):
    d = day.strftime("%Y%m%d")
    for rng in ("4000", "200"):
        t0 = time.time()
        r = s.get("https://www1.hkexnews.hk/search/titleSearchServlet.do", headers=H, timeout=60, params={
            "sortDir": "0", "sortByOptions": "DateTime", "category": "0", "market": "SEHK", "stockId": "-1", "documentType": "-1", "fromDate": d, "toDate": d,
            "title": "", "searchType": "0", "t1code": "-2", "t2Gcode": "-2", "t2code": "-2", "rowRange": rng, "lang": "E"})
        j = r.json() if r.ok else {}
        rows = json.loads(j["result"]) if j.get("result") else []
        print(f"## HKEXnews search {d} rows {rng}: HTTP {r.status_code}, {len(r.content)} bytes, {time.time() - t0:.1f}s, {len(rows)} announcements, newest {rows[0].get('DATE_TIME') if rows else None}, now {hkt:%d/%m/%Y %H:%M} HKT",
              rows[0] if rows else "", flush=True)
        time.sleep(1)
for u in ("https://www1.hkexnews.hk/ncms/json/eds/lcisehk1relsde_1.json",):
    t0 = time.time()
    r = s.get(u, headers=H, timeout=30)
    print(f"## {u}: HTTP {r.status_code}, {len(r.content)} bytes, {time.time() - t0:.1f}s, {r.text[:900]!r}", flush=True)
    time.sleep(1)
if config.SEC_CONTACT_EMAIL:
    HS = {"User-Agent": f"StockPricePrediction/1.0 {config.SEC_CONTACT_EMAIL}", "Accept-Encoding": "gzip, deflate"}
    for typ in ("8-K", "6-K"):
        t0 = time.time()
        r = s.get("https://www.sec.gov/cgi-bin/browse-edgar", headers=HS, timeout=40, params={"action": "getcurrent", "type": typ, "company": "", "dateb": "", "owner": "include", "start": "0", "count": "100", "output": "atom"})
        i = r.text.find("<entry>")
        print(f"## SEC latest {typ}: HTTP {r.status_code}, {len(r.content)} bytes, {time.time() - t0:.1f}s, {r.text.count('<entry>')} entries, first: {r.text[i:i + 900]!r}", flush=True)
        time.sleep(1)
else:
    print("## no SEC contact address in this job")
import shutil, subprocess  # noqa: E402,E401
print("## node:", shutil.which("node"), subprocess.run(["node", "--version"], capture_output=True, text=True).stdout.strip() if shutil.which("node") else None)
