"""Official company news of the last weeks, for every stock, from the two places where listed companies must publish it:

* US: each company's filing list at the SEC: 8-K current reports (with the item codes that say what happened), 6-K reports
  of foreign companies, late-report notices and share-sale prospectuses.
* Hong Kong: every announcement on HKEXnews, with the exchange's own headline category (one search per day covers the
  whole market).

The quick-trade score uses it to answer "why did the price fall?": a fall that comes with results, a profit warning, new
shares or an investigation has a company cause; a fall without any official news more often reverses. The same lists keep
the results calendar current (a company's results day is known the same evening).

Only what was filed is stored: date, time, type, title and the link to the document. Nothing is interpreted beyond the
type; when a document's type doesn't say whether the news is good or bad, it is stored as neutral.
"""
from __future__ import annotations

import json
import logging
import re
from datetime import date, datetime, timedelta, timezone
from html import unescape
from zoneinfo import ZoneInfo

from . import hkex
from .http import Http, SecNotConfigured

log = logging.getLogger(__name__)
WINDOW_DAYS = 24                      # calendar days kept: about 16 trading days
HKEX_SEARCH = hkex.NEWS + "/search/titleSearchServlet.do"

# ---------------------------------------------------------------------- what each filing is
# most serious first: a filing with several items gets the first kind that matches
US_ITEMS = [("1.03", "bankrupt"), ("4.02", "restate"), ("3.01", "delist"), ("2.04", "default"), ("2.06", "impair"),
            ("1.05", "cyber"), ("2.02", "results"), ("3.02", "dilute"), ("5.01", "control"), ("2.05", "restruct"),
            ("2.01", "deal"), ("1.01", "deal"), ("1.02", "endeal"), ("4.01", "auditor"), ("5.02", "people"),
            ("2.03", "debt"), ("7.01", "update"), ("8.01", "update")]

HK_TITLE = [  # words in the title that say more than the category (upper case)
    (r"POSITIVE PROFIT ALERT|PROFIT ALERT ?[-–(]? ?POSITIVE|POSITIVE EARNINGS|TURNAROUND|SIGNIFICANT INCREASE IN (?:NET )?PROFIT", "good"),
    (r"PROFIT WARNING|NEGATIVE PROFIT|DECREASE IN (?:NET )?PROFIT|EXPECTED (?:NET )?LOSS|INCREASE IN (?:NET )?LOSS", "warn"),
    (r"INVESTIGATION|DETAIN|DETENTION|ARREST|FROZEN|FREEZE|WINDING.?UP|LIQUIDAT|INSOLVEN|RECEIVER|DEFAULT ON|EVENT OF DEFAULT|SANCTION|"
     r"REGULATORY (?:ACTION|PENALTY)|ADMINISTRATIVE PENALTY|WRIT OF SUMMONS", "legal"),
]
HK_CATEGORY = [  # the exchange's headline categories, most serious first
    ("Winding Up and Liquidation", "legal"), ("Breach of Loan Agreement", "default"), ("Modified Report by Auditors", "restate"),
    ("Delay in Results Announcement", "late"), ("Profit Warning", "warn"),
    ("Final Results", "results"), ("Interim Results", "results"), ("Quarterly Results", "results"),
    ("Rights Issue", "dilute"), ("Open Offer", "dilute"), ("Placing", "dilute"), ("Issue of Convertible Securities", "dilute"),
    ("Issue of Shares under a General Mandate", "dilute"), ("Issue of Shares under a Specific Mandate", "dilute"),
    ("Unusual Price/Turnover Movements", "unusual"), ("Other - Litigation", "legal"),
    ("Announcement by Offeree Company", "takeover"), ("Announcement by Offeror Company", "takeover"),
    ("Privatisation", "takeover"), ("Trading Halt", "halt"), ("Suspension", "halt"), ("Inside Information", "inside"),
    ("Very Substantial", "deal"), ("Major Transaction", "deal"), ("Discloseable Transaction", "deal"),
    ("Other - Trading Update", "update"), ("Other - Business Update", "update"),
    ("Overseas Regulatory Announcement - Trading Update", "update"), ("Overseas Regulatory Announcement - Business Update", "update"),
    ("Change in Chief Executive", "people"), ("Change in Directors or of Important Executive Functions", "people"),
    ("Change in Auditors", "auditor"), ("Share Buyback", "buyback"),
]
IS_RESULTS = re.compile(r"RESULT|QUARTER|SIX MONTHS|NINE MONTHS|THREE MONTHS|HALF.YEAR|YEAR ENDED|INTERIM|ANNUAL")
NOT_RESULTS = re.compile(r"SUPPLEMENTA|CLARIFICATION|CORRECTION|CORRIGEND|FURTHER ANNOUNCEMENT|ADDITIONAL INFORMATION|DATE OF BOARD|"
                         r"NOTICE OF|POLL RESULTS|DELAY|POSTPONE")
