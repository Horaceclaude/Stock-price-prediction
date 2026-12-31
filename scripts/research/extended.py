"""How much does a US price from before the opening or after the close say about the next close? (Not the website: research behind it.)

site/tomorrow.js predicts the next closing price of every stock and fund. Between two trading days a US price goes on moving in the thin
extended hours (4:00-9:30 AM and 4:00-8:00 PM New York time). This script measures, with about two years of hourly prices of every US
name on the site, how much of such a move is still there at the next close:

  k       the share of the extended-hours move that is left at the next close, on average (1: all of it, 0: nothing)
  error   the average miss of "last price x k" against the average miss of "the price stays as it closed" (below 1 is better)
  right   how often the direction from close to close is the direction of the extended-hours move
  market  the same for names without a trade in these hours: their beta x the move of SPY

at five moments, for every year on its own, and by the size of the move.

    python scripts/research/extended.py --site DIR          (on GitHub: one paced request per name to Yahoo's public chart endpoint)

Limits: hourly prices reach back about 730 days; only names listed today are in the data; the source has no volume for these hours."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
np.seterr(all="ignore")
CHART = "https://query1.finance.yahoo.com/v8/finance/chart/{}"
MOMENTS = {"18:00 the evening before": (-1, 1080), "20:00 the evening before": (-1, 1200), "07:00": (0, 420), "09:00": (0, 540), "09:30": (0, 570)}
FRESH = {"18:00 the evening before": 120, "20:00 the evening before": 240, "07:00": 180, "09:00": 300, "09:30": 330}      # minutes back in which the last trade counts


def bars(http, symbol: str) -> pd.DataFrame | None:
    """one row per hour bar: day, minute of its start, minutes to its end, close"""
    try:
        x = http.get_json(CHART.format(symbol), {"interval": "60m", "range": "730d", "includePrePost": "true"}, cache=False, timeout=60, retries=2)["chart"]["result"][0]
        t, c = np.array([s or 0 for s in x["timestamp"]], np.int64), np.array([np.nan if s is None else s for s in x["indicators"]["quote"][0]["close"]], float)
    except (KeyError, IndexError, TypeError):
        return None
    ok = np.isfinite(c) & (c > 0) & (t > 0)
    at = pd.to_datetime(t[ok], unit="s", utc=True).tz_convert(ZoneInfo("America/New_York"))
    m = at.hour * 60 + at.minute
    end = np.where(m == 540, 570, np.where(m == 930, 960, m + 60))
    return pd.DataFrame({"day": at.tz_localize(None).normalize(), "start": m, "end": end, "c": c[ok]})


def moves(b: pd.DataFrame) -> pd.DataFrame:
    """one row per trading day: the move from close to close (y) and the extended-hours move known at each moment"""
    reg = b[(b.start >= 570) & (b.start < 960)]
    close = reg[reg.end == 960].groupby("day").c.last()                         # half days have no 4 PM bar: left out
    out = pd.DataFrame({"prev": close.shift(1), "y": np.log(close / close.shift(1))})
    out["before"] = pd.Series(close.index, close.index).shift(1)
    ext = b[(b.start < 570) | (b.start >= 960)]
    for name, (back, minute) in MOMENTS.items():
        q = ext[(ext.end <= minute) & (ext.start >= minute - FRESH[name]) & ((ext.start >= 960) if back else (ext.start < 570))].groupby("day").c.last()
        px = out["before"].map(q) if back else pd.Series(out.index, out.index).map(q)
        out[name] = np.log(px / out["prev"])
    return out.dropna(subset=["y"])


def line(x: np.ndarray, y: np.ndarray) -> str:
    k = (x @ y) / (x @ x)
    a = np.abs(y - k * x).mean() / np.abs(y).mean()
    z = (x != 0) & (y != 0)
    return f"k {k:5.2f}  error {a:.3f}  right {np.mean((x > 0)[z] == (y > 0)[z]):.3f}  n {len(x)}"


def main() -> None:
    from engine.data.http import Http
    ap = argparse.ArgumentParser()
    ap.add_argument("--site", type=Path, required=True)
    a = ap.parse_args()
    rows = [r for r in json.loads((a.site / "index.json").read_text()) if r["m"] == "US"]
    http, D, missed = Http(cache_dir=Path("hourly_cache")), {}, []
    for r in rows:
        b = bars(http, r.get("y") or r["s"].replace(".", "-"))
        if b is None or len(b) < 500:
            missed.append(r["s"])
            continue
        D[r["id"]] = moves(b)
    print(f"{len(D)} names, not answered or too short: {missed}")
    funds, spy = {r["id"] for r in rows if r.get("t") == "ETF"}, D["US:SPY"]
    A = pd.concat([d.assign(id=i, spy_y=spy.y.reindex(d.index)) for i, d in D.items()])
    A = A[(A.y.abs() < .6)]
    beta = {i: float((g.y * g.spy_y).sum() / (g.spy_y ** 2).sum()) for i, g in A.dropna(subset=["spy_y"]).groupby("id")}
    for name in MOMENTS:
        x = A[name]
        ok = x.notna() & (x.abs() < .6)
        for lab, sel in (("stocks", ~A.id.isin(funds)), ("funds", A.id.isin(funds))):
            g = A[ok & sel]
            print(f"\n{name}, {lab}: a trade in {len(g) / max(1, sel.sum()):.0%} of the cases\n  all       {line(g[name].to_numpy(), g.y.to_numpy())}")
            for y, q in g.groupby(g.index.year):
                print(f"  {y}      {line(q[name].to_numpy(), q.y.to_numpy())}")
            for lo, hi in ((0, .005), (.005, .01), (.01, .02), (.02, .05), (.05, .6)):
                q = g[(g[name].abs() >= lo) & (g[name].abs() < hi)]
                if len(q) > 50:
                    print(f"  {lo:.1%} to {hi:.1%}  {line(q[name].to_numpy(), q.y.to_numpy())}")
        m = spy[name].reindex(A.index).to_numpy() * A.id.map(beta).to_numpy()
        z = np.isfinite(m) & ~A.id.isin(funds).to_numpy()
        print(f"  the market's move x beta, all stocks: {line(m[z], A.y.to_numpy()[z])}")
        none = z & ~ok.to_numpy()
        if none.sum() > 200:
            print(f"  the same, only names without a trade: {line(m[none], A.y.to_numpy()[none])}")
        both = z & ok.to_numpy()
        X = np.column_stack([A[name].to_numpy()[both], m[both]])
        print("  both together, weights own move and market:", np.round(np.linalg.lstsq(X, A.y.to_numpy()[both], rcond=None)[0], 2))


if __name__ == "__main__":
    main()
