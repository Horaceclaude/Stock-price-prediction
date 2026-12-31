"""Collect everything needed for one stock into a cached bundle, plus market-wide datasets."""
from __future__ import annotations

import json
import logging
import math
import os
import pickle
import re
import time
from bisect import bisect_left
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from .. import config
from ..data import fundamentals as F
from ..data import hkex, receipts, sectors, us_extra
from ..data.http import Http
from ..data.prices import (complete_to, half_days, holidays, is_current, lost_days, mend_older_days, on_new_scale, price_history, repair_from_exchange, settle_volumes,
                           source_changes, _scales)
from ..equations import text_signals

log = logging.getLogger(__name__)
BUNDLES = Path(config.CACHE) / "bundles"


def bundle_path(sid: str) -> Path:
    return BUNDLES / (sid.replace(":", "_") + ".pkl")


def load_bundle(sid: str) -> dict | None:
    p = bundle_path(sid)
    if p.exists():
        with open(p, "rb") as fh:
            return pickle.load(fh)
    return None


def save_bundle(b: dict):
    p = bundle_path(b["meta"]["id"])
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "wb") as fh:
        pickle.dump(b, fh)


# ------------------------------------------------------------------ market-wide data
def market_wide(http: Http, markets=("US", "HK"), di_days: int = 200) -> dict:
    out: dict = {}
    if "HK" in markets:
        out["hk_short_turnover"] = hkex.short_turnover_today(http)
        out["hk_short_positions"] = hkex.sfc_short_positions(http, max_files=110)
        iv, d = pd.DataFrame(), date.today()
        for _ in range(7):  # most recent available settlement file
            iv = hkex.option_iv(http, d)
            if len(iv):
                break
            d -= timedelta(days=1)
        log.info("HKEX option prices: %s", f"{len(iv)} classes, settlement prices of {d}" if len(iv) else "none of the last 7 days could be read")
        out["hk_option_iv"] = iv
        out["hk_option_codes"] = sorted(set(hkex.option_classes(http).values()))      # the shares that have listed options at all
        frames, d = [], date.today()
        for _ in range(di_days):
            if d.weekday() < 5:
                f = hkex.di_daily(http, d)
                if len(f):
                    frames.append(f)
            d -= timedelta(days=1)
        out["hk_insider"] = pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()
    if "US" in markets:
        out["us_short_volume"] = us_extra.finra_recent(http, 25)
        q = []
        today = date.today()
        y, qq = today.year, (today.month - 1) // 3  # last completed quarter
        if qq == 0:
            y, qq = y - 1, 4
        for _ in range(8):
            q.append(us_extra.sec_insider_quarter(http, y, qq))
            qq -= 1
            if qq == 0:
                y, qq = y - 1, 4
        q = [x for x in q if len(x)]
        out["us_insider"] = pd.concat(q, ignore_index=True) if q else pd.DataFrame()
    return out


# ------------------------------------------------------------------ per-stock bundle
_HK_DIAG = {"logged": 0}


