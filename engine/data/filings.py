"""Official company news of the last weeks, for every stock, from the two places where listed companies must publish it:

* US: each company's filing list at the SEC: 8-K current reports (with the item codes that say what happened), 6-K reports
  of foreign companies, late-report notices and share-sale prospectuses.
* Hong Kong: every announcement on HKEXnews, with the exchange's own headline category (one search per day covers the
  whole market).

The quick-trade score uses it to answer "why did the price fall?": a fall that comes with results, a profit warning, new
shares or an investigation has a company cause; a fall without any official news more often reverses. The same lists keep
the results calendar current (a company's results day is known the same evening). The full update after each market's
close reads them (engine/run.py), and the YouTube & news refresh reads them again several times a day (refresh).

Also from HKEXnews: the ex-dividend dates ahead, from the standard dividend forms of companies and funds (hk_dividends).

Only what was filed is stored: date, time, type, title and the link to the document. Nothing is interpreted beyond the
type; when a document's type doesn't say whether the news is good or bad, it is stored as neutral.
"""
from __future__ import annotations

import json
import logging
import re
import time
from datetime import date, datetime, timedelta, timezone
from html import unescape
from pathlib import Path
from zoneinfo import ZoneInfo

from .http import Http, SecNotConfigured

log = logging.getLogger(__name__)
WINDOW_DAYS = 24                      # calendar days kept: about 16 trading days
HKEX = "https://www1.hkexnews.hk"            # = hkex.NEWS; hkex needs numpy and pandas, which the live job doesn't install
HKEX_SEARCH = HKEX + "/search/titleSearchServlet.do"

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
    # A notice filed both as inside information and as a change of a director's details (Rule 13.51B(2)) rarely says in its
    # title what happened. Of the 45 published from 2022 to 2026, at least 40 were about an investigation, a detention, a
    # charge, a court case or an insolvency (read one by one, Dec 22, 2026).
    if "Inside Information" in cat and ("Biographical Details" in cat or "13.51" in up) and not re.search("Profit Warning|Trading Update", cat):
        return "legal"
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


SEC_LATEST = "https://www.sec.gov/cgi-bin/browse-edgar"
LATEST_FORMS = ("8-K", "6-K", "424B5", "NT 10", "SC TO-T", "DEFM14A")      # what us_latest reads: the forms classify_us knows


def parse_latest(text: str) -> list[dict]:
    """The SEC's list of latest filings (an Atom feed, newest first) as [{cik, d, t, k, f, i, u, acc}]; other forms and
    filings without news of note have k None."""
    out = []
    for e in re.findall(r"<entry>(.*?)</entry>", str(text or ""), re.S):
        title = unescape((re.search(r"<title>(.*?)</title>", e, re.S) or [None, ""])[1])
        m = re.match(r"\s*(.+?) - .*\((\d{10})\) \((.+?)\)\s*$", title, re.S)
        when, link = re.search(r"<updated>(.*?)</updated>", e), re.search(r'<link[^>]*href="([^"]+)"', e)
        acc = re.search(r"accession-number=([\d-]+)", e)
        if not m or not when or not acc:
            continue
        form, items = m[1].strip(), sorted(set(re.findall(r"Item (\d\.\d\d)", unescape(e))))
        day, clock = _new_york(when[1])
        out.append({"cik": int(m[2]), "role": m[3], "d": day, "t": clock, "k": classify_us(form, ",".join(items)), "f": form,
                    "i": ",".join(x for x in items if x != "9.01"), "u": unescape(link[1]) if link else None, "acc": acc[1]})
    return out


