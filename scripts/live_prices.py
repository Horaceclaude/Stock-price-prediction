"""Live prices for the website between nightly runs.

For every security of a market that is trading, fetch today's 1-minute prices from Yahoo's spark endpoint, 20
securities per request (about 30 requests per market, paced by the site's polite HTTP client with its honest
User-Agent), turn them into 5-minute bars, and write:

    <out>/<market>/quotes.json        latest price, previous close and time for every security (Quick trades page)
    <out>/<market>/bars/<id>.json     today's 5-minute bars of one security (its chart)

    python scripts/live_prices.py <out folder> [US|HK|auto] [site data URL or folder with index.json]

.github/workflows/live.yml runs this every 15 minutes in trading hours and pushes the files to the branch "live";
the website reads them from raw.githubusercontent.com, so nothing is republished. The prices are delayed: Hong Kong
by at least 15 minutes (the exchange's rule for free data), the US by a few minutes, and a run can start late when
GitHub's scheduler is busy. Every file says when it was made.
"""
from __future__ import annotations

import json
import math
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from engine.data.http import Http  # noqa: E402

SPARK = "https://query1.finance.yahoo.com/v8/finance/spark"
BATCH = 20
# trading hours in UTC (both markets, with and without US daylight saving), weekdays, plus about half an hour after
# the close, so one run catches the closing auction (Hong Kong 16:00-16:10) through the 15-minute delay
SESSIONS = {"HK": (1 * 60 + 25, 8 * 60 + 45), "US": (13 * 60 + 25, 21 * 60 + 30)}
ZONES = {"HK": "Asia/Hong_Kong", "US": "America/New_York"}


def tz_offset(market: str, t: int) -> int:
    """Seconds to add to a UTC time to get the exchange's clock at that moment (daylight saving included); the
    nightly chart files use the exchange's clock too."""
    return int(datetime.fromtimestamp(int(t), timezone.utc).astimezone(ZoneInfo(ZONES[market])).utcoffset().total_seconds())


def yahoo_symbol(row: dict) -> str | None:
    if row.get("y"):
        return row["y"]
    s = str(row.get("s") or "")
    if not s:
        return None
    if row.get("m") == "HK":
        return f"{int(s):04d}.HK" if s.isdigit() else s + ".HK"
    return s.replace(".", "-")


def markets_open(now: datetime) -> list[str]:
    if now.weekday() >= 5:
        return []
    mins = now.hour * 60 + now.minute
    return [m for m, (a, b) in SESSIONS.items() if a <= mins <= b]


def _num(x):
    try:
        x = float(x)
    except (TypeError, ValueError):
        return None
    return x if math.isfinite(x) and x > 0 else None


def parse_spark(j) -> dict[str, dict]:
    """Both answer shapes Yahoo has used: {"spark": {"result": [{"symbol", "response": [chart]}]}} and
    {symbol: {"timestamp", "close", "chartPreviousClose", ...}}. Returns symbol -> {t, c, prev, meta}."""
    out = {}
    if not isinstance(j, dict):
        return out
    res = (j.get("spark") or {}).get("result")
    if isinstance(res, list):
        for x in res:
            try:
                r = x["response"][0]
            except (KeyError, IndexError, TypeError):
                continue
            meta = r.get("meta") or {}
            q = ((r.get("indicators") or {}).get("quote") or [{}])[0]
            out[x.get("symbol") or meta.get("symbol")] = {
                "t": r.get("timestamp") or [], "c": q.get("close") or [],
                "prev": _num(meta.get("chartPreviousClose")) or _num(meta.get("previousClose")), "meta": meta}
        return out
    for sym, r in j.items():
        if isinstance(r, dict) and "timestamp" in r:
            out[sym] = {"t": r.get("timestamp") or [], "c": r.get("close") or [],
                        "prev": _num(r.get("chartPreviousClose")) or _num(r.get("previousClose")), "meta": r}
    return out