# new shares: only the announcement itself is news; these words mark later steps of a deal already known
FOLLOW_UP = re.compile(r"COMPLETION|REGISTRATION|DELAY|DESPATCH|DISPATCH|REMINDER|REDEMPTION|ADJUSTMENT|PROGRESS|IMPLEMENTATION|RESULTS? OF|"
                       r"CONVERSION PRICE|EXPIR|LAPSE|TERMINAT|SUPPLEMENTA|CLARIFICATION|MONTHLY|PUT OPTIONS")


def classify_us(form: str, items: str) -> str | None:
    form = str(form or "").upper()
    if form.startswith("8-K"):
        have = {x.strip() for x in str(items or "").split(",")}
        return next((k for code, k in US_ITEMS if code in have), None)     # votes, bylaws and exhibits alone: not news
    if form.startswith("6-K"):
        return "report6k"
    if form.startswith("NT 10") or form.startswith("NT 20"):
        return "late"
    if form in ("424B4", "424B5"):
        return "offer"
    if form in ("SC TO-T", "DEFM14A"):
        return "takeover"
    return None


def classify_hk(category: str, title: str) -> str | None:
    cat, up = str(category or ""), str(title or "").upper()
    if re.match(r"\(Cancelled", cat):
        return None
    head = cat.split(" - [")[0]
    if head not in ("Announcements and Notices", "(Headlines Revised) Announcements and Notices", "(Cancelled and Reissued) Announcements and Notices",
                    "Next Day Disclosure Returns", "(Cancelled and Reissued) Next Day Disclosure Returns"):
        return None
    if "Disclosure Returns" in head:
        return "buyback" if "Share Buyback" in cat else None
    for pattern, kind in HK_TITLE:
        if re.search(pattern, up):
            return kind
    for name, kind in HK_CATEGORY:
        if name in cat:
            if kind == "results" and (NOT_RESULTS.search(up) or not IS_RESULTS.search(up)):
                continue
            if kind == "dilute" and FOLLOW_UP.search(up):
                return "update"
            return kind
    return None


# ---------------------------------------------------------------------- US
def _new_york(stamp: str) -> tuple[str, str]:
    """SEC acceptance time (UTC) -> New York date and HH:MM."""
    try:
        t = datetime.fromisoformat(str(stamp).replace("Z", "+00:00"))
    except ValueError:
        return "", ""
    t = (t if t.tzinfo else t.replace(tzinfo=timezone.utc)).astimezone(ZoneInfo("America/New_York"))
    return t.date().isoformat(), t.strftime("%H:%M")


def us_company(http: Http, cik: int, since: date, max_age: float = 5 * 3600) -> dict | None:
    """{"results": [every 8-K item 2.02 date], "recent": [filings since `since`]} or None when the list is unavailable."""
    try:
        j = http.get_json(f"https://data.sec.gov/submissions/CIK{cik:010d}.json", max_age=max_age)
    except SecNotConfigured:
        return None
    r = ((j or {}).get("filings") or {}).get("recent") or {}
    if not r.get("form"):
        return None
    n = len(r["form"])
    col = {k: (r.get(k) or [""] * n) for k in ("form", "items", "filingDate", "acceptanceDateTime", "accessionNumber", "primaryDocument")}
    results = sorted({d for f, i, d in zip(col["form"], col["items"], col["filingDate"]) if f == "8-K" and "2.02" in str(i)})
    recent = []
    for f, i, d, t, acc, doc in zip(*(col[k] for k in ("form", "items", "filingDate", "acceptanceDateTime", "accessionNumber", "primaryDocument"))):
        if str(d) < since.isoformat():
            continue
        kind = classify_us(f, i)
        if kind is None:
            continue
        day, clock = _new_york(t)
        url = f"https://www.sec.gov/Archives/edgar/data/{cik}/{str(acc).replace('-', '')}/{doc}" if acc and doc else None
        recent.append({"d": day or str(d), "t": clock, "k": kind, "f": str(f), "i": ",".join(x for x in str(i or "").split(",") if x and x != "9.01"),
                       "u": url})
    return {"results": results, "recent": sorted(recent, key=lambda x: (x["d"], x["t"]), reverse=True)}


# ---------------------------------------------------------------------- Hong Kong
def hk_day(http: Http, day: date, today: date) -> list[dict] | None:
    """Every announcement published on one day (a past day is final and kept; today and yesterday are read again)."""
    s = day.strftime("%Y%m%d")
    j = http.get_json(HKEX_SEARCH, {
        "sortDir": "0", "sortByOptions": "DateTime", "category": "0", "market": "SEHK", "stockId": "-1", "documentType": "-1",
        "fromDate": s, "toDate": s, "title": "", "searchType": "0", "t1code": "-2", "t2Gcode": "-2", "t2code": "-2",
        "rowRange": "4000", "lang": "E"}, max_age=None if (today - day).days > 2 else 1800)
    if not j:
        return None
    try:
        return json.loads(j["result"]) if j.get("result") else []
    except (KeyError, TypeError, ValueError):
        return None