def us_latest(http: Http, since: datetime, seen: set[str] | None = None, forms=LATEST_FORMS, pages: int = 12, timeout: float = 40) -> tuple[list[dict], list[str]]:
    """Every filing of these forms accepted since `since`, for the whole market (newest first), and the forms that could not
    be read. Reads 100 at a time, back to `since` or to a page whose filings were all seen before."""
    out, missed, stamp = [], [], since.astimezone(ZoneInfo("America/New_York")).strftime("%Y-%m-%d %H:%M")
    for form in forms:
        for p in range(pages):
            text = http.get_text(SEC_LATEST, {"action": "getcurrent", "type": form, "company": "", "dateb": "", "owner": "include", "start": str(100 * p),
                                              "count": "100", "output": "atom"}, max_age=0, cache=False, timeout=timeout, retries=1)
            if not text or "<feed" not in text:
                missed.append(form)
                break
            rows = parse_latest(text)
            new = [r for r in rows if r["acc"] not in (seen or ())]
            out += [r for r in new if f'{r["d"]} {r["t"]}' >= stamp and r["f"].startswith(form)]
            if text.count("<entry>") < 100 or not new or (rows and f'{rows[-1]["d"]} {rows[-1]["t"]}' < stamp):
                break
    return sorted(out, key=lambda r: (r["d"], r["t"]), reverse=True), missed


# ---------------------------------------------------------------------- Hong Kong
def hk_day(http: Http, day: date, today: date, fresh: bool = False) -> list[dict] | None:
    """Every announcement published on one day (a past day is final and kept; today and yesterday are read again).
    fresh: ask for today's list anew and return None when that fails, instead of an earlier answer."""
    anew = {"cache": False, "retries": 1} if fresh and day == today else {}
    s = day.strftime("%Y%m%d")
    j = http.get_json(HKEX_SEARCH, {
        "sortDir": "0", "sortByOptions": "DateTime", "category": "0", "market": "SEHK", "stockId": "-1", "documentType": "-1",
        "fromDate": s, "toDate": s, "title": "", "searchType": "0", "t1code": "-2", "t2Gcode": "-2", "t2code": "-2",
        "rowRange": "4000", "lang": "E"}, max_age=None if (today - day).days > 2 else 1800, **anew)
    if not j:
        return None
    try:
        return json.loads(j["result"]) if j.get("result") else []
    except (KeyError, TypeError, ValueError):
        return None


def _hk_text(s: str) -> str:
    return re.sub(r"\s+", " ", unescape(re.sub(r"<br\s*/?>", " ", str(s or "")))).strip()


def hk_market(http: Http, since: date, today: date, fresh: bool = False) -> tuple[dict, list[str]]:
    """({stock code: [filings, newest first]}, days that could not be read). fresh: see hk_day."""
    by: dict[int, list[dict]] = {}
    missed, d = [], today
    while d >= since:
        rows = hk_day(http, d, today, fresh)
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
                   "h": title[:150], "u": HKEX + r["FILE_LINK"] if r.get("FILE_LINK") else None}
            for code in {int(x) for x in re.findall(r"\d{4,5}", str(r.get("STOCK_CODE")))}:
                by.setdefault(code, []).append(row)
        d -= timedelta(days=1)
    for v in by.values():
        v.sort(key=lambda x: (x["d"], x["t"]), reverse=True)
    return by, missed


# ---------------------------------------------------------------------- Hong Kong dividends: ex-dividend dates ahead
# On the ex-dividend date a share opens lower by about the dividend, and a buyer from that day on doesn't get it. Hong
# Kong companies and funds announce the date and amount on a standard form, which this reads.
DIVIDEND_FORM = "13251"               # HKEXnews document type "Dividend or Distribution (Announcement Form)"
USD_HKD = 7.8                         # the peg (7.75-7.85): at most 0.6% off
_FORM = {
    "ex": re.compile(r"Ex-dividend date (\d{1,2} [A-Z][a-z]+ \d{4})"),
    "paid": re.compile(r"the dividend will be paid ([A-Z]{3}) ([\d.,]+) per (?:(\d+) )?(?:share|unit)"),
    "declared": re.compile(r"Dividend declared ([A-Z]{3}) ([\d.,]+) per (?:(\d+) )?(?:share|unit)"),
    "rate": re.compile(r"Exchange rate ([A-Z]{3}) 1 : HKD ([\d.]+)"),
    "kind": re.compile(r"Dividend type (.{1,60}?) Dividend nature (\w+)"),
}


