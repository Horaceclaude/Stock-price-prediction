"""Facts a page must not guess: what the data can't tell stays unknown, by fixed rules.

- The company's value, when the number of shares behind the price isn't known or can't be right.
- "No dividends", when the price source may only have stopped sending them."""
from __future__ import annotations

import numpy as np
import pandas as pd

from ..data import receipts

# The safety limits of a company's value (price x number of shares). site/metrics.js uses the same ones for older files.
# No company has been worth much more than 5 trillion US dollars (December 2026). From twice that on, the value must fit the accounts:
# at most 200 times the profit and 60 times everything the company owns; else it is a wrong share count. HK$7.8 = US$1.
MAX_VALUE = {"USD": 10e12, "HKD": 78e12}
HUGE_PE, HUGE_PER_ASSETS = 200, 60
# A huge price-to-earnings or price-to-book alone is normal, because a profit or a book value can be almost zero (Dec 24, 2026: Lattice
# Semiconductor cost 8,481 times its profit, AbbVie 18,688 times its book value). Both at once: of 994 companies only seven, each of
# them with a wrong share count; the closest right one, Palantir, had 308 and 81.
MAX_PE, MAX_PB = 1000, 100
# for a company without a profit or book value: times everything it owns (the highest normal one was 56)
MAX_PER_ASSETS = 100

# why the company's value isn't known: the reason goes into the published record ("value_unknown") and, as a sentence, into the
# notes of every method that needs the value
NO_VALUE = {
    "receipt": "company value not known: how many ordinary shares one US-traded share (receipt, ADS) stands for is not known",
    "absurd": "company value not known: the share count on file gives an impossible company value, so it must be wrong",
    "order": "company value not known: the share count on file doesn't fit the company's place in the SEC's list of companies by size, so it is wrong or only a part",
    "change": "company value not known: a rights issue, bonus issue or split has changed the price of one share, and the share count on file is still the old one",
    "shares": "market value unavailable (shares outstanding missing)",
}


def share_count(fund: pd.DataFrame) -> float:
    """The newest number of shares outstanding; one from more than 730 days before the newest report is not today's."""
    if fund is None or not len(fund) or not fund["shares_outstanding"].notna().any():
        return float("nan")
    sh = fund.dropna(subset=["shares_outstanding"])
    sh = sh[sh["period_end"] >= fund["period_end"].max() - pd.Timedelta(days=730)]
    return float(sh.sort_values("available")["shares_outstanding"].iloc[-1]) if len(sh) else float("nan")


def impossible_value(value: float, currency: str | None, profit: float, equity: float, assets: float) -> bool:
    """A company value that can only come from a wrong share count (the limits above). All amounts in the trading currency."""
    over = lambda x, k: x is not None and np.isfinite(x) and x > 0 and value > k * x  # noqa: E731
    fits = lambda x, k: x is not None and np.isfinite(x) and x > 0 and value <= k * x  # noqa: E731
    return bool(np.isfinite(value) and ((value > MAX_VALUE.get(currency or "USD", MAX_VALUE["USD"])
                                         and not (fits(profit, HUGE_PE) and fits(assets, HUGE_PER_ASSETS)))
                                        or (over(profit, MAX_PE) and over(equity, MAX_PB)) or over(assets, MAX_PER_ASSETS)))


def old_count(b: dict, changes: list[dict] | None) -> bool:
    """A rights issue, a bonus issue or a split has passed (filings.json, "changes") and the share count on file is still the one from before it,
    "s" there, so price x count and every value per share would be wrong by the same factor. New World Development, January 8, 2027: 11 new shares
    for every one held, issued weeks after the price has fallen to the new scale. Steps under 5% don't count."""
    day, now = str(b["prices"].index[-1].date()), share_count(b.get("fund"))
    for q in changes or []:
        if q["x"] <= day and q.get("s") and np.isfinite(now):
            grown = 1 + q["n"] / q["per"] if q["k"] in ("rights", "offer", "bonus") and q.get("n") and q.get("per") else 1 / q["f"] if q["k"] in ("split", "merge") and q.get("f") else 1.0
            step = abs(np.log(grown))
            if step > 0.05 and abs(np.log(now / q["s"])) < step / 2:
                return True
    return False