def _hk_reports(http: Http, code: int, fund: pd.DataFrame, max_new_pdfs: int, meta: dict | None = None) -> tuple[pd.DataFrame, list, dict]:
    """Use HKEX results announcements for exact release dates, report text, and older fiscal years."""
    info: dict = {"announcements": 0}
    sid = hkex.stock_id(http, code)
    if sid is None:
        return fund, [], info
    anns = hkex.results_announcements(http, sid)
    info["announcements"] = len(anns)
    fy_ends = list(fund.loc[fund["ptype"] == "FY", "period_end"]) if len(fund) else []
    # infer the period end for titles without a date: the latest fiscal period end 20-200 days before release
    for a in anns:
        if a["period_end"] is None:
            rel = pd.Timestamp(a["released"])
            cands = [p for p in fund["period_end"] if timedelta(days=20) <= rel - p <= timedelta(days=200)] if len(fund) else []
            if cands:
                a["period_end"] = max(cands).date()
    # exact availability = release time (results come out after the close, so usable the next day)
    for a in anns:
        if a["period_end"] is None or not len(fund):
            continue
        m = (fund["period_end"] - pd.Timestamp(a["period_end"])).abs() <= timedelta(days=10)
        if m.any():
            fund.loc[m, "available"] = pd.Timestamp(a["released"].date() + timedelta(days=1))
    texts, pdf_rows, interim_rows, fetched = [], [], [], 0
    diag = {"finals": 0, "finals_with_text": 0, "finals_dated": 0, "finals_parsed": 0}
    for a in sorted(anns, key=lambda x: x["released"], reverse=True):
        diag["finals"] += a["kind"] == "final"
        cached = (Path(config.CACHE) / "hk_text" / f"{a['news_id']}.txt.gz").exists()
        if not cached and fetched >= max_new_pdfs:
            continue
        txt = hkex.pdf_text(http, a["url"], a["news_id"])
        fetched += 0 if cached else 1
        if not txt:
            continue
        texts.append({"date": a["released"], "kind": a["kind"], "text": txt})
        if a["kind"] == "final":
            diag["finals_with_text"] += 1
            diag["finals_dated"] += bool(a["period_end"])
        if a["kind"] == "interim" and a["period_end"]:
            # half-year sales and profit, and the same half year a year earlier (checked in merge_hk_interims)
            st = hkex.parse_statements(txt)
            if st.get("current"):
                pe = pd.Timestamp(a["period_end"])
                avail = pd.Timestamp(a["released"].date() + timedelta(days=1))
                interim_rows.append({"period_end": pe, "available": avail, "currency": st.get("currency"),
                                     "which": "current", **st["current"]})
                if st.get("prior"):
                    interim_rows.append({"period_end": pe - pd.DateOffset(years=1), "available": avail,
                                         "currency": st.get("currency"), "which": "prior", **st["prior"]})
        if a["kind"] == "final" and a["period_end"]:
            st = hkex.parse_statements(txt)
            diag["finals_parsed"] += bool(st.get("current"))
            if not st.get("current") and _HK_DIAG["logged"] < 3:   # show what the parser was given
                _HK_DIAG["logged"] += 1
                m = re.search(r"(?i)revenue|turnover", txt)
                log.info("HK %s: results text not parsed (%d chars); near 'revenue': %r", code, len(txt),
                         txt[max(0, m.start() - 80):m.start() + 220] if m else txt[:300])
            if st.get("current"):
                pe = pd.Timestamp(a["period_end"])
                pdf_rows.append({"period_end": pe, "available": pd.Timestamp(a["released"].date() + timedelta(days=1)),
                                 "currency": st.get("currency"), **st["current"]})
                if st.get("prior"):
                    pdf_rows.append({"period_end": pe - pd.DateOffset(years=1),
                                     "available": pd.Timestamp(a["released"].date() + timedelta(days=1)),
                                     "currency": st.get("currency"), **st["prior"]})
    fund, merge_info = F.merge_hk_pdf_history(fund, pdf_rows)
    info.update(merge_info, **diag)
    fund, interim_info = F.merge_hk_interims(fund, interim_rows)
    info.update(interim_info)
    finals = sorted([t for t in texts if t["kind"] == "final"] or texts, key=lambda t: t["date"])
    # leasing and financing businesses (ship, aircraft, equipment lessors): counted from the latest report's words,
    # used with the balance sheet in analyze to keep manufacturing-calibrated formulas (Altman Z) off them
    latest = sorted(texts, key=lambda t: t["date"])[-1]["text"] if texts else None
    info["leasing_mentions"] = hkex.leasing_mentions(finals[-1]["text"] if finals else latest)
    sec, conf = sectors.hk_sector((meta or {}).get("name", ""), finals[-1]["text"] if finals else None,
                                  bool((meta or {}).get("is_reit")))
    info.update(sector=sec, sector_confidence=conf,
                results_dates=sorted({str(a["released"].date()) for a in anns}))
    return fund, texts, info


