"""Financial report analysis for one stock: a five-year table of the key ratios and the latest
year-on-year changes, so a reader can see how the business is doing (shown in plain words on the site)."""
from __future__ import annotations

import math

import numpy as np
import pandas as pd

from ..equations import events as EV


def _f(x):
    try:
        x = float(x)
    except (TypeError, ValueError):
        return None
    return x if math.isfinite(x) else None


def _ratio(a, b):
    a, b = _f(a), _f(b)
    return a / b if a is not None and b not in (None, 0) else None


def summary(fund: pd.DataFrame, texts: list, events: dict | None, fx: float) -> dict:
    if fund is None or not len(fund):
        return {}
    fy = fund[fund["ptype"] == "FY"].sort_values("period_end").drop_duplicates("period_end", keep="last")
    # a balance sheet without a year's sales or profit (e.g. the end of a short transition period) is not a year
    fy = fy[fy["revenue"].notna() | fy["net_income"].notna()].tail(5) if {"revenue", "net_income"} <= set(fy) else fy.tail(5)
    rows = []
    prev = None
    for _, r in fy.iterrows():
        g = r.get
        eq_avg = np.nanmean([g("equity"), prev.get("equity") if prev is not None else np.nan]) if _f(g("equity")) else np.nan
        cfo, capex = _f(g("cfo")), _f(g("capex"))
        rows.append({
            "year": str(pd.Timestamp(r["period_end"]).date()),
            "revenue": _f(g("revenue")), "net_income": _f(g("net_income")),
            "gross_margin": _ratio(g("gross_profit"), g("revenue")),
            "operating_margin": _ratio(g("operating_income"), g("revenue")),
            "net_margin": _ratio(g("net_income"), g("revenue")),
            "roe": _ratio(g("net_income"), eq_avg), "roa": _ratio(g("net_income"), g("total_assets")),
            "equity_to_assets": _ratio(eq_avg, g("total_assets")),          # near zero or below it, the ROE has no meaning
            "debt_to_equity": _ratio(g("total_debt"), g("equity")),
            "current_ratio": _ratio(g("current_assets"), g("current_liabilities")),
            "cash_conversion": _ratio(cfo, g("net_income")),
            "free_cash_flow": (cfo - capex) if cfo is not None and capex is not None else None,
            "payout": _ratio(g("dividends_paid"), g("net_income")),
            "shares": _f(g("shares_outstanding")),
        })
        prev = r
    revs = [x["revenue"] for x in rows if x["revenue"]]
    cagr = (revs[-1] / revs[0]) ** (1 / (len(revs) - 1)) - 1 if len(revs) >= 3 and revs[0] > 0 else None
    gt = EV.growth_table(fund)
    latest = {}
    if len(gt):
        lr = gt.sort_values(["available", "period_end"], kind="mergesort").iloc[-1]   # ties: the later period
        latest = {"period_end": str(pd.Timestamp(lr["period_end"]).date()), "type": "full year" if lr["ptype"] == "FY" else "interim",
                  "rev_growth": _f(lr["rev_growth"]), "earn_growth": _f(lr["earn_growth"]),
                  "earn_now": _f(lr["earn_now"]), "earn_before": _f(lr["earn_before"]),
                  "margin_change": _f(lr["margin_chg"]), "net_issuance": _f(lr["net_issuance"])}
    tx = sorted(texts or [], key=lambda t: t["date"])
    tone = {}
    if tx:
        last = tx[-1]
        prev_same = [t for t in tx[:-1] if t["kind"] == last["kind"]]
        tone = {"tone": _f(last.get("tone")), "previous": _f(prev_same[-1]["tone"]) if prev_same else None,
                "similarity": _f(last.get("similarity")), "date": str(pd.Timestamp(last["date"]).date())}
    ev = (events or {}).get("results_dates", [])
    cur = fund["currency"].dropna().iloc[-1] if fund["currency"].notna().any() else None
    return {"currency": cur, "fx_to_trading": _f(fx), "years": rows, "revenue_cagr": _f(cagr), "latest_change": latest,
            "report_tone": tone, "last_results": ev[-1] if ev else None,
            "source": fund["source"].dropna().iloc[-1] if "source" in fund and fund["source"].notna().any() else None}
