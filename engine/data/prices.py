"""Daily prices, dividends and splits from Yahoo Finance's public chart endpoint (no key, no token)."""
from __future__ import annotations

import logging
import time
from pathlib import Path

import numpy as np
import pandas as pd

from .. import config
from .http import Http

log = logging.getLogger(__name__)
CHART = "https://query2.finance.yahoo.com/v8/finance/chart/{symbol}"
CLOSE_TIME = {"America/New_York": (16, 0), "Asia/Hong_Kong": (16, 10)}  # local regular-session close


def _parse_chart(j: dict, now: float | None = None) -> pd.DataFrame | None:
    try:
        res = j["chart"]["result"][0]
    except (KeyError, TypeError, IndexError):
        return None
    df = _chart_frame(res)
    if df is None:
        return None
    # While the exchange is still trading, the last bar is a partial day: drop it so every model uses
    # official closes only (e.g. a 19:00 UTC run uses the previous US close and today's HK close).
    meta = res.get("meta", {})
    reg = (meta.get("currentTradingPeriod") or {}).get("regular") or {}
    now = time.time() if now is None else now
    partial = False
    if reg.get("start") and reg.get("end"):
        offset = meta.get("gmtoffset", 0) or 0
        session_day = pd.Timestamp(reg["start"] + offset, unit="s").normalize()
        partial = reg["start"] <= now < reg["end"] and len(df) > 0 and df.index[-1] >= session_day
    elif meta.get("exchangeTimezoneName") in CLOSE_TIME and len(df):
        # fallback: compare with the exchange's local closing time
        from zoneinfo import ZoneInfo

        local = pd.Timestamp(now, unit="s", tz="UTC").tz_convert(ZoneInfo(meta["exchangeTimezoneName"]))
        h, m = CLOSE_TIME[meta["exchangeTimezoneName"]]
        partial = df.index[-1] >= local.normalize().tz_localize(None) and (local.hour, local.minute) < (h, m)
    if partial:
        ccy = df.attrs.get("currency")
        df = df.iloc[:-1].copy()
        df.attrs["currency"] = ccy
    return df


def _chart_frame(res: dict) -> pd.DataFrame | None:
    ts = res.get("timestamp")
    if not ts:
        return None
    offset = res.get("meta", {}).get("gmtoffset", 0) or 0
    dates = pd.to_datetime(np.asarray(ts) + offset, unit="s").normalize()
    q = res["indicators"]["quote"][0]
    df = pd.DataFrame({k: q.get(k) for k in ["open", "high", "low", "close", "volume"]}, index=dates)
    adj = res["indicators"].get("adjclose", [{}])[0].get("adjclose")
    df["adjclose"] = adj if adj is not None else df["close"]
    df = df.astype(float)
    df["dividend"] = 0.0
    for ev in (res.get("events", {}).get("dividends") or {}).values():
        d = pd.Timestamp(ev["date"] + offset, unit="s").normalize()
        if d in df.index:
            df.loc[d, "dividend"] += float(ev["amount"])
    df = df[~df.index.duplicated(keep="last")].sort_index()
    df = df[df["close"].notna() & (df["close"] > 0)]
    df.attrs["currency"] = res.get("meta", {}).get("currency")
    return df