def _text_features(texts: list[dict]) -> list[dict]:
    """Eq 49 tone of every report and Eq 50 similarity to the previous report of the same kind."""
    lex = text_signals.load_lexicon()
    out = []
    by_kind: dict = {}
    for t in sorted(texts, key=lambda x: x["date"]):
        tone = text_signals.tone(t["text"], lex)
        prev = by_kind.get(t["kind"])
        sim = text_signals.cosine_similarity(t["text"], prev) if prev else np.nan
        by_kind[t["kind"]] = t["text"]
        out.append({"date": pd.Timestamp(t["date"]).normalize(), "kind": t["kind"], "tone": tone["tone"],
                    "n_words": tone["n_words"], "similarity": sim, "lexicon": tone["lexicon"]})
    return out


def collect_stock(http: Http, row: dict, max_new_pdfs: int = 4) -> dict | None:
    meta = {k: (None if isinstance(v, float) and np.isnan(v) else v) for k, v in row.items()}
    px = price_history(http, meta["yahoo"])
    if px is None or len(px) < 260:
        return None
    meta["price_currency"] = px.attrs.get("currency") or meta.get("trading_currency")
    meta["stale_days"] = px.attrs.get("stale_days", 0)
    bundle = {"meta": meta, "prices": px, "collected": datetime.utcnow().isoformat(timespec="seconds")}
    if meta.get("is_etf"):
        # an ETF is a fund holding many securities: no company statements or results announcements to read
        bundle.update(fund=pd.DataFrame(), texts=[], report_info={})
        save_bundle(bundle)
        return bundle
    fund = pd.DataFrame()
    texts: list = []
    if meta["market"] == "US":
        before = (load_bundle(meta["id"]) or {}).get("meta") or {}
        if meta.get("cik"):
            facts = F.sec_companyfacts(http, int(meta["cik"]))
            fund = F.sec_fundamentals(facts) if facts else pd.DataFrame()
            prof = F.sec_profile(http, int(meta["cik"]))
            meta.update({k: prof.get(k) for k in ("sic", "sic_description", "country")})
            fl = prof.get("filings") or {}
            # foreign private issuers file annual 20-F / 40-F reports and results on general 6-K forms
            meta["foreign_filer"] = any(f in ("20-F", "40-F", "6-K") for f in (fl.get("form") or [])[:200])
            if not fl:                                               # the SEC didn't answer tonight: what was known before stays
                meta.update({k: before[k] for k in ("foreign_filer", "shares_per_receipt") if k in before})
                if "shares_per_receipt" not in before and before.get("foreign_filer") is not False:
                    meta["shares_per_receipt"] = None                # nothing is known about this company yet
            # results announcements = 8-K filings with item 2.02 ("Results of Operations and Financial Condition")
            ev = sorted({d for f, it, d in zip(fl.get("form", []), fl.get("items", []), fl.get("filingDate", []))
                         if f == "8-K" and "2.02" in str(it)})
            if ev:
                bundle["events"] = {"results_dates": ev, "source": "SEC 8-K item 2.02"}
            if prof.get("filings"):
                reports = us_extra.sec_annual_report_texts(http, int(meta["cik"]), prof["filings"])
                texts = [{"date": t["filed"], "kind": "annual", "text": t["text"]} for t in reports]
                try:                                                 # a US receipt can stand for several shares: the count per receipt
                    meta["shares_per_receipt"] = receipts.of_company(http, int(meta["cik"]), prof["filings"], reports[0]["text"] if reports else None)
                except LookupError as exc:                           # tonight's request failed: the ratio read before stays
                    old = before.get("shares_per_receipt", "never read")
                    log.warning("shares per receipt of %s: %s; known before: %s", meta["id"], exc, old)
                    meta["shares_per_receipt"] = None if old == "never read" else old
            fund = receipts.fix_counts(fund)
        if fund.empty:
            fund = F.yahoo_fundamentals(http, meta["yahoo"], "US")
        # both sources count ordinary shares, the price is for one receipt
        if meta.get("shares_per_receipt", 1.0) is None:                        # only to pick tonight's companies (rank_value); never shown
            known = fund["shares_outstanding"].dropna() if len(fund) else []
            meta["shares_on_file"] = float(known.iloc[-1]) if len(known) else before.get("shares_on_file")
        fund = receipts.per_receipt(fund, meta.get("shares_per_receipt", 1.0))
        bundle["report_info"] = {}
    else:
        fund = F.yahoo_fundamentals(http, meta["yahoo"], "HK")
        stale_base = False
        if not len(fund):
            # Yahoo sent no statements tonight: check the results announcements against the last good copy instead,
            # so the revenue they hold can still fill the gaps (before, the check had nothing to compare with)
            prev = load_bundle(meta["id"])
            if prev is not None and len(prev.get("fund", [])):
                fund, stale_base = prev["fund"].copy(), True
        fund, texts, info = _hk_reports(http, int(meta["hk_code"]), fund, max_new_pdfs, meta)
        if stale_base:
            bundle["fund_stale"] = True
            info["statements_base"] = "previous copy (Yahoo sent none tonight)"
        bundle["report_info"] = info
        if info.get("results_dates"):
            bundle["events"] = {"results_dates": info["results_dates"], "source": "HKEX results announcements"}
    if "events" not in bundle and len(fund):
        # fallback: dates the statements became available (exact for SEC/HKEX sources, estimated for Yahoo)
        bundle["events"] = {"results_dates": sorted({str(pd.Timestamp(d).date()) for d in fund["available"].dropna()}),
                            "source": "statement availability dates"}
    bundle["fund"] = fund
    bundle["texts"] = _text_features(texts)
    # never replace good data with nothing: if a source failed tonight, keep the previous copy (marked stale)
    prev = load_bundle(meta["id"])
    if prev is not None:
        if (fund is None or not len(fund)) and len(prev.get("fund", [])):
            bundle["fund"] = prev["fund"]
            bundle["fund_stale"] = True
            if meta["market"] == "US" and "shares_per_receipt" not in prev["meta"]:      # a copy from before the ratio was read
                bundle["fund"] = receipts.per_receipt(prev["fund"], meta.get("shares_per_receipt", 1.0))
        if not bundle["texts"] and prev.get("texts"):
            bundle["texts"] = prev["texts"]
        if "events" not in bundle and prev.get("events"):
            bundle["events"] = prev["events"]
        if not bundle.get("report_info") and prev.get("report_info"):
            bundle["report_info"] = prev["report_info"]
    save_bundle(bundle)
    return bundle