def _hk_text(s: str) -> str:
    return re.sub(r"\s+", " ", unescape(re.sub(r"<br\s*/?>", " ", str(s or "")))).strip()


def hk_market(http: Http, since: date, today: date) -> tuple[dict, list[str]]:
    """({stock code: [filings, newest first]}, days that could not be read)."""
    by: dict[int, list[dict]] = {}
    missed, d = [], today
    while d >= since:
        rows = hk_day(http, d, today)
        if rows is None:
            missed.append(d.isoformat())
        for r in rows or []:
            title, cat = _hk_text(r.get("TITLE")), _hk_text(r.get("LONG_TEXT"))
            kind = classify_hk(cat, title)
            if kind is None:
                continue
            try:
                t = datetime.strptime(str(r["DATE_TIME"]), "%d/%m/%Y %H:%M")
            except (KeyError, ValueError):
                continue
            m = re.search(r"\[(.*)\]", cat)
            row = {"d": t.date().isoformat(), "t": t.strftime("%H:%M"), "k": kind, "c": (m.group(1) if m else cat)[:90],
                   "h": title[:150], "u": hkex.NEWS + r["FILE_LINK"] if r.get("FILE_LINK") else None}
            for code in {int(x) for x in re.findall(r"\d{4,5}", str(r.get("STOCK_CODE")))}:
                by.setdefault(code, []).append(row)
        d -= timedelta(days=1)
    for v in by.values():
        v.sort(key=lambda x: (x["d"], x["t"]), reverse=True)
    return by, missed


# ---------------------------------------------------------------------- everything together
def collect(http: Http, metas: list[dict], today: date | None = None, window: int = WINDOW_DAYS, keep_buybacks: int = 2) -> dict:
    """metas: [{"id", "market", "is_etf", "cik" (US), "hk_code" (HK)}]. Returns the content of filings.json:
    {"generated_utc", "window_days", "since", "read": {market: number of stocks whose news was read}, "missed": {...},
     "securities": {id: [filings]}, "results": {id: [results days]}}. A stock that is not in "read" could not be checked;
    a stock that was read and has no entry filed nothing of note."""
    today = today or datetime.now(timezone.utc).date()
    since = today - timedelta(days=window)
    out = {"generated_utc": datetime.now(timezone.utc).isoformat(timespec="minutes"), "window_days": window, "since": since.isoformat(),
           "read": {}, "missed": {}, "securities": {}, "results": {}, "checked": []}
    us = [m for m in metas if m.get("market") == "US" and not m.get("is_etf") and m.get("cik")]
    hk = [m for m in metas if m.get("market") == "HK" and not m.get("is_etf") and m.get("hk_code")]
    ok = 0
    for m in us:
        try:
            r = us_company(http, int(m["cik"]), since)
        except Exception as exc:
            log.warning("filings of %s failed: %s", m["id"], exc)
            r = None
        if r is None:
            out["missed"].setdefault("US", []).append(m["id"])
            continue
        ok += 1
        out["checked"].append(m["id"])
        if r["recent"]:
            out["securities"][m["id"]] = r["recent"]
        if r["results"]:
            out["results"][m["id"]] = r["results"]
    if us:
        out["read"]["US"] = ok
    if hk:
        by, missed = hk_market(http, since, today)
        full = len(missed) <= 2 and today.isoformat() not in missed[:1]
        out["read"]["HK"] = len(hk) if full else 0
        if missed:
            out["missed"]["HK"] = missed
        for m in hk:
            if full:
                out["checked"].append(m["id"])
            rows, bb = [], 0
            for x in by.get(int(m["hk_code"]), []):
                if x["k"] == "buyback":                 # a company buying back every day would fill the list
                    bb += 1
                    if bb > keep_buybacks:
                        continue
                rows.append(x)
            if bb > keep_buybacks:
                last = [x for x in rows if x["k"] == "buyback"][-1]
                last["n"] = bb - keep_buybacks + 1
            if rows:
                out["securities"][m["id"]] = rows
            res = sorted({x["d"] for x in by.get(int(m["hk_code"]), []) if x["k"] == "results"})
            if res:
                out["results"][m["id"]] = res
    return out


def merge_results(events: dict | None, results: list[str], market: str) -> dict | None:
    """A company's results calendar with the days just read added. Hong Kong's market-wide list covers only the last weeks,
    so it only extends a calendar that already comes from HKEX announcements."""
    src = "SEC 8-K item 2.02" if market == "US" else "HKEX results announcements"
    ev = events or {}
    if not results or (market != "US" and ev.get("source") != src):
        return events
    old = ev.get("results_dates", []) if ev.get("source") == src else []
    return {**ev, "results_dates": sorted(set(old) | set(results)), "source": src}
