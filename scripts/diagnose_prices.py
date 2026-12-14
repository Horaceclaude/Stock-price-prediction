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

syms = sys.argv[1:] or ["0700.HK", "0005.HK", "AAPL"]
s = requests.Session()
H = {"User-Agent": config.USER_AGENT, "Accept": "*/*"}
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