def bundle_is_fresh(sid: str, hours: float = 18) -> bool:
    p = bundle_path(sid)
    return p.exists() and time.time() - p.stat().st_mtime < hours * 3600


def market_value(b: dict) -> float:
    """Shares outstanding times the last close; 0 when the number of shares isn't known."""
    sh = b["fund"]["shares_outstanding"].dropna() if len(b.get("fund", [])) else pd.Series(dtype=float)
    return float(b["prices"]["close"].iloc[-1] * sh.iloc[-1]) if len(sh) else 0.0


def rank_value(b: dict) -> float:
    """The value that decides which companies are analyzed tonight. A foreign company in the US whose number of shares per receipt isn't
    known has no company value on the site, but it doesn't drop off the site for that: it is ranked with the share count on file. The same for
    a company whose reports give no share count (Honda, Tencent Music): profit / profit per share is about its number of shares.
    Where the SEC's order says that this can't be right (by_order), the value of its neighbors there counts. A company from the end of the SEC's
    file ("late") has no such neighbors: it counts only with a known number of shares per receipt."""
    if b["meta"].get("late") and b["meta"].get("shares_per_receipt", 1.0) is None:
        return 0.0
    return b["meta"].get("value_by_order") or market_value(b) or float(b["prices"]["close"].iloc[-1] * (b["meta"].get("shares_on_file") or shares_from_profit(b.get("fund"))))


STAY, HELD_DAYS = 1.25, 20