def parse_dividend_form(text: str) -> dict | None:
    """{"x" ex-dividend date, "ccy", "amt" per share or unit, "hkd" the rate to HK dollars on the form, "rmb" its RMB rate if it
    states one, "k" type, "up" it updates an earlier form}
    or None when the form has no ex-dividend date yet."""
    t = re.sub(r"\s+", " ", text or "")
    ex, kind = _FORM["ex"].search(t), _FORM["kind"].search(t)
    if not ex:
        return None
    try:
        x = datetime.strptime(ex.group(1), "%d %B %Y").date()
    except ValueError:
        return None
    m = _FORM["paid"].search(t) or _FORM["declared"].search(t)
    rates = dict(_FORM["rate"].findall(t))
    ccy = m.group(1) if m else None
    amt = float(m.group(2).replace(",", "")) / int(m.group(3) or 1) if m else None
    return {"x": x.isoformat(), "ccy": ccy, "amt": amt, "hkd": 1.0 if ccy == "HKD" else float(rates[ccy]) if rates.get(ccy) else None,
            "rmb": float(rates["RMB"]) if rates.get("RMB") else None, "k": "/".join(kind.groups()).lower() if kind else "", "up": "Status Update" in t}


def dividend_list(http: Http, start: date, end: date) -> list[dict] | None:
    """Every dividend form published from start to end (all companies and funds), or None when the list is incomplete."""
    out, d = [], start
    while d <= end:
        e = min(d + timedelta(days=9), end)
        j = http.get_json(HKEX_SEARCH, {
            "sortDir": "0", "sortByOptions": "DateTime", "category": "0", "market": "SEHK", "stockId": "-1", "documentType": "-1",
            "fromDate": d.strftime("%Y%m%d"), "toDate": e.strftime("%Y%m%d"), "title": "", "searchType": "1", "t1code": "10000", "t2Gcode": "-2",
            "t2code": DIVIDEND_FORM, "rowRange": "2000", "lang": "E"}, max_age=None if (end - e).days > 2 else 1800)
        if not j:
            return None
        try:
            out += json.loads(j["result"]) if j.get("result") else []
        except (KeyError, TypeError, ValueError):
            return None
        d = e + timedelta(days=1)
    return out


def current_dividends(rows: list[dict]) -> list[dict]:
    """One security's forms without those a later form replaced. A form marked "Update to previous announcement" replaces
    the one before it of the same type: same ex-dividend date, or up to 35 days apart when the date itself was changed."""
    kept: list[dict] = []
    waiting: list[dict] = []                                 # updates whose first announcement has not come up yet
    for r in sorted(rows, key=lambda q: (q["d"], q.get("t", "")), reverse=True):
        if any(u["k"] == r["k"] and u["x"] == r["x"] for u in kept):          # the same dividend, announced again
            if not r.get("up"):
                waiting = [u for u in waiting if (u["k"], u["x"]) != (r["k"], r["x"])]
            continue
        near = [u for u in waiting if u["k"] == r["k"]
                and abs((date.fromisoformat(u["x"]) - date.fromisoformat(r["x"])).days) <= 35]
        same = [u for u in near if u["x"] == r["x"]] or near
        if same:
            if not r.get("up"):
                waiting.remove(same[0])
            continue
        kept.append(r)
        if r.get("up"):
            waiting.append(r)
    return kept


