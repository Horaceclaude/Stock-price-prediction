"""Why does a daily price history lack the latest close? For a few symbols, prints the last bars Yahoo's chart
endpoint returns for different forms of the same request, the response's cache headers, the trading period it
reports and what the engine's parser keeps. Run on GitHub ("Diagnose data" workflow, what = prices); 3 requests per
symbol, paced."""
import sys
import time
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from engine import config  # noqa: E402
from engine.data.prices import CHART, _parse_chart  # noqa: E402

args = sys.argv[1:]
SPARK_MODE = bool(args) and args[0] == "spark"
syms = (args[1:] if SPARK_MODE else args) or ["0700.HK", "0005.HK", "AAPL"]
s = requests.Session()
H = {"User-Agent": config.PLAIN_AGENT, "Accept": "*/*"}          # honest and general: no name, address or project
now = int(time.time())
forms = {
    "engine form (period2 = next midnight UTC)": {"period1": "0", "period2": str((now // 86400 + 1) * 86400), "interval": "1d", "events": "div,split"},
    "period2 = now": {"period1": "0", "period2": str(now), "interval": "1d", "events": "div,split"},
    "range 5d": {"range": "5d", "interval": "1d"},
}
fmt = lambda t: time.strftime("%Y-%m-%d %H:%M", time.gmtime(t)) if t else None  # noqa: E731
for sym in syms:
    for name, params in forms.items():
        r = s.get(CHART.format(symbol=sym), params=params, headers=H, timeout=30)
        j = r.json() if r.ok else None
        res = ((j or {}).get("chart") or {}).get("result") or [{}]
        meta, ts = res[0].get("meta") or {}, res[0].get("timestamp") or []
        q = ((res[0].get("indicators") or {}).get("quote") or [{}])[0]
        last = [(fmt(t), c) for t, c in zip(ts[-3:], (q.get("close") or [])[-3:])]
        df = _parse_chart(j) if j else None
        reg = (meta.get("currentTradingPeriod") or {}).get("regular") or {}
        print(f"{sym} | {name} | HTTP {r.status_code} | cache-control {r.headers.get('cache-control')} age {r.headers.get('age')}"
              f" | last bars (UTC) {last} | parser keeps up to {None if df is None else df.index[-1].date()}"
              f" | regular period {fmt(reg.get('start'))} - {fmt(reg.get('end'))} | regularMarketTime {fmt(meta.get('regularMarketTime'))}",
              flush=True)
        time.sleep(1.5)


if SPARK_MODE:
    # which forms of the batch (spark) request return extended-hours prices
    forms = [("v8 spark", "https://query1.finance.yahoo.com/v8/finance/spark", p) for p in (
        {"range": "1d", "interval": "1m"}, {"range": "1d", "interval": "5m"},
        {"range": "1d", "interval": "1m", "includePrePost": "true"}, {"range": "1d", "interval": "5m", "includePrePost": "true"},
        {"range": "1d", "interval": "2m", "includePrePost": "true"})] + [
        ("v7 spark", "https://query1.finance.yahoo.com/v7/finance/spark", {"range": "1d", "interval": "5m", "includePrePost": "true", "indicators": "close", "includeTimestamps": "true"}),
        ("v8 chart", "https://query1.finance.yahoo.com/v8/finance/chart/" + syms[0], {"range": "1d", "interval": "5m", "includePrePost": "true"})]
    for name, url, params in forms:
        q = dict(params)
        if "chart" not in name:
            q["symbols"] = ",".join(syms)
        r = s.get(url, params=q, headers=H, timeout=30)
        body = r.text
        last = ""
        try:
            j = r.json()
            if "chart" in j:
                res = j["chart"]["result"][0]
                ts = res.get("timestamp") or []
                last = f"{len(ts)} points, last {fmt(ts[-1]) if ts else None}"
            else:
                d = j.get(syms[0]) or ((j.get("spark") or {}).get("result") or [{}])[0]
                if "response" in d:
                    d = d["response"][0]
                ts = d.get("timestamp") or []
                last = f"{len(ts)} points, last {fmt(ts[-1]) if ts else None}"
        except Exception as exc:  # noqa: BLE001
            last = f"not parsed: {exc}"
        print(f"SPARK {name} {params} | HTTP {r.status_code} | {last} | {body[:220]!r}", flush=True)
        if name == "v7 spark" and r.ok:
            for x in (r.json().get("spark") or {}).get("result") or []:
                rr = (x.get("response") or [{}])[0]
                ts = rr.get("timestamp") or []
                cl = (((rr.get("indicators") or {}).get("quote") or [{}])[0].get("close") or [])
                print(f"SPARK v7 per symbol {x.get('symbol')}: {len(ts)} points, first {fmt(ts[0]) if ts else None},"
                      f" last {fmt(ts[-1]) if ts else None}, last close {cl[-1] if cl else None},"
                      f" prev {(rr.get('meta') or {}).get('chartPreviousClose')}, gmtoffset {(rr.get('meta') or {}).get('gmtoffset')}", flush=True)
        time.sleep(1.5)