def on_site(store) -> tuple[set[str], set[str]]:
    """The names on the site now, and those that said Buy (quick trade) on one of the last 20 trading days: somebody may hold them.
    store: the folder of the data archive. Without its files, as on the very first run, nothing is known of either."""
    now, held = set(), set()
    try:
        now = {r["id"] for r in json.loads((Path(store) / "site_data" / "index.json").read_text())}
    except (OSError, ValueError, KeyError, TypeError) as exc:
        log.warning("the names on the site now are not known: %s", exc)
    try:
        files = sorted((Path(store) / "news_log").glob("*.csv.gz"))[-3:]
        d = pd.concat([pd.read_csv(f, usecols=["day", "id", "label"]) for f in files]) if files else pd.DataFrame(columns=["day", "id", "label"])
        for _, g in d.groupby(d["id"].str[:2]):                      # each market has its own trading days
            held |= set(g.loc[g["day"].isin(sorted(g["day"].unique())[-HELD_DAYS:]) & (g["label"] == "Buy"), "id"])
    except (OSError, ValueError, KeyError, TypeError) as exc:
        log.warning("the Buys of the last weeks are not known: %s", exc)
    return now, held


def pick(bundles: list[dict], size: int, value, now: set[str] = frozenset(), held: set[str] = frozenset()) -> list[dict]:
    """The names for tonight: the `size` largest by `value`. A name that is on the site counts with 1.25 times its value, so it leaves only when
    it is clearly smaller than the last one that stays, not after one bad day at the line (Fiserv, December 30, 2026: its page was gone the
    evening after a fall of 4%). A name that said Buy within the last 20 trading days stays in any case, on top of the others: its page has the stop."""
    known = {b["meta"]["id"]: value(b) for b in bundles}
    order = sorted(bundles, key=lambda b: known[b["meta"]["id"]] * (STAY if b["meta"]["id"] in now else 1), reverse=True)
    return order[:size] + [b for b in order[size:] if b["meta"]["id"] in held]


ORDER_K, ORDER_NEAR, ORDER_MIN, ORDER_FIT = 1.6, 5, 100, 0.85


def expected_values(values: list[float]) -> list[tuple[float, bool]]:
    """values: company values in the SEC's order (the largest first), 0 where one isn't known. For each place the value to expect there, from
    the five known ones before and after it, and whether the company's own value fits (within a factor of 1.6 of those neighbors). Nothing
    comes back when the list isn't in order of size: when fewer than 85% of at least 100 known values fit.

    December 25, 2026, 787 companies: half of the values were within 2% of their neighbors' and nine of ten within 12%; the 28 that were off by
    more than 1.6 times all had a share count that is wrong or only a part (Berkshire's class A shares: 1 instead of about 1,280 billion)."""
    known = [i for i, x in enumerate(values) if x > 0]
    mid = lambda js: float(np.median([values[j] for j in js])) if js else None        # noqa: E731
    out = []
    for i, x in enumerate(values):
        at = bisect_left(known, i)
        before, after = mid(known[max(0, at - ORDER_NEAR): at]), mid(known[at + (x > 0):][:ORDER_NEAR])
        if before is None and after is None:
            return []
        fits = x > 0 and (before is None or x <= ORDER_K * before) and (after is None or x >= after / ORDER_K)
        out.append((math.sqrt((before or after) * (after or before)), fits))
    good = sum(f for (_, f), x in zip(out, values) if x > 0)
    return out if len(known) >= ORDER_MIN and good >= ORDER_FIT * len(known) else []