def hk_dividends(http: Http, codes: dict[int, str], today: date, old: dict | None = None, first_days: int = 130, limit: int = 700,
                 budget: float = 1500) -> dict:
    """{"dividends": {id: [{"x" ex-dividend date, "a" HK dollars per share or None, "raw" as announced, "d", "t", "u", "k", "up"}]},
    "dividends_read": last day read, "rmb": HK dollars per RMB on the newest form that states it}: ex-dates from 10 days ago
    on. codes: {stock code: id}. The first time the forms of the last 130 days are read, later only new ones (old: the
    previous filings.json). When the list can't be read, the previous one stays. After `budget` seconds no further form is
    downloaded (about 30 a minute); the rest is read next time."""
    old = old or {}
    have = {i: list(v) for i, v in (old.get("dividends") or {}).items()}
    last, rmb = old.get("dividends_read"), old.get("rmb")
    start = max(date.fromisoformat(last) - timedelta(days=2), today - timedelta(days=first_days)) if last else today - timedelta(days=first_days)
    rows = dividend_list(http, start, today)
    if rows is None:
        log.warning("dividend forms not read; keeping the list read up to %s", last)
        return {"dividends": have, "dividends_read": last, "rmb": rmb}
    known = {q["u"] for v in have.values() for q in v}
    todo = []
    for r in rows:
        ids = {codes[int(c)] for c in re.findall(r"\d{4,5}", str(r.get("STOCK_CODE"))) if int(c) in codes}
        if ids and r.get("FILE_LINK") and HKEX + r["FILE_LINK"] not in known:
            todo.append((datetime.strptime(str(r["DATE_TIME"]), "%d/%m/%Y %H:%M"), ids, r))
    todo.sort(key=lambda q: q[0], reverse=True)
    new, unread, begun = [], len(todo[limit:]), time.monotonic()
    for n, (t, ids, r) in enumerate(todo[:limit]):
        if time.monotonic() - begun > budget:
            unread += len(todo[:limit]) - n
            log.warning("dividend forms: %.0f seconds spent, %d left for the next run", budget, unread)
            break
        from . import hkex
        text = hkex.pdf_text(http, HKEX + r["FILE_LINK"], str(r.get("NEWS_ID") or "") or None)
        if text is None:
            unread += 1
            continue
        f = parse_dividend_form(text)
        if f:
            new.append((t, ids, r, f))
    rate = next((f["rmb"] for _, _, _, f in new if f["rmb"]), None)                            # newest first
    rmb = rate or rmb
    for t, ids, r, f in new:
        fx = f["hkd"] or {"HKD": 1.0, "USD": USD_HKD, "RMB": rmb}.get(f["ccy"] or "")
        row = {"x": f["x"], "a": round(f["amt"] * fx, 4) if f["amt"] and fx else None, "raw": f"{f['ccy']} {f['amt']:.6g}" if f["amt"] else None,
               "d": t.date().isoformat(), "t": t.strftime("%H:%M"), "u": HKEX + r["FILE_LINK"], "k": f["k"], "up": f["up"]}
        for i in ids:
            have.setdefault(i, []).append(row)
    since = (today - timedelta(days=10)).isoformat()
    out = {i: sorted((q for q in current_dividends(v) if q["x"] >= since), key=lambda q: q["x"]) for i, v in have.items()}
    log.info("dividend forms: %d of %d new ones read, %d securities with an ex-dividend date from %s on", len(todo) - unread, len(todo),
             sum(bool(v) for v in out.values()), since)
    # forms that could not be read are tried again next time
    return {"dividends": {i: v for i, v in out.items() if v}, "dividends_read": today.isoformat() if not unread else last, "rmb": rmb}