def price_history(http: Http, symbol: str, max_age_hours: float = 18) -> pd.DataFrame | None:
    """Full daily history (open/high/low/close/adjclose/volume/dividend), cached as parquet."""
    folder = Path(config.CACHE) / "prices"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / (symbol.replace("^", "_").replace("=", "_") + ".parquet")
    if path.exists() and time.time() - path.stat().st_mtime < max_age_hours * 3600:
        df = pd.read_parquet(path)
        df.attrs["stale_days"] = 0
        return df
    # explicit period (range=max silently returns monthly bars)
    end = int(time.time() // 86400 + 1) * 86400
    j = http.get_json(CHART.format(symbol=symbol), {"period1": "0", "period2": str(end), "interval": "1d",
                                                    "events": "div,split"}, cache=False)
    df = _parse_chart(j) if j else None
    if df is None or len(df) < 5:
        if path.exists():  # keep the previous copy; mark how old it is
            old = pd.read_parquet(path)
            old.attrs["stale_days"] = int((time.time() - path.stat().st_mtime) // 86400)
            return old
        return None
    currency = df.attrs.get("currency")
    df.to_parquet(path)
    df.attrs["currency"] = currency
    df.attrs["stale_days"] = 0
    return df


def adjusted_ohlc(df: pd.DataFrame) -> pd.DataFrame:
    """Scale OHLC by adjclose/close so that range-based volatility is not distorted by dividends/splits."""
    f = (df["adjclose"] / df["close"]).replace([np.inf, -np.inf], np.nan).ffill().fillna(1.0)
    out = pd.DataFrame({c: df[c] * f for c in ["open", "high", "low", "close"]})
    out["volume"] = df["volume"]
    return out.dropna()


def clean_prices(df: pd.DataFrame, kind: str = "stock") -> tuple[pd.DataFrame, dict]:
    """Remove obvious data errors from a daily price history (Yahoo occasionally mixes in another
    trading counter's price, e.g. a US-dollar counter's price inside a Hong Kong-dollar series, or
    shows an unadjusted split). kind: "stock", "etf" (plain fund) or "li" (leveraged/inverse fund).

    1. Spikes: a day whose price jumps by more than a threshold and then reverses next day by about the
       same amount is a bad print, and is removed (repeated until none is left).
    2. A bad last print (a jump that cannot be confirmed yet) is dropped for funds.
    3. Level breaks in funds: a one-day move larger than any real fund move (plain: 50% up or 33% down;
       leveraged: 150% up or 60% down) marks a data break; only the history after the last break is kept.
    Genuine large moves of company shares are kept."""
    info = {"spikes_removed": 0, "last_print_dropped": False, "history_cut": None}
    if df is None or len(df) < 30 or "adjclose" not in df:
        return df, info
    thr = {"stock": 0.5, "etf": 0.3, "li": 0.6}.get(kind, 0.5)
    out = df[(df["adjclose"] > 0) & (df["close"] > 0)].copy()
    for _ in range(200):
        lp = np.log(out["adjclose"].values)
        r = np.diff(lp)
        if len(r) < 3:
            break
        a, b = r[:-1], r[1:]
        spike = (np.abs(a) > thr) & (np.abs(b) > thr) & (np.sign(a) != np.sign(b)) & (np.abs(a + b) < 0.35 * np.minimum(np.abs(a), np.abs(b)))
        idx = np.where(spike)[0] + 1   # the day in the middle
        if not len(idx):
            break
        out = out.drop(out.index[idx])
        info["spikes_removed"] += int(len(idx))
    if kind in ("etf", "li") and len(out) > 30:
        r = np.diff(np.log(out["adjclose"].values))
        if abs(r[-1]) > thr and np.median(np.abs(r[-21:-1])) < thr / 10:
            out = out.iloc[:-1]
            info["last_print_dropped"] = True
        brk = np.log(1.5) if kind == "etf" else np.log(2.5)
        r = np.diff(np.log(out["adjclose"].values))
        big = np.where(np.abs(r) > brk)[0]
        if len(big):
            cut = big[-1] + 1
            if len(out) - cut >= 260:
                info["history_cut"] = str(out.index[cut].date())
                out = out.iloc[cut:]
    # the same distribution recorded twice a few days apart (seen in Yahoo data for some Hong Kong funds)
    if "dividend" in out:
        d = out["dividend"].fillna(0.0)
        pay = d[d > 0]
        dup = [b for a, b in zip(pay.index[:-1], pay.index[1:])
               if (b - a).days <= 7 and abs(pay[b] - pay[a]) <= 0.02 * max(pay[a], pay[b])]
        if dup:
            out.loc[dup, "dividend"] = 0.0
            info["duplicate_dividends_removed"] = len(dup)
    out.attrs.update(df.attrs)
    return out, info
