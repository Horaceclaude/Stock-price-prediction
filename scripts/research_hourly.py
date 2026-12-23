"""Research (temporary branch), not the website: about three years of hourly prices with volume for every security of one market,
to test whether the quick-trade score still works when it is worked out during the trading day instead of at the close.
One request per security to Yahoo's public chart endpoint, paced, with the site's honest User-Agent.

    python scripts/research_hourly.py US|HK store/site_data dips
"""
import json
import sys
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from engine.data.http import Http  # noqa: E402

CHART = "https://query1.finance.yahoo.com/v8/finance/chart/{}"
market, data, out = sys.argv[1], Path(sys.argv[2]), Path(sys.argv[3])
out.mkdir(parents=True, exist_ok=True)
rows = [r for r in json.loads((data / "index.json").read_text()) if r["m"] == market]
sym = [(r["id"], r.get("y") or r["s"].replace(".", "-")) for r in rows] + ([("_GSPC", "^GSPC")] if market == "US" else [("_HSI", "^HSI")])
http = Http(cache_dir=Path("hourly_cache"))
ids, start, T, C, REL, V, days = [], [0], [], [], {k: [] for k in ("open", "high", "low")}, [], {}
t0 = time.time()
missed = []
for n, (i, y) in enumerate(sym):
    j = http.get_json(CHART.format(y), {"interval": "60m", "range": "730d", "includePrePost": "false"}, cache=False, timeout=60, retries=2)
    try:
        r = j["chart"]["result"][0]
        q = r["indicators"]["quote"][0]
        t = np.array([x or 0 for x in r["timestamp"]], np.int64)
        a = {k: np.array([np.nan if x is None else x for x in q[k]], float) for k in ("open", "high", "low", "close", "volume")}
    except (KeyError, IndexError, TypeError):
        missed.append(i)
        continue
    ok = np.isfinite(a["close"]) & (a["close"] > 0) & (t > 0)
    if ok.sum() < 50:
        missed.append(i)
        continue
    c = a["close"][ok]
    ids.append(i)
    T.append(t[ok].astype(np.int32))
    C.append(c.astype(np.float32))
    for k in REL:
        x = (a[k][ok] / c - 1) * 1e4
        x[~np.isfinite(x)] = 0
        REL[k].append(np.clip(np.round(x), -32000, 32000).astype(np.int16))
    V.append(np.nan_to_num(a["volume"][ok]).astype(np.float32))
    start.append(start[-1] + int(ok.sum()))
    if n % 50 == 0:
        print(f"{n}/{len(sym)} {i} {ok.sum()} hours, {time.time() - t0:.0f}s, missed {len(missed)}", flush=True)
np.savez_compressed(out / f"{market}_hourly.npz", ids=np.array(ids), start=np.array(start, np.int64), t=np.concatenate(T), c=np.concatenate(C), v=np.concatenate(V),
                    **{k: np.concatenate(x) for k, x in REL.items()})
print(f"{len(ids)} securities, {start[-1]} hours, missed {missed}, {time.time() - t0:.0f}s, {(out / f'{market}_hourly.npz').stat().st_size / 1e6:.1f} MB")
