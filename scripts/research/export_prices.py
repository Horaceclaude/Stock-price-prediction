"""Research data for the quick-trade score ("the price is very low now and likely to rise soon"), not the website:
14 years of daily prices, results dates and the short-term models' out-of-sample ranks for every security saved by
the nightly run, in one compact file per market, so the score's rules can be tested on many falls and rebounds.

The ranks are walk-forward: for each test year the models (engine/pipeline/models.py, same signals, same signal tests,
same four models) are trained only on weekly rows of the 10 years before, and the models' blend weights come only from
earlier test years (equal weights in the first). Nothing is downloaded.

    python scripts/research/export_prices.py --cache cache --out DIR [--markets US,HK]
"""
from __future__ import annotations

import argparse
import json
import logging
import pickle
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import backtest_quick as BQ                               # noqa: E402
from engine.equations import events as EV                 # noqa: E402
from engine.pipeline import models as M                   # noqa: E402
from engine.pipeline import panel as P                    # noqa: E402

log = logging.getLogger("dips")
EXTRA = ["rev_growth", "earn_growth", "sue_recent", "ind_rev_1w", "intraday_1m", "mom_12_1", "net_issuance", "margin_chg"]


def bundles_of(cache: Path, market: str) -> list[dict]:
    out = []
    for f in sorted((cache / "bundles").glob("*.pkl")):
        try:
            with open(f, "rb") as fh:
                b = pickle.load(fh)
        except Exception as exc:
            log.warning("skip %s: %s", f.name, exc)
            continue
        m, px = b.get("meta") or {}, b.get("prices")
        if m.get("market") == market and px is not None and len(px) >= 120:
            out.append(b)
    return out


def norm(ix) -> np.ndarray:
    return (pd.to_datetime(ix).normalize().values.astype("datetime64[D]")).astype(int)