def by_order(bundles: list[dict]) -> dict:
    """Checks the values of the US companies against the SEC's own list, which runs from the largest company to the smallest ("sec_place").
    meta["value_by_order"]: the value its place stands for, only where our own is missing or doesn't fit: it decides who is among the largest and
    is never shown. meta["value_off"]: our own value exists and doesn't fit, so it is not shown either (facts.check_share_count)."""
    for b in bundles:
        if not b["meta"].get("sec_place"):
            b["meta"].pop("value_by_order", None)
            b["meta"].pop("value_off", None)
    us = sorted((b for b in bundles if b["meta"].get("sec_place") and not b["meta"].get("is_etf")), key=lambda b: b["meta"]["sec_place"])
    for b in us:
        b["meta"]["value_by_order"], b["meta"]["value_off"] = None, False
    out: dict = {"checked": 0, "missing": [], "off": []}
    for b, (value, fits) in zip(us, expected_values([rank_value(b) for b in us])):
        out["checked"] += 1
        if not fits:
            own = market_value(b)
            b["meta"]["value_by_order"], b["meta"]["value_off"] = value, own > 0
            out["off" if own > 0 else "missing"].append(f"{b['meta']['id'][3:]} {own / 1e9:.1f} -> {value / 1e9:.1f}" if own > 0 else b["meta"]["id"][3:])
    return out


def shares_from_profit(fund) -> float:
    """The newest net income / earnings per share: about the average number of shares of that year. 0 when it can't be told."""
    if fund is None or not len(fund) or "net_income" not in fund:
        return 0.0
    for c in ("eps_diluted", "eps_basic"):
        n = (fund["net_income"] / fund[c].where(fund[c] != 0)).dropna() if c in fund else []
        if len(n) and 0 < n.iloc[-1] < np.inf:
            return float(n.iloc[-1])
    return 0.0


def out_of_reach(bundles: list[dict], places: dict[str, int], margin: float = 1.5) -> set[str]:
    """Companies that can't be among tonight's largest: at their last downloaded price they are worth less than 1 / `margin` of the
    company on the last place. The candidate list is much longer than the list of analyzed companies (December 22, 2026: 940 US
    prices were downloaded for 584 analyzed names), and one trading day doesn't close such a gap. Their prices come with their
    company data, later the same evening. A price older than ten days, or an unknown value, is never a reason to leave one out."""
    out: set[str] = set()
    for m, n in places.items():
        v = {b["meta"]["id"]: 0.0 if b["meta"].get("late") else b["meta"].get("value_by_order") or market_value(b) for b in bundles
             if b["meta"].get("market") == m and not b["meta"].get("is_etf") and b.get("prices") is not None and len(b["prices"])}
        if len(v) <= n:
            continue
        last = sorted(v.values(), reverse=True)[n - 1]
        old = pd.Timestamp.now(tz="UTC").tz_localize(None) - pd.Timedelta(days=10)
        recent = {b["meta"]["id"] for b in bundles if b.get("prices") is not None and len(b["prices"]) and b["prices"].index[-1] >= old}
        out |= {i for i, x in v.items() if 0 < x < last / margin and i in recent}
    return out


def refresh_prices(http: Http, bundles: list[dict], deadline: float | None = None, now: float | None = None, skip=()) -> dict:
    """Bring every bundle's daily prices up to its market's latest final close.

    A bundle keeps its company data for up to 18 hours (bundle_is_fresh), but the website is rebuilt after each
    market's close (Hong Kong 40 minutes after it, the US 25: 16:40 HKT and 16:25 New York time on a full day), so a bundle collected in the
    morning would otherwise show the previous day's prices all evening. Only the prices are downloaded again (one
    request per security, for the market that has closed since); the bundle file keeps its original time, so the
    slower company data is still refreshed on its own schedule. `skip`: securities that aren't needed tonight (out_of_reach)."""
    out = {"refreshed": 0, "current": 0, "failed": 0, "left": 0}
    for b in bundles:
        meta = b.get("meta") or {}
        sym = meta.get("yahoo")
        if not sym:
            continue
        at = b.get("prices_at")
        if at is None:
            try:
                at = datetime.fromisoformat(str(b.get("collected"))).replace(tzinfo=timezone.utc).timestamp()
            except ValueError:
                at = 0.0
        px0 = b.get("prices")
        last_day = complete_to(px0.index, sym) if px0 is not None and len(px0) else None
        if is_current(at, sym, now, last_day=last_day):
            out["current"] += 1
            continue
        if meta.get("id") in skip:
            out["not needed"] = out.get("not needed", 0) + 1
            continue
        if deadline is not None and time.time() > deadline:
            out["left"] += 1
            continue
        px = price_history(http, sym)
        if px is None or len(px) < 260 or px.attrs.get("stale_days", 0) > 0:
            out["failed"] += 1
            continue
        if px.attrs.get("filled_last_day"):
            out["filled"] = out.get("filled", 0) + 1
        b["prices"] = px
        b["prices_at"] = time.time()
        meta["stale_days"] = 0
        p = bundle_path(meta["id"])
        st = p.stat() if p.exists() else None
        save_bundle(b)
        if st is not None:
            os.utime(p, (st.st_atime, st.st_mtime))   # company data keeps its own age
        out["refreshed"] += 1
    return out


