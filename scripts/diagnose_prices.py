"""Temporary: what does the batch request answer for shares nobody has traded today? One request, printed without the price lists."""
import json
import sys
import time
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from engine import config  # noqa: E402

syms = "0700.HK,4336.HK,4333.HK,9638.HK,4335.HK,2596.HK,0247.HK,2299.HK,2252.HK,0853.HK"
r = requests.get("https://query1.finance.yahoo.com/v7/finance/spark", headers={"User-Agent": config.USER_AGENT, "Accept": "*/*"}, timeout=30,
                 params={"symbols": syms, "range": "1d", "interval": "1m", "includePrePost": "false", "indicators": "close", "includeTimestamps": "true"})
print("HTTP", r.status_code, "now", int(time.time()))
for x in ((r.json().get("spark") or {}).get("result") or []):
    for d in x.get("response") or [None]:
        d = d or {}
        meta = {k: v for k, v in (d.get("meta") or {}).items() if k not in ("tradingPeriods", "validRanges", "currentTradingPeriod")}
        q = ((d.get("indicators") or {}).get("quote") or [{}])[0]
        print(json.dumps({"symbol": x.get("symbol"), "keys": sorted(d), "points": len(d.get("timestamp") or []), "closes": len(q.get("close") or []), "last": (d.get("timestamp") or [None])[-1], "meta": meta}))