def five_minute_bars(t: list, c: list, offset: int) -> list[list]:
    """1-minute closes -> 5-minute bars [local time (exchange clock, like the nightly chart files), open, high, low,
    close]; the open/high/low are those of the 1-minute closes (a little narrower than the true trade range)."""
    bars: dict[int, list] = {}
    for ti, ci in zip(t, c):
        ci = _num(ci)
        if ci is None or ti is None:
            continue
        k = int(ti) // 300 * 300
        b = bars.get(k)
        if b is None:
            bars[k] = [k + offset, ci, ci, ci, ci]
        else:
            b[2], b[3], b[4] = max(b[2], ci), min(b[3], ci), ci
    return [[b[0]] + [round(v, 6) for v in b[1:]] for _, b in sorted(bars.items())]


def run(out: Path, market: str, index_rows: list[dict], http: Http, budget_s: float = 420) -> dict:
    rows = [r for r in index_rows if r.get("m") == market and yahoo_symbol(r)]
    rows += [{"id": i, "m": market, "y": y} for i, y, m in (("_GSPC", "^GSPC", "US"), ("_HSI", "^HSI", "HK")) if m == market]
    by_sym = {yahoo_symbol(r): r for r in rows}
    syms = list(by_sym)
    t0 = time.time()
    quotes, ok, failed, shapes = {}, 0, 0, set()
    (out / market / "bars").mkdir(parents=True, exist_ok=True)
    for i in range(0, len(syms), BATCH):
        if time.time() - t0 > budget_s:
            failed += len(syms) - i
            break
        chunk = syms[i:i + BATCH]
        j = http.get_json(SPARK, {"symbols": ",".join(chunk), "range": "1d", "interval": "1m"}, max_age=0, cache=False)
        got = parse_spark(j)
        shapes.add("spark.result" if isinstance(j, dict) and "spark" in j else "by-symbol" if got else "none")
        for sym in chunk:
            d = got.get(sym)
            row = by_sym[sym]
            first_t = next((x for x in (d or {}).get("t") or [] if x is not None), None)
            off = int(((d or {}).get("meta") or {}).get("gmtoffset") or 0) or (tz_offset(market, first_t) if first_t else 0)
            bars = five_minute_bars(d["t"], d["c"], off) if d else []
            if not bars:
                failed += 1
                continue
            ok += 1
            last_t = max(int(x) for x, y in zip(d["t"], d["c"]) if _num(y) is not None and x is not None)
            quotes[row["id"]] = [bars[-1][4], d["prev"], last_t]
            (out / market / "bars" / (row["id"].replace(":", "_") + ".json")).write_text(
                json.dumps({"id": row["id"], "prev": d["prev"], "tz_offset": off, "bars": bars}, separators=(",", ":")))
    doc = {"generated": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "market": market,
           "source": "Yahoo Finance (delayed; Hong Kong at least 15 minutes)", "n": ok, "failed": failed,
           "fields": ["last price", "previous close", "time of last price (UTC seconds)"], "q": quotes}
    (out / market / "quotes.json").write_text(json.dumps(doc, separators=(",", ":")))
    return {"market": market, "ok": ok, "failed": failed, "shapes": sorted(shapes), "seconds": round(time.time() - t0)}


def load_index(src: str) -> list[dict]:
    if src.startswith("http"):
        import requests
        r = requests.get(src.rstrip("/") + "/index.json", timeout=60)
        r.raise_for_status()
        return r.json()
    return json.loads((Path(src) / "index.json").read_text())


def main():
    out = Path(sys.argv[1] if len(sys.argv) > 1 else "live")
    which = sys.argv[2] if len(sys.argv) > 2 else "auto"
    src = sys.argv[3] if len(sys.argv) > 3 else None
    if not src:
        owner, repo = os.environ["GITHUB_REPOSITORY"].split("/")
        src = f"https://{owner.lower()}.github.io/{repo}/data"
    mk = markets_open(datetime.now(timezone.utc)) if which == "auto" else [which]
    if not mk:
        print("no market is trading now; nothing to do")
        return
    index_rows = load_index(src)
    http = Http(cache_dir=Path(os.environ.get("RUNNER_TEMP", "/tmp")) / "live_cache")
    for m in mk:
        print(json.dumps(run(out, m, index_rows, http)))


if __name__ == "__main__":
    main()
