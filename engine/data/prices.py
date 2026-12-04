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


def _parse_chart(j: dict) -> pd.DataFrame | None:
    try:
        res = j["chart"]["result"][0]
    except (KeyError, TypeError, IndexError):
        return None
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