def price_gaps(bundles: list[dict], share: float = 0.05) -> dict[str, dict[str, int]]:
    """{market: {trading day: names without a price that day}}, for the last ten trading days: the days that more than `share` of a
    market's names lack. One name without a day is a halt in its trading; many at once are a fault of the price source."""
    out: dict[str, dict[str, int]] = {}
    for m in ("US", "HK"):
        xs = [b["prices"].index for b in bundles if b["meta"].get("market") == m and b.get("prices") is not None and len(b["prices"])]
        count: dict[str, int] = {}
        for ix in xs:
            for d in lost_days(ix, m):
                count[d.isoformat()] = count.get(d.isoformat(), 0) + 1
        bad = {d: n for d, n in sorted(count.items()) if n > share * len(xs)}
        if bad:
            out[m] = bad
    return out


def settle_prices(bundles: list[dict]) -> dict:
    """Take out the days on which an exchange was closed and mark the volumes that aren't known (prices.settle_volumes), in memory
    only: it is repeated in every run. Before check_hk_prices, which then fills what the exchange itself has published."""
    out = {}
    for m in ("HK", "US"):
        some = [b for b in bundles if b["meta"].get("market") == m and b.get("prices") is not None and len(b["prices"]) and "volume" in b["prices"]]
        frames, z = settle_volumes([b["prices"] for b in some], m)
        many = {d: n for d, n in z["unknown"].items() if n >= 20}
        out[m] = {"closed": z["closed"], "unknown": many, "single": sum(z["unknown"].values()) - sum(many.values())}
        for b, px in zip(some, frames):
            b["prices"] = px
    return out


def by_the_terms(px: pd.DataFrame, row: dict, fund: bool = False) -> float | None:
    """The factor of announced new shares from their terms (filings.change_factor), for a day that the history has reached. The last close before it
    is either still as traded, or already corrected: the one that puts the day's prices on the exchange's steps is right. None: it can't be told."""
    from ..data.filings import change_factor
    i = int(px.index.searchsorted(pd.Timestamp(row["x"])))
    if i <= 0 or i >= len(px) or not row.get("n") or not row.get("per"):
        return None
    bar, more, paid = px[["open", "high", "low", "close"]].to_numpy(float)[i - 1], row["n"] / row["per"], row.get("p") or 0.0
    f = change_factor(row, bar[3])
    if f and _scales(bar, f, fund) == "raw":
        return f
    f = change_factor(row, bar[3] * (1 + more) - more * paid)
    return f if f and _scales(bar, f, fund) == "done" else None