# ---------------------------------------------------------------------- Hong Kong: days on which a share becomes another thing
# From such a day on a buyer no longer gets the new shares (or the free shares, or the shares of another company), or one share has become
# several: the price is on another scale, without anybody having won or lost. Prices, stops and forecasts from before don't hold after it.
CHANGE_TITLES = {                     # kind: (what the exchange's title search is asked for, what the title must say)
    "rights": (("RIGHTS ISSUE",), r"RIGHTS ISSUE"),
    "offer": (("OPEN OFFER", "PREFERENTIAL OFFER"), r"OPEN OFFER|PREFERENTIAL OFFER"),
    "bonus": (("BONUS ISSUE", "BONUS SHARES"), r"BONUS (?:ISSUE|SHARES)"),
    "split": (("SUBDIVISION", "SUB-DIVISION"), r"(?:SHARES?|UNITS?) SUB-?DIVISION|SUB-?DIVISION OF (?:\w+ ){0,3}(?:SHARES|UNITS)"),
    "merge": (("CONSOLIDATION",), r"(?:SHARES?|UNITS?) CONSOLIDATION|CONSOLIDATION OF (?:\w+ ){0,3}(?:SHARES|UNITS)"),
    "gift": (("IN SPECIE",), r"IN SPECIE"),
}
CHANGE_OFF = re.compile(r"LAPSE|TERMINAT|NOT (?:TO )?PROCEED|CANCEL|WITHDRAW")
_MONTHS = "January|February|March|April|May|June|July|August|September|October|November|December"
_DAY = rf"((?:\d{{1,2}}(?:st|nd|rd|th)? (?:{_MONTHS})|(?:{_MONTHS}) \d{{1,2}}),? 20\d\d)"
_EX = [re.compile(rf"\bex-? ?(?:rights?|entitlements?|distribution|bonus|all|dividend)(?! price)(?:(?!\bcum\b).){{0,110}}?{_DAY}", re.I)]
_EFFECTIVE = [re.compile(rf"(?:(?:become|became|becoming|becomes|take|took|taking) (?:effect(?:ive)?)|effective date)(?:(?!\bex-).){{0,110}}?{_DAY}", re.I)]
_FOR_EVERY = re.compile(r"(?:\((\d{1,4})\)|\b(\d{1,4})) (?:Rights?|Offer|Bonus) Shares? for every (?:[\w -]{1,30}\((\d{1,4})\)|(\d{1,4}))", re.I)
_PAID = re.compile(r"(?:Subscription|Offer) Price (?:of|:|is)? ?(?:approximately )?HK\$ ?([\d.]+\d)", re.I)


def parse_change(text: str, kind: str) -> dict | None:
    """{"x" the first day on the new scale, and for new shares "n" of them for every "per" held at "p" HK dollars} from the text of an
    announcement; None when it names no day. A day named most often counts (a circular repeats it, in the timetable and in the text)."""
    t = re.sub(r"(?:\s*[.…]){3,}\s*", " ", re.sub(r"\s+", " ", (text or "").replace("\ufffe", "-")))
    found: dict[date, int] = {}
    for pattern in (_EFFECTIVE + _EX if kind in ("split", "merge") else _EX):
        for m in pattern.finditer(t):
            s = re.sub(r"(?<=\d)(?:st|nd|rd|th)\b|,", "", m.group(1), flags=re.I).title()
            for form in ("%d %B %Y", "%B %d %Y"):
                try:
                    d = datetime.strptime(s, form).date()
                    found[d] = found.get(d, 0) + 1
                except ValueError:
                    continue
        if found:
            break
    if not found:
        return None
    out: dict = {"x": max(found, key=lambda d: (found[d], d)).isoformat()}
    m, q = _FOR_EVERY.search(t), _PAID.search(t)
    if kind in ("rights", "offer", "bonus") and m:
        n, per = int(m.group(1) or m.group(2)), int(m.group(3) or m.group(4))
        if n > 0 and per > 0:
            out.update(n=n, per=per)
            if q and kind != "bonus":
                out["p"] = float(q.group(1))
    return out


def change_factor(row: dict, last: float | None) -> float | None:
    """By how much one share is worth less from the day on, by the terms alone: new shares at a price, or for nothing (the exchange works out
    its previous close in the same way). None when the terms are not known."""
    if not last or not row.get("n") or not row.get("per") or (row["k"] != "bonus" and not row.get("p")):
        return None
    more = row["n"] / row["per"]
    f = (last + more * (row.get("p") or 0.0)) / (1 + more) / last
    return f if 0 < f < 1 else None                                      # new shares above the market price: nobody takes them, nothing changes


