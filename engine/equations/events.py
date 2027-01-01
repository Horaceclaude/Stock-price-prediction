"""Financial-report events and growth.

Eq 75 Net share issuance  ln(shares_t / shares_{t-1y})          (Pontiff & Woodgate 2008)
Eq 76 Fundamental momentum: year-on-year revenue and earnings growth and margin change
       (Chan, Jegadeesh & Lakonishok 1996; Novy-Marx 2015)
Eq 77 Results announcements: next expected date (companies report on a stable calendar) and the extra
       variance of announcement days  sigma^2_event = E[r^2_window] - normal 2-day variance
       (Beaver 1968; Patell & Wolfson 1979); announcement-period premium (Frazzini & Lamont 2007)
"""
from __future__ import annotations

from datetime import timedelta

import numpy as np
import pandas as pd


TRUSTED_SOURCES = ("SEC 8-K item 2.02", "HKEX results announcements")


def trusted_dates(events: dict | None) -> list:
    """Only real announcement dates; estimated statement-availability dates are not used as a calendar."""
    ev = events or {}
    return ev.get("results_dates", []) if ev.get("source") in TRUSTED_SOURCES else []


def _dates(dates) -> list[pd.Timestamp]:
    out = sorted({pd.Timestamp(d).normalize() for d in (list(dates) if dates is not None else []) if d is not None and str(d) != "NaT"})
    return [d for d in out if pd.notna(d)]


def next_results_date(dates, today) -> pd.Timestamp | None:
    """Companies tend to report on the same calendar each year: next = the soonest past date + 1 year
    that is still ahead. Falls back to the last date + the median gap between reports."""
    ds = _dates(dates)
    today = pd.Timestamp(today).normalize()
    past = [d for d in ds if d <= today]
    if not past:
        return None
    cands = [d + timedelta(days=364) for d in past if d + timedelta(days=364) >= today - timedelta(days=2)]
    if cands:
        return min(cands)
    if len(past) >= 2:
        gap = np.median(np.diff([d.value for d in past])) / 86400e9
        nxt = past[-1] + timedelta(days=float(gap))
        while nxt < today:
            nxt += timedelta(days=float(gap))
        return nxt
    return None


NOTICE_DAYS = 45            # an early notice comes at most this long before the results themselves


def own_results(dates, filed=None) -> list[pd.Timestamp]:
    """The days on which a US company gave its results, without its early notices. A few companies file form 8-K item 2.02 twice for one
    period: first a notice (Tesla's deliveries on January 2, Target's sales in February), weeks later the results. Each quarterly or annual
    report (form 10-Q or 10-K, `filed`) belongs to the last notice at most 60 days before it: that one holds the results. Where no report
    settles it, the later of two notices within 45 days counts."""
    ds, reports = _dates(dates), _dates(filed)
    sure = {max(near) for a in reports if (near := [d for d in ds if timedelta(0) <= a + timedelta(days=1) - d <= timedelta(days=60)])}
    out = []
    for k, d in enumerate(ds):
        near = [e for e in ds if e != d and abs(e - d) <= timedelta(days=NOTICE_DAYS)]
        if d in sure or not (sure.intersection(near) or (near and max(near) > d)):
            out.append(d)
    return out


def next_events(dates, today, filed=None) -> tuple[pd.Timestamp | None, pd.Timestamp | None]:
    """(the next results, an early notice that is expected more than 3 days before them or None)"""
    main, first = next_results_date(own_results(dates, filed), today), next_results_date(dates, today)
    return main, first if main is not None and first is not None and first < main - timedelta(days=3) else None


def days_to_next_results(dates, today) -> float:
    d = next_results_date(dates, today)
    return float((d - pd.Timestamp(today).normalize()).days) if d is not None else np.nan