def check_hk_prices(http: Http, bundles: list[dict], today: date | None = None, days: int = 14, budget: float = 600, announced: dict | None = None) -> dict:
    """Compare Hong Kong prices with the exchange's own, and repair missing or wrong days (prices.repair_from_exchange):
    the days kept with the code (hkex.saved_quotations), and the last two weeks from the exchange's daily quotations as
    far as its site answers (after four days in a row without an answer no more are asked for). The file of a day comes out in the
    evening or the night (Dec 24, 2026: not there yet at 18:45 HKT), after Hong Kong's own update: the next update, which follows New
    York's close, fills it in. Older half days, whose volume, high and low the price source loses, come from the archive
    of these files (hkex.archived_quotations). Changes the bundles in memory only: the check is repeated in every run. The newest
    days come first; after `budget` seconds no further day is downloaded (each file is about 20 MB, and only days not read before
    are downloaded).
    The same files say by how much a share is worth less from the day on which its buyer no longer gets new shares, free shares or a dividend
    (hkex.price_changes): the older prices are brought to that scale (prices.mend_older_days). announced: {id: [announced changes]} (filings.hk_changes)."""
    today, start = today or datetime.now(timezone.utc).date(), time.monotonic()
    out: dict = {"days": [], "saved": 0, "asked": 0, "equal": 0, "corrected": 0, "added": 0, "unclear": [], "repaired": [], "scaled": {}}
    hk = [b for b in bundles if b["meta"].get("market") == "HK" and b["meta"].get("hk_code") and b.get("prices") is not None]
    if not hk:
        return out
    quotes = hkex.saved_quotations()
    out["saved"], silent = len(quotes), 0
    for k in range(days + 1):
        d = today - timedelta(days=k)
        if d in quotes or d.weekday() >= 5:
            continue
        if silent >= 4:
            break
        if time.monotonic() - start > budget:
            log.warning("daily quotations of %s and earlier not read: more than %.0f seconds spent", d, budget)
            break
        out["asked"] += 1
        q = hkex.daily_quotations(http, d)
        silent = 0 if q else silent + 1
        if q:
            quotes[d] = q
    out["days"] = [d.isoformat() for d in sorted(quotes)]
    past = {d: q for d in half_days("HK") if d < today and d not in quotes and (q := hkex.archived_quotations(d))}
    archive = hkex.archived_market({int(b["meta"]["hk_code"]) for b in hk}, today - timedelta(days=400))
    changes = hkex.price_changes({**archive, **{d: q for d, q in quotes.items() if any("p" in r for r in q.values())}}, holidays().get("HK") or frozenset())
    for c, rows in hkex.saved_changes().items():
        changes[c] = rows + changes.get(c, [])
    for b in hk:
        code, px = int(b["meta"]["hk_code"]), b["prices"]
        rows = {d: q[code] for d, q in quotes.items() if code in q}
        fund, said = bool(b["meta"].get("is_etf")), (announced or {}).get(b["meta"]["id"], [])
        steps = list(changes.get(code) or [])
        # a day the file isn't at hand for: from the price source's own corrected prices, or by the announced terms (on the day itself, before the
        # exchange's file comes out in the evening)
        steps += [q for q in ([] if fund else source_changes(px)) if all(abs((q[0] - d).days) > 5 for d, _ in steps)]
        steps += [(d, f) for r in said if (d := date.fromisoformat(r["x"])) not in {q[0] for q in steps} and (f := by_the_terms(px, r, fund))]
        if steps:
            px, notes = mend_older_days(px, steps, {r["x"] for r in said}, fund)
            rows = on_new_scale(rows, notes)
            if notes:
                out["scaled"][b["meta"]["id"]] = b["meta"]["price_changes"] = notes
        # an old day counts only when both sources show the same close: after a share split the archive has another scale
        rows.update({d: o for d, q in past.items() if (o := q.get(code)) and o["c"] and (t := pd.Timestamp(d)) in px.index and abs(px.loc[t, "close"] / o["c"] - 1) < 0.002})
        b["prices"], info = repair_from_exchange(px, rows)
        last = b["prices"].index[-1]
        if last not in px.index or b["prices"].loc[last, "close"] != px.loc[last, "close"]:
            b["meta"]["price_source"] = "Hong Kong stock exchange (HKEX)"          # the page names where its closing price comes from
        for k in ("equal", "corrected", "added"):
            out[k] += info[k]
        if info["unclear"]:
            out["unclear"].append(b["meta"]["id"])
        if info["corrected"] or info["added"]:
            out["repaired"].append(b["meta"]["id"])
    return out