def check_share_count(b: dict, cur: dict, fx: float = 1.0, changes: list[dict] | None = None) -> str | None:
    """Takes a share count out of tonight's data when price x count would not be the company's value, and notes why. From there on the
    company goes the way of every company without a share count: no value, no fair value, neutral valuation points, and it doesn't
    enter its peers' typical price-to-earnings. The file in the cache stays as it is, so the count is back as soon as it can be trusted.

    "receipt": a foreign company in the US (20-F, 40-F or 6-K forms, or accounts in another currency than its price) whose number of
    ordinary shares per receipt isn't known (engine/data/receipts.py). An ordinary US company without the ratio keeps its count.
    "order": the value is far from that of its neighbors in the SEC's list by size (collect.by_order): two kinds of shares of which only one is
    counted (Berkshire, Interactive Brokers), or a split since the last report (SanDisk).
    "change": see old_count."""
    meta, fund = b["meta"], b.get("fund")
    meta["value_unknown"] = None
    if meta.get("is_etf") or fund is None or not len(fund):
        return None
    traded = meta.get("price_currency") or meta.get("trading_currency")
    foreign = bool(meta.get("foreign_filer")) or (meta.get("reporting_currency") or traded) != traded
    why = None
    if meta["market"] == "US" and meta.get("shares_per_receipt") is None and (foreign or "shares_per_receipt" in meta):
        why = "receipt"
    elif impossible_value(float(b["prices"]["close"].iloc[-1]) * share_count(fund), traded,
                          *(cur.get(k, np.nan) * fx for k in ("net_income", "equity", "total_assets"))):
        why = "absurd"
    elif meta.get("value_off"):
        why = "order"
    elif old_count(b, changes):
        why = "change"
    if why:
        b["fund"] = receipts.per_receipt(fund, None)
        meta["value_unknown"] = why
    return why


SILENT = 400, 730          # days without a payment: fewer is a late one; after two years "none, last payment ..." says it all


def dividends(px: pd.DataFrame, recs: list[dict]) -> dict:
    """What the price source says about dividends: {"status", "last" (day of the last payment in the data)}. recs: the yearly accounts.
    "paid" in the last 252 trading days; "none": never any; "stopped": some, but not lately; "unknown": the source has gone silent.

    The price source stopped sending the payments of Japanese and Korean companies in the US in 2025, and a page that then says "none"
    is wrong. The rule: it paid at least three times within 13 months, or in each of the three years up to the last payment; nothing
    for 400 to 730 days; and the yearly accounts don't explain the silence (the latest year has a profit, and the dividends in it are
    not zero nor less than a quarter of the year before)."""
    if "dividend" not in px:
        return {"status": "unknown", "last": None}
    paid = px.index[px["dividend"] > 0]
    if not len(paid):
        return {"status": "none", "last": None}
    last, day = paid[-1], str(paid[-1].date())
    if (px["dividend"].iloc[-252:] > 0).any():
        return {"status": "paid", "last": day}
    before = (last - paid).days
    regular = (before <= 400).sum() >= 3 or {0, 1, 2} <= set(np.round(before / 365).astype(int))
    explained = False
    if recs:
        now, prev = (recs[k].get("dividends_paid", np.nan) if len(recs) >= -k else np.nan for k in (-1, -2))
        explained = not recs[-1].get("net_income", np.nan) > 0 or now <= 0 or now < 0.25 * prev
    silent = SILENT[0] <= (px.index[-1] - last).days <= SILENT[1]
    return {"status": "unknown" if regular and silent and not explained else "stopped", "last": day}