def title_search(http: Http, words: str, start: date, end: date) -> list[dict] | None:
    """Every announcement whose title has these words, from start to end (asked for month by month), or None when a part can't be read."""
    out, d = [], start
    while d <= end:
        e = min(d + timedelta(days=29), end)
        j = http.get_json(HKEX_SEARCH, {
            "sortDir": "0", "sortByOptions": "DateTime", "category": "0", "market": "SEHK", "stockId": "-1", "documentType": "-1",
            "fromDate": d.strftime("%Y%m%d"), "toDate": e.strftime("%Y%m%d"), "title": words, "searchType": "0", "t1code": "-2",
            "t2Gcode": "-2", "t2code": "-2", "rowRange": "2000", "lang": "E"}, max_age=None if (end - e).days > 2 else 1800)
        try:
            out += json.loads(j["result"]) if j.get("result") and j["result"] != "null" else []
        except (AttributeError, KeyError, TypeError, ValueError):
            return None
        d = e + timedelta(days=1)
    return out


def hk_changes(http: Http, codes: dict[int, str], today: date, old: dict | None = None, first_days: int = 130, limit: int = 60) -> dict:
    """{"changes": {id: [{"k" kind (CHANGE_TITLES), "x" first day on the new scale, "n", "per", "p", "h", "d", "t", "u"}]}, "changes_read"}: days from
    10 days ago on (200 for one with "s", the share count of before it, and "f", the factor of the older prices; both come from engine/run.py). The first time the titles of the last 130 days are searched, later only new ones; of several papers about the same thing
    the newest one that names a day counts. When a list or a paper can't be read, the earlier rows stay and it is tried again next time."""
    from . import hkex
    old = old or {}
    have = {i: [dict(q) for q in v] for i, v in (old.get("changes") or {}).items()}
    last = old.get("changes_read")
    start = max(date.fromisoformat(last) - timedelta(days=2), today - timedelta(days=first_days)) if last else today - timedelta(days=first_days)
    todo, whole = {}, True
    for kind, (asked, must) in CHANGE_TITLES.items():
        for words in asked:
            rows = title_search(http, words, start, today)
            if rows is None:
                whole = False
                continue
            for r in rows:
                title, cat = _hk_text(r.get("TITLE")), _hk_text(r.get("LONG_TEXT"))
                ids = {codes[int(c)] for c in re.findall(r"\d{4,5}", str(r.get("STOCK_CODE"))) if int(c) in codes}
                if ids and r.get("FILE_LINK") and re.search(must, title.upper()) and not cat.startswith(("Proxy Forms", "(Cancelled")):
                    todo[(kind, r["FILE_LINK"])] = (datetime.strptime(str(r["DATE_TIME"]), "%d/%m/%Y %H:%M"), kind, ids, title, r)
    begun = time.monotonic()
    for t, kind, ids, title, r in sorted(todo.values(), key=lambda q: q[0])[-limit:]:
        if time.monotonic() - begun > 300:
            whole = False
            break
        u, d = HKEX + r["FILE_LINK"], t.date().isoformat()
        if all(any(q["u"] == u and q["k"] == kind for q in have.get(i, [])) for i in ids):
            continue
        off = bool(CHANGE_OFF.search(title.upper()))
        text = None if off else hkex.pdf_text(http, u, str(r.get("NEWS_ID") or "") or None)
        if text is None and not off:
            whole = False
            continue
        got = None if off else parse_change(text, kind)
        if not off and (got is None or date.fromisoformat(got["x"]) < t.date() - timedelta(days=5)):
            continue                                                     # names no day yet, or one of an earlier change
        for i in ids:
            rows = have.setdefault(i, [])
            same = [q for q in rows if q["k"] == kind and q["d"] <= d and (off and q["x"] > d or got and abs((date.fromisoformat(q["x"]) - date.fromisoformat(got["x"])).days) <= 90)]
            rows[:] = [q for q in rows if q not in same]
            if got:
                kept = {k: v for q in same for k, v in q.items() if k in ("n", "per", "p", "s") or k == "f" and q["x"] == got["x"]}
                rows.append({"k": kind, **kept, **got, "h": title[:150], "d": d, "t": t.strftime("%H:%M"), "u": u})
    since = (today - timedelta(days=10)).isoformat()
    long = (today - timedelta(days=200)).isoformat()                       # with the share count of before it: until the new shares are in the count on file
    out = {i: sorted((q for q in v if q["x"] >= (long if q.get("s") and q.get("f") else since)), key=lambda q: q["x"]) for i, v in have.items()}
    log.info("rights issues, bonus shares, splits and gifts of shares: %d papers of our names since %s; days from %s on: %s", len(todo), start, since,
             {i: [(q["k"], q["x"]) for q in v] for i, v in out.items() if v})
    return {"changes": {i: v for i, v in out.items() if v}, "changes_read": today.isoformat() if whole else last}