def export(market: str, cache: Path, out: Path, years: int) -> None:
    t0 = time.time()
    bs = bundles_of(cache, market)
    first = int((np.datetime64("today") - np.timedelta64(int(365.25 * years), "D")).astype("datetime64[D]").astype(int))
    days = sorted({int(t) for b in bs for t in norm(b["prices"].index) if t >= first})
    T = np.array(days, np.int32)
    n = len(bs)
    log.info("%s: %d securities, %d days (%.0fs)", market, n, len(T), time.time() - t0)
    c = np.full((len(T), n), np.nan, np.float32)
    rel = {k: np.full((len(T), n), -32768, np.int16) for k in ("open", "high", "low")}
    v = np.zeros((len(T), n), np.uint16)
    results = {}
    for j, b in enumerate(bs):
        px = b["prices"]
        px = px[px["close"] > 0]
        t = norm(px.index)
        keep = (t >= first)
        px, t = px[keep], t[keep]
        i = np.searchsorted(T, t)
        cl = px["close"].to_numpy(float)
        c[i, j] = cl
        for k in rel:
            x = (px[k].to_numpy(float) / cl - 1) * 1e4
            ok = np.isfinite(x) & (np.abs(x) < 32000)
            rel[k][i[ok], j] = np.round(x[ok]).astype(np.int16)
        vol = np.nan_to_num(px["volume"].to_numpy(float))
        v[i, j] = np.clip(np.round(np.log1p(np.maximum(vol, 0)) * 2000), 0, 65535).astype(np.uint16)
        results[b["meta"]["id"]] = [int(pd.Timestamp(d).to_datetime64().astype("datetime64[D]").astype(int)) for d in EV.trusted_dates(b.get("events"))]
    meta = {"ids": [b["meta"]["id"] for b in bs], "etf": [bool(b["meta"].get("is_etf")) for b in bs], "sector": [b["meta"].get("sector") or "" for b in bs],
            "name": [str(b["meta"].get("name") or "") for b in bs], "results": results, "lev": [b["meta"].get("leverage") for b in bs],
            "adj_last": [float(b["prices"]["adjclose"].iloc[-1] / b["prices"]["close"].iloc[-1]) for b in bs]}
    np.savez_compressed(out / f"{market}_prices.npz", T=T, c=c, o=rel["open"], h=rel["high"], l=rel["low"], v=v)
    (out / f"{market}_meta.json").write_text(json.dumps(meta))
    log.info("%s prices saved (%.0fs)", market, time.time() - t0)
    # ---------------- the models' out-of-sample ranks, every trading day
    stocks = [b for b in bs if not b["meta"].get("is_etf") and len(b["prices"]) >= 800]
    idx = BQ.index_series(cache, BQ.INDEX_FILE[market])
    idx_ret = np.log(idx / idx.shift(1)).dropna()
    frames = []
    for b in stocks:
        try:
            sp = P.short_panel(b, idx_ret, years=years, daily=True)
        except Exception as exc:
            log.warning("panel %s failed: %s", b["meta"]["id"], exc)
            continue
        frames.append(sp)                                  # the live row too: today's rank
    q = pd.concat(frames, ignore_index=True)
    del frames
    q = M.short_features(q, {}).reset_index(drop=True)
    per = q["date"].dt.to_period("W-FRI")
    weekly = (q.groupby(["id", per])["date"].transform("max") == q["date"]).values
    yrs = sorted(set(q["date"].dt.year))
    test_years = [y for y in yrs if y >= yrs[0] + 3]
    pos = {i: k for k, i in enumerate(meta["ids"])}
    row = np.searchsorted(T, norm(pd.DatetimeIndex(q["date"])))
    col = q["id"].map(pos).to_numpy(int)
    good = (row < len(T))
    arrays, info = {}, {"test_years": test_years, "signals": {}, "weights": {}}
    for h in (1, 3, 5):
        oos = BQ.walk_forward(q, weekly, h, test_years)
        if oos.empty:
            continue
        alpha = np.full(len(q), np.nan)
        for Y in sorted(oos["year"].unique()):
            w, slope, cal = BQ.blend_for_year(q, oos, weekly, h, int(Y))
            if not w:
                w = {k: 1 / len(M.MODELS) for k in M.MODELS}
            o = oos[oos["year"] == Y]
            alpha[o["row"].values] = sum(w.get(k, 0.0) * o[k].values for k in M.MODELS)
            info["signals"][f"{h}:{int(Y)}"] = o["signals"].iloc[0]
            info["weights"][f"{h}:{int(Y)}"] = {"w": {k: float(x) for k, x in w.items()}, "slope": float(slope)}
        a = pd.Series(alpha)
        r = a.groupby(q["date"]).rank(pct=True)
        flat = a.groupby(q["date"]).transform("nunique") < 10          # no view that day
        R = np.full((len(T), n), 255, np.uint8)
        ok = good & np.isfinite(r.values) & ~flat.values
        R[row[ok], col[ok]] = np.round(200 * r.values[ok]).astype(np.uint8)     # half points: 0 ... 200
        arrays[f"rank{h}"] = R
        A = np.full((len(T), n), np.nan, np.float16)
        A[row[ok], col[ok]] = 100 * alpha[ok]                          # forecast against the average share, in %
        arrays[f"alpha{h}"] = A
        log.info("%s %dd ranks done (%.0fs)", market, h, time.time() - t0)
    for f in EXTRA:
        z = q["z_" + f].to_numpy(float)
        R = np.full((len(T), n), 255, np.uint8)
        ok = good & np.isfinite(z)
        R[row[ok], col[ok]] = np.round(200 * (z[ok] + 0.5)).astype(np.uint8)
        arrays["z_" + f] = R
    np.savez_compressed(out / f"{market}_ranks.npz", **arrays)
    (out / f"{market}_info.json").write_text(json.dumps(info))
    log.info("%s done (%.0fs)", market, time.time() - t0)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cache", default="cache")
    ap.add_argument("--out", default="dips")
    ap.add_argument("--markets", default="US,HK")
    ap.add_argument("--years", type=int, default=14)
    a = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    for m in a.markets.split(","):
        export(m, Path(a.cache), out, a.years)
    lv = {}
    for name in ("SPY", "RSP", "QQQ", "IWM", "2800.HK", "_GSPC", "_HSI", "_VIX", "^VIX"):
        s = BQ.index_series(Path(a.cache), name)
        if s is not None:
            lv[name] = {"t": [int(x) for x in norm(s.index)], "p": [round(float(x), 4) for x in s.values]}
    (out / "indexes.json").write_text(json.dumps(lv))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