def event_variance(log_returns: pd.Series, dates, window: int = 2) -> dict:
    """Extra variance on results days: mean squared return over [announcement day, next day] minus the
    mean squared return of all other 2-day windows (same length, no results inside)."""
    r = pd.Series(log_returns, dtype=float).dropna()
    ds = _dates(dates)
    if len(r) < 250 or len(ds) < 3:
        return {"ok": False, "n_events": len(ds)}
    idx = r.index
    roll = r.rolling(window).sum().shift(-(window - 1))  # window starting at each day
    is_event = np.zeros(len(r), dtype=bool)
    starts = []
    for d in ds:
        pos = idx.searchsorted(d)
        if pos + window <= len(r):
            starts.append(pos)
            is_event[max(0, pos - window + 1): pos + window] = True
    if len(starts) < 3:
        return {"ok": False, "n_events": len(starts)}
    ev = float(np.mean(roll.values[starts] ** 2))
    base = roll.values[~is_event]
    base = base[np.isfinite(base)]
    normal = float(np.mean(base**2))
    return {"ok": True, "n_events": len(starts), "event_var": ev, "normal_var": normal,
            "jump_var": max(0.0, ev - normal), "ratio": ev / normal if normal > 0 else np.nan}


def growth_table(fund: pd.DataFrame) -> pd.DataFrame:
    """Eq 76 + Eq 75 per reported period: YoY revenue growth, earnings growth, gross (or operating)
    margin change and net share issuance, each available from the period's `available` date.
    The growth of the profit is cut at 300% either way, which is what the models learn from. For the page there are the two
    profits themselves (earn_before, earn_now): after a loss, or at the cut, a percentage would say something wrong."""
    if fund is None or not len(fund):
        return pd.DataFrame()
    f = fund.dropna(subset=["period_end", "available"]).sort_values("period_end").copy()
    f["period_end"] = pd.to_datetime(f["period_end"])
    rows = []
    for _, r in f.iterrows():
        prev = f[(f["ptype"] == r["ptype"]) & (f["months"].astype(str) == str(r["months"]))
                 & ((r["period_end"] - f["period_end"]).dt.days.between(340, 390))]
        if prev.empty:
            continue
        p = prev.iloc[-1]
        rev, rev0 = r.get("revenue", np.nan), p.get("revenue", np.nan)
        ni, ni0 = r.get("net_income", np.nan), p.get("net_income", np.nan)

        def margin(x):
            base = x.get("gross_profit", np.nan)
            if not np.isfinite(base):
                base = x.get("operating_income", np.nan)
            rv = x.get("revenue", np.nan)
            return base / rv if np.isfinite(base) and np.isfinite(rv) and rv > 0 else np.nan

        both = np.isfinite(ni) and np.isfinite(ni0) and ni0 != 0
        sh, sh0 = r.get("shares_outstanding", np.nan), p.get("shares_outstanding", np.nan)
        rows.append({
            "period_end": r["period_end"], "available": pd.Timestamp(r["available"]), "ptype": r["ptype"],
            "rev_growth": rev / rev0 - 1 if np.isfinite(rev) and np.isfinite(rev0) and rev0 > 0 else np.nan,
            "earn_growth": float(np.clip((ni - ni0) / abs(ni0), -3, 3)) if both else np.nan,
            "earn_now": ni if both else np.nan, "earn_before": ni0 if both else np.nan,        # set together, so they belong together
            "margin_chg": margin(r) - margin(p),
            "net_issuance": float(np.log(sh / sh0)) if np.isfinite(sh) and np.isfinite(sh0) and sh0 > 0 and sh > 0 else np.nan,
        })
    g = pd.DataFrame(rows)
    if len(g) and g.duplicated(["period_end", "ptype"]).any():
        # one period can come as two rows (Yahoo's balance sheet, the results announcement's sales and profit):
        # one row per period, each figure from the row that has it, the row with the most growth figures first
        g["_n"] = g[["rev_growth", "earn_growth", "margin_chg"]].notna().sum(axis=1)
        g = (g.sort_values(["period_end", "_n"], ascending=[True, False], kind="mergesort")
              .groupby(["period_end", "ptype"], as_index=False, sort=True).first().drop(columns="_n"))
    return g
