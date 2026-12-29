"""The live scoreboard: what really happened after each label the site gave, against the whole market and after costs.

Only labels that were saved on their own day count (nothing is worked out again later, so better rules can't improve the past):
  quick trade   Buy / Watch / Avoid, every trading day       <store>/news_log/<month>.csv.gz       (since December 23, 2026)
  1-year        Strong Buy ... Avoid, first list of a month  <store>/predictions/<day>.csv.gz      (since December 4, 2026)

One case = bought at the close of the trading day after the label, sold at the close HOLD trading days later, dividends included, minus the
round trip of trading costs. Against the market = minus the return of the market's index fund (SPY, 2800.HK) between the same two closes.
Under MIN_CASES finished cases only their number is given. Many cases of one day move together, so the number of days is given too, and the
t-value uses one number per day (Newey-West for the overlap of the holding times)."""
from __future__ import annotations

import logging
from pathlib import Path

import numpy as np
import pandas as pd

from ..equations.evaluation import nw_tstat

log = logging.getLogger(__name__)
FUND = {"US": "US:SPY", "HK": "HK:2800"}
QUICK, YEAR = ["Buy", "Watch", "Avoid"], ["Strong Buy", "Buy", "Hold", "Reduce", "Avoid"]
QUICK_HOLD = {"5": 5}
YEAR_HOLD = {"21": 21, "63": 63, "252": 252}
MIN_CASES = 20             # as MIN_N in site/metrics.js
MIN_DAYS = 20              # with fewer different days there is no t-value, and the page says that the result is mostly luck
KEEP_MONTHS = 60


def cases(rows: pd.DataFrame, closes: dict, costs: dict, hold: dict) -> tuple[pd.DataFrame, dict]:
    """rows: day, id, label. One line per label and holding time that has ended: net (after costs) and extra (against the market).
    Also: how many are still running and how many can't be followed (no price history any more, or no costs known)."""
    known = [(i[:2], c) for i, c in costs.items() if c and np.isfinite(c)]
    usual = {m: float(np.median([c for k, c in known if k == m])) for m in {k for k, _ in known}}      # for a name whose own costs are unknown tonight: never free
    out, state = [], {h: {"running": 0, "lost": 0} for h in hold}
    for sid, g in rows.groupby("id", sort=False):
        s, f, cost = closes.get(sid), closes.get(FUND.get(sid[:2])), costs.get(sid) or usual.get(sid[:2])
        days = pd.DatetimeIndex(g["day"])
        if s is None or f is None or not len(s) or not cost:
            for h in hold:
                state[h]["lost"] += len(g)
            continue
        s = s[np.isfinite(s) & (s > 0)]
        f = f[np.isfinite(f) & (f > 0)]
        at, px, fund = s.index.searchsorted(days, side="right"), s.to_numpy(float), f.reindex(s.index, method="ffill").to_numpy(float)
        for h, n in hold.items():
            done = at + n < len(px)
            state[h]["running"] += int((~done).sum())
            i = at[done]
            if len(i):
                r = px[i + n] / px[i] - 1
                out.append(pd.DataFrame({"h": h, "day": g["day"].to_numpy()[done], "label": g["label"].to_numpy()[done], "net": r - cost, "extra": r - cost - (fund[i + n] / fund[i] - 1)}))
    return (pd.concat(out, ignore_index=True).dropna(subset=["net", "extra"]) if out else pd.DataFrame(columns=["h", "day", "label", "net", "extra"])), state


def table(c: pd.DataFrame, labels: list[str], step: int, hold: dict) -> dict:
    """{holding time: {label: the numbers}}. step: trading days between two lists (1 for every day, 21 for one a month)"""
    out = {}
    for h, n in hold.items():
        out[h] = {}
        for lab in labels:
            x = c[(c["h"] == h) & (c["label"] == lab)]
            e = {"n": int(len(x)), "days": int(x["day"].nunique())}
            if len(x) >= MIN_CASES:
                e.update(net=float(x["net"].mean()), extra=float(x["extra"].mean()), gain=float((x["net"] > 0).mean()), beat=float((x["extra"] > 0).mean()))
                if e["days"] >= MIN_DAYS:
                    e["t"] = nw_tstat(x.groupby("day")["extra"].mean().sort_index().to_numpy(), max(1, n // step))
            out[h][lab] = e
    return out


def quick_labels(store: Path) -> pd.DataFrame:
    files = sorted((Path(store) / "news_log").glob("*.csv.gz"))[-KEEP_MONTHS:]
    d = pd.concat([pd.read_csv(f, usecols=["day", "id", "label"]) for f in files]) if files else pd.DataFrame(columns=["day", "id", "label"])
    d.loc[~d["label"].isin(QUICK), "label"] = "Watch"                  # until December 28, 2026 a Watch without a tested gain had its own name
    return d


def year_labels(store: Path) -> pd.DataFrame:
    first = {}
    for f in sorted((Path(store) / "predictions").glob("*.csv.gz")):
        first.setdefault(f.name[:7], f)
    fs = list(first.values())[-KEEP_MONTHS:]
    if not fs:
        return pd.DataFrame(columns=["day", "id", "label"])
    return pd.concat([pd.read_csv(f, usecols=["date", "id", "rating"]).rename(columns={"date": "day", "rating": "label"}) for f in fs])


def build(store: Path, closes: dict, costs: dict) -> dict:
    """closes: id -> closing prices with dividends (pandas Series); costs: id -> round trip as a share of the price"""
    out = {"min_cases": MIN_CASES, "min_days": MIN_DAYS}
    for key, rows, labels, hold, step in (("quick", quick_labels(store), QUICK, QUICK_HOLD, 1), ("year", year_labels(store), YEAR, YEAR_HOLD, 21)):
        out[key] = {}
        for m in FUND:
            r = rows[rows["id"].str.startswith(m + ":")] if len(rows) else rows
            if not len(r):
                continue
            c, state = cases(r, closes, costs, hold)
            out[key][m] = {"since": str(r["day"].min()), "last": str(r["day"].max()), "days": int(r["day"].nunique()), "labels": table(c, labels, step, hold), "state": state}
    log.info("live scoreboard: %s", {k: {m: {h: sum(e["n"] for e in t.values()) for h, t in x["labels"].items()} for m, x in out[k].items()} for k in ("quick", "year")})
    return out