# ---------------------------------------------------------------------- everything together
def collect(http: Http, metas: list[dict], today: date | None = None, window: int = WINDOW_DAYS, keep_buybacks: int = 2,
            old: dict | None = None, form_seconds: float = 1500) -> dict:
    """metas: [{"id", "market", "is_etf", "cik" (US), "hk_code" (HK)}]. Returns the content of filings.json:
    {"generated_utc", "window_days", "since", "read": {market: number of stocks whose news was read}, "missed": {...},
     "securities": {id: [filings]}, "results": {id: [results days]}, "dividends": see hk_dividends, "changes": see hk_changes}. A stock that is not in "read"
    could not be checked; a stock that was read and has no entry filed nothing of note. old: the previous filings.json; form_seconds: the most time to spend on dividend forms."""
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
    codes = {int(m["hk_code"]): m["id"] for m in metas if m.get("market") == "HK" and m.get("hk_code")}       # funds pay dividends too
    if codes:
        try:
            out.update(hk_dividends(http, codes, today, old, budget=form_seconds))
        except Exception as exc:  # noqa: BLE001  (the news list is complete without it)
            log.warning("dividend forms failed: %s", exc)
            out.update({k: old[k] for k in ("dividends", "dividends_read", "rmb") if old and k in old})
        try:
            out.update(hk_changes(http, codes, today, old))
        except Exception as exc:  # noqa: BLE001
            log.warning("announcements of new shares and splits failed: %s", exc)
            out.update({k: old[k] for k in ("changes", "changes_read") if old and k in old})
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


def refresh(http: Http, data: Path, today: date | None = None) -> dict | None:
    """Read the official news again between two full runs, for the stocks on the site, and rewrite data/filings.json.
    The old file stays when either market could not be read about as completely as before. Returns what was read."""
    from . import universe
    path = data / "filings.json"
    try:
        old = json.loads(path.read_text()) if path.exists() else {}
        index = json.loads((data / "index.json").read_text())
    except ValueError:
        return None
    stocks, funds = [x for x in index if x.get("t") != "ETF"], [x for x in index if x.get("t") == "ETF" and x["m"] == "HK"]
    try:
        u = universe.us_universe(http) if any(x["m"] == "US" for x in stocks) else None
    except SecNotConfigured:
        u = None
    cik = {i: int(c) for i, c in zip(u["id"], u["cik"]) if c == c and c is not None} if u is not None else {}
    metas = [{"id": x["id"], "market": x["m"], "cik": cik.get(x["id"]), "hk_code": int(x["s"]) if x["m"] == "HK" else None} for x in stocks]
    metas += [{"id": x["id"], "market": "HK", "is_etf": True, "hk_code": int(x["s"])} for x in funds]
    new = collect(http, metas, today=today, old=old, form_seconds=600)          # this job has 30 minutes in all
    new.pop("results", None)
    was = old.get("read") or {}
    short = [m for m in set(was) | {x["m"] for x in stocks} if new["read"].get(m, 0) < 0.95 * max(was.get(m, 0), 1)]
    if short:
        log.warning("official company news not refreshed: %s not read completely; keeping the list of %s", ", ".join(sorted(short)), old.get("generated_utc"))
        return None
    path.write_text(json.dumps(new, ensure_ascii=False, separators=(",", ":")))
    log.info("official company news refreshed: read for %s stocks, %d with news", new["read"], len(new["securities"]))
    return new["read"]
