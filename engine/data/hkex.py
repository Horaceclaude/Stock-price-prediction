"""Hong Kong data from HKEX, HKEXnews and the SFC (all free, no keys).

- List of securities (board lots, trading currency)
- Results announcements (exact release time = point-in-time) and their PDF text
- A parser for the main lines of the consolidated statements in those PDFs
- Directors' dealings (Disclosure of Interests daily summaries)
- Daily short-selling turnover and SFC weekly aggregated short positions
- Stock-option settlement prices and implied volatility (RP006 files)
- The exchange's own daily quotations (close, high, low, volume), to check and repair the price history
"""
from __future__ import annotations

import csv
import gzip
import io
import json
import logging
import re
import zipfile
from datetime import date, datetime, timedelta
from html import unescape
from pathlib import Path

import numpy as np
import pandas as pd

from .. import config
from .http import Http

log = logging.getLogger(__name__)

NEWS = "https://www1.hkexnews.hk"
MONTHS = {m: i for i, m in enumerate(["JANUARY", "FEBRUARY", "MARCH", "APRIL", "MAY", "JUNE", "JULY", "AUGUST",
                                      "SEPTEMBER", "OCTOBER", "NOVEMBER", "DECEMBER"], start=1)}


# ---------------------------------------------------------------- securities list
def list_securities(http: Http) -> pd.DataFrame:
    raw = http.get("https://www.hkex.com.hk/eng/services/trading/securities/securitieslists/ListOfSecurities.xlsx",
                   max_age=86400)
    if raw is None:
        return pd.DataFrame()
    df = pd.read_excel(io.BytesIO(raw), header=2)
    df.columns = [str(c).split("\n")[0].strip() for c in df.columns]
    df = df[df["Category"].isin(["Equity", "Real Estate Investment Trusts"])].copy()
    df["code"] = pd.to_numeric(df["Stock Code"], errors="coerce")
    df = df[df["code"].notna() & (df["code"] < 80000)]  # 8xxxx are RMB counters of the same shares
    df["code"] = df["code"].astype(int)
    df["board_lot"] = pd.to_numeric(df["Board Lot"].astype(str).str.replace(",", ""), errors="coerce").fillna(1).astype(int)
    return pd.DataFrame({
        "code": df["code"], "name": df["Name of Securities"].astype(str).str.strip(),
        "board": np.where(df["Sub-Category"].astype(str).str.contains("GEM"), "GEM", "Main Board"),
        "board_lot": df["board_lot"], "currency": df["Trading Currency"].astype(str),
        "shortsell_eligible": df["Shortsell Eligible"].astype(str).eq("Y"),
        "is_reit": df["Category"].eq("Real Estate Investment Trusts"),
        "stamp_duty": (df["Subject to Stamp Duty"].astype(str).str.strip().str.upper().eq("Y")
                       if "Subject to Stamp Duty" in df else True),
    }).reset_index(drop=True)


def chinese_names(http: Http) -> dict[int, str]:
    """Official Chinese short names by stock code (騰訊控股, 小米集團－Ｗ), from HKEX's Chinese securities list.
    Used to recognize Hong Kong securities in Chinese video titles; empty when the list is unavailable."""
    raw = http.get("https://www.hkex.com.hk/chi/services/trading/securities/securitieslists/ListOfSecurities_c.xlsx",
                   max_age=7 * 86400)
    if raw is None:
        return {}
    try:
        df = pd.read_excel(io.BytesIO(raw), header=2)
        df.columns = [str(c).split("\n")[0].strip() for c in df.columns]
        code = pd.to_numeric(df["股份代號"], errors="coerce")
        keep = code.notna() & df["分類"].isin(["股本", "交易所買賣產品", "房地產投資信託基金"])
        return dict(zip(code[keep].astype(int), df.loc[keep, "股份名稱"].astype(str).str.strip()))
    except (KeyError, ValueError) as e:
        log.warning("HKEX Chinese securities list not readable: %s", e)
        return {}


def list_etps(http: Http) -> pd.DataFrame:
    """Exchange traded products (ETFs and leveraged & inverse products) from the same HKEX list.
    ETF trades are exempt from Hong Kong stamp duty; the list's own column is used for that."""
    raw = http.get("https://www.hkex.com.hk/eng/services/trading/securities/securitieslists/ListOfSecurities.xlsx",
                   max_age=86400)
    if raw is None:
        return pd.DataFrame()
    df = pd.read_excel(io.BytesIO(raw), header=2)
    df.columns = [str(c).split("\n")[0].strip() for c in df.columns]
    df = df[df["Category"].eq("Exchange Traded Products")].copy()
    df["code"] = pd.to_numeric(df["Stock Code"], errors="coerce")
    df = df[df["code"].notna() & (df["code"] < 80000)]
    df["code"] = df["code"].astype(int)
    df["board_lot"] = pd.to_numeric(df["Board Lot"].astype(str).str.replace(",", ""), errors="coerce").fillna(1).astype(int)
    stamp = df["Subject to Stamp Duty"].astype(str).str.strip().str.upper().eq("Y") if "Subject to Stamp Duty" in df else False
    return pd.DataFrame({
        "code": df["code"], "name": df["Name of Securities"].astype(str).str.strip(),
        "board_lot": df["board_lot"], "currency": df["Trading Currency"].astype(str),
        "shortsell_eligible": df["Shortsell Eligible"].astype(str).eq("Y"),
        "leveraged_inverse": df["Sub-Category"].astype(str).str.contains("Leveraged|Inverse", case=False),
        "stamp_duty": stamp,
    }).reset_index(drop=True)


# ---------------------------------------------------------------- HKEXnews
def stock_id(http: Http, code: int) -> int | None:
    txt = http.get_text(f"{NEWS}/search/prefix.do", {"callback": "callback", "lang": "EN", "type": "A",
                                                    "name": f"{code:05d}", "market": "SEHK"}, max_age=None)
    if not txt:
        return None
    m = re.search(r"\((\{.*\})\)", txt, re.S)
    if not m:
        return None
    for s in json.loads(m.group(1)).get("stockInfo", []):
        if s.get("code") == f"{code:05d}":
            return int(s["stockId"])
    return None


def results_announcements(http: Http, sid: int, years_back: int = 12) -> list[dict]:
    """Final (13300) and interim (13400) results announcements with their exact release time."""
    out = []
    frm = (date.today() - timedelta(days=365 * years_back)).strftime("%Y%m%d")
    for t2, kind in [("13300", "final"), ("13400", "interim")]:
        j = http.get_json(f"{NEWS}/search/titleSearchServlet.do", {
            "sortDir": "0", "sortByOptions": "DateTime", "category": "0", "market": "SEHK", "stockId": str(sid),
            "documentType": "-1", "fromDate": frm, "toDate": date.today().strftime("%Y%m%d"), "title": "",
            "searchType": "1", "t1code": "10000", "t2Gcode": "-2", "t2code": t2, "rowRange": "200", "lang": "E"},
            max_age=3 * 86400)
        if not j:
            continue
        try:
            rows = json.loads(j["result"])
        except (KeyError, TypeError, ValueError):
            continue
        for r in rows:
            link = r.get("FILE_LINK", "")
            if not link.lower().endswith(".pdf"):
                continue
            title = unescape(re.sub(r"\s+", " ", r.get("TITLE", ""))).strip()
            out.append({"released": datetime.strptime(r["DATE_TIME"], "%d/%m/%Y %H:%M"), "title": title,
                        "url": NEWS + link, "kind": kind, "news_id": r.get("NEWS_ID"),
                        "period_end": period_end_from_title(title)})
    return sorted(out, key=lambda x: x["released"])


def period_end_from_title(title: str) -> date | None:
    m = re.search(r"ENDED\s+(\d{1,2})(?:ST|ND|RD|TH)?\s+([A-Z]+),?\s+(\d{4})", title.upper())
    if m and m.group(2) in MONTHS:
        try:
            return date(int(m.group(3)), MONTHS[m.group(2)], int(m.group(1)))
        except ValueError:
            return None
    m = re.search(r"ENDED\s+([A-Z]+)\s+(\d{1,2}),?\s+(\d{4})", title.upper())
    if m and m.group(1) in MONTHS:
        try:
            return date(int(m.group(3)), MONTHS[m.group(1)], int(m.group(2)))
        except ValueError:
            return None
    return None


def pdf_text(http: Http, url: str, news_id: str | None = None) -> str | None:
    """Download a PDF once, keep only its extracted text (gzip) in the cache."""
    import pypdfium2 as pdfium

    key = news_id or re.sub(r"\W", "_", url)[-60:]
    path = Path(config.CACHE) / "hk_text" / f"{key}.txt.gz"
    if path.exists():
        with gzip.open(path, "rt", encoding="utf-8") as fh:
            return fh.read()
    raw = http.get(url, cache=False)
    if raw is None:
        return None
    try:
        pdf = pdfium.PdfDocument(raw)
        pages = [pdf[i].get_textpage().get_text_range() for i in range(min(len(pdf), 400))]
    except Exception as exc:  # corrupt / encrypted PDF
        log.warning("PDF parse failed %s: %s", url, exc)
        return None
    text = "\f".join(p.replace("\r", "") for p in pages)
    path.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(path, "wt", encoding="utf-8") as fh:
        fh.write(text)
    return text


# ---------------------------------------------------------------- the exchange's own daily prices
_QUOTE = re.compile(r"^[*#+@% ]*?(\d{1,5}) (.{16}) ([A-Z]{3}) +([\d.,]+|-|N/A) +([\d.,]+|-|N/A) +([\d.,]+|-|N/A) +([\d,]+|-)\s*$")
_QUOTE2 = re.compile(r"^\s{20,}([\d.,]+|-|N/A) +([\d.,]+|-|N/A) +([\d.,]+|-|N/A) +([\d,]+|-)\s*$")
_HALTED = re.compile(r"^[*#+@% ]*?(\d{1,5}) (.{16}) ([A-Z]{3}) +TRADING SUSPENDED")
_SALE = re.compile(r"(?<![\w.,-])([A-Z]?)([\d,]+)-(\d[\d.]*)")


def _quote_num(s: str) -> float | None:
    try:
        return float(s.replace(",", ""))
    except ValueError:
        return None            # "-" or "N/A": no price that day


def parse_daily_quotations(text: str) -> dict[int, dict]:
    """{stock code: {"n" name, "c" close, "h" high, "l" low, "v" shares traded, "t" turnover, "o" first matched trade, "p" previous
    close, "ccy"}} from HKEX's "Daily Quotations" page (Main Board and trading-only stocks). A share without a trade has no high,
    low, volume or turnover; its close is the exchange's nominal price. A suspended share has only {"n", "ccy", "x": 1}."""
    text = re.sub(r"<[^>]+>", "", text).replace("&amp;", "&").replace("\r", "")
    cut = re.search(r"^ +SALES RECORDS FOR ALL STOCKS\s*$", text, re.M)
    head, sales = (text[:cut.start()], text[cut.end():]) if cut else (text, "")
    out: dict[int, dict] = {}
    lines = head.split("\n")
    for a, b in zip(lines, lines[1:]):
        m = _QUOTE.match(a)
        q = _QUOTE2.match(b) if m else None
        x = None if m else _HALTED.match(a)
        if x and int(x.group(1)) < 10000:
            out.setdefault(int(x.group(1)), {"n": x.group(2).strip(), "ccy": x.group(3), "x": 1})
        if q is None or int(m.group(1)) >= 10000 or int(m.group(1)) in out:   # 5-digit codes: warrants, bonds
            continue
        out[int(m.group(1))] = {"n": m.group(2).strip(), "ccy": m.group(3), "p": _quote_num(m.group(4)), "h": _quote_num(m.group(6)), "v": _quote_num(m.group(7)),
                                "c": _quote_num(q.group(1)), "l": _quote_num(q.group(3)), "t": _quote_num(q.group(4))}
    end = re.search(r"^ +SALES RECORDS OVER", sales, re.M)
    code = None
    for line in (sales[:end.start()] if end else sales).split("\n"):
        m = re.match(r"^ {0,4}(\d{1,5}) .{16}(.*)$", line)
        if m and not line.startswith("      "):
            code, line = int(m.group(1)), m.group(2)
        if code not in out or out[code].get("o"):
            continue
        # the first trade matched by the system: letters mark odd lots, manual, special-lot and pre-opening direct trades
        for kind, _, price in _SALE.findall(line):
            if kind in ("", "Y", "U"):
                out[code]["o"] = float(price)
                break
    return out


def saved_quotations() -> dict[date, dict[int, dict]]:
    """Official prices kept with the code (hk_quotes.json: funds only, the days on which the price source was wrong), in
    the form of daily_quotations. They are there because the exchange's site does not answer GitHub's computers for the
    daily file (Dec 22, 2026: every request refused)."""
    try:
        j = json.loads((Path(__file__).parent / "hk_quotes.json").read_text(encoding="utf-8"))
        return {date.fromisoformat(d): {int(c): dict(zip("chlvo", r)) for c, r in t.items()} for d, t in j["days"].items()}
    except (OSError, ValueError, KeyError, TypeError) as exc:
        log.warning("saved Hong Kong prices not read: %s", exc)
        return {}


def archived_quotations(day: date) -> dict[int, dict]:
    """One trading day's official prices from the archive of the whole market (scripts/hk_market_log.py), in the form of
    daily_quotations; empty when the archive doesn't have the day."""
    path = Path(config.STORE) / "hk_market" / f"{day:%Y-%m}.csv.gz"
    if not path.exists():
        return {}
    with gzip.open(path, "rt", encoding="utf-8", newline="") as fh:
        rows = [r for r in csv.DictReader(fh) if r["date"] == day.isoformat()]
    return {int(r["code"]): {k: _quote_num(r[c]) for k, c in (("c", "close"), ("h", "high"), ("l", "low"), ("v", "volume"), ("o", "open"))} for r in rows}


def archived_market(codes, since: date) -> dict[date, dict[int, dict]]:
    """Every archived trading day from `since` on, for the given stock codes, in the form of daily_quotations."""
    out: dict[date, dict[int, dict]] = {}
    for path in sorted((Path(config.STORE) / "hk_market").glob("*.csv.gz")):
        if path.name[:7] < f"{since:%Y-%m}":
            continue
        with gzip.open(path, "rt", encoding="utf-8", newline="") as fh:
            for r in csv.DictReader(fh):
                d, c = date.fromisoformat(r["date"]), int(r["code"])
                if d >= since:
                    day = out.setdefault(d, {})
                    if c in codes:
                        day[c] = {k: _quote_num(r[n]) for k, n in (("c", "close"), ("h", "high"), ("l", "low"), ("v", "volume"), ("o", "open"), ("p", "prev"))}
    return out


def saved_changes() -> dict[int, list[tuple[date, float]]]:
    """Days before the archive on which the exchange printed another previous close than the last one (price_changes), kept with the code."""
    try:
        j = json.loads((Path(__file__).parent / "hk_quotes.json").read_text(encoding="utf-8"))
        return {int(c): [(date.fromisoformat(d), before / close) for d, close, before in rows] for c, rows in j["changes"].items()}
    except (OSError, ValueError, KeyError, TypeError) as exc:
        log.warning("saved changes of Hong Kong prices not read: %s", exc)
        return {}


def price_changes(quotes: dict[date, dict[int, dict]], shut) -> dict[int, list[tuple[date, float]]]:
    """{stock code: [(day, factor)]}: the days on which the exchange itself puts the previous close on another scale. Its daily file prints
    the previous close already lowered for what a buyer no longer gets from that day on: a dividend, the right to buy new shares, free
    shares, shares of another company. factor: that price / the last close (China Resources Land on December 30, 2026: 26.203 / 26.86).
    quotes: consecutive days are compared, so a day that is missing hides a change, but never makes one up."""
    out: dict[int, list] = {}
    days = sorted(quotes)
    for a, b in zip(days, days[1:]):
        n = (b - a).days
        if any((x := a + timedelta(days=k)).weekday() < 5 and x.isoformat() not in shut for k in range(1, n)):
            continue
        for c, q in quotes[b].items():
            p, last = q.get("p"), (quotes[a].get(c) or {}).get("c")
            if p and last and abs(p / last - 1) > 2e-4:
                out.setdefault(c, []).append((b, p / last))
    return out


def daily_quotations(http: Http, day: date) -> dict[int, dict] | None:
    """One trading day's official prices. The page is about 20 MB, so only the parsed table is kept (for good: a past
    day never changes). None when the exchange has no page for the day (holiday, or not published yet)."""
    path = Path(config.CACHE) / "hk_quotes" / f"{day:%Y%m%d}.json.gz"
    if path.exists():
        with gzip.open(path, "rt", encoding="utf-8") as fh:
            return {int(k): v for k, v in json.load(fh).items()}
    raw = http.get(f"https://www.hkex.com.hk/eng/stat/smstat/dayquot/d{day:%y%m%d}e.htm", cache=False, timeout=60, retries=0)
    if raw is None:
        return None
    text = raw.decode("latin-1")
    if f"DATE: {day.day:02d} {day:%b}".upper() not in text[:20000].upper():
        log.warning("daily quotations of %s: the page shows another date", day)
        return None
    out = parse_daily_quotations(text)
    if len(out) < 1500:
        log.warning("daily quotations of %s: only %d rows read, not used", day, len(out))
        return None
    path.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(path, "wt", encoding="utf-8") as fh:
        json.dump(out, fh, separators=(",", ":"))
    return out


# ---------------------------------------------------------------- statement parser
_NUM = r"\(?-?\d{1,3}(?:,\d{3})+(?:\.\d+)?\)?|\(?-?\d+(?:\.\d+)?\)?"
_NUM_RE = re.compile(rf"(?<![\w.])({_NUM}|[–—-])(?![\w])")
_UNIT_RE = re.compile(r"(RMB|HK\$|HKD|US\$|USD|S\$|NT\$|MOP|JPY|EUR|GBP|£|€)\s*[’'‘`]?\s*(million|mn|m\b|000|thousand|billion)",
                      re.I)
_CCY = {"RMB": "CNY", "HK$": "HKD", "HKD": "HKD", "US$": "USD", "USD": "USD", "S$": "SGD", "NT$": "TWD",
        "MOP": "MOP", "JPY": "JPY", "EUR": "EUR", "€": "EUR", "GBP": "GBP", "£": "GBP"}
_MULT = {"million": 1e6, "mn": 1e6, "m": 1e6, "000": 1e3, "thousand": 1e3, "billion": 1e9}

# statement titles, also with the words interim reports put in front ("Unaudited Consolidated Statement of Profit or
# Loss", "Interim Condensed Consolidated Balance Sheet"), as banks' interim reports do
_PRE = r"^\s*(?:(?:UNAUDITED|AUDITED|REVIEWED|INTERIM|CONDENSED|SUMMARY|SUMMARISED|SUMMARIZED)\s+)*"
_HEAD = {
    "income": re.compile(_PRE + r"CONSOLIDATED\s+(INCOME\s+STATEMENT|STATEMENT\s+OF\s+(PROFIT\s+OR\s+LOSS|COMPREHENSIVE\s+INCOME|INCOME))", re.I | re.M),
    "balance": re.compile(_PRE + r"CONSOLIDATED\s+(STATEMENT\s+OF\s+FINANCIAL\s+POSITION|BALANCE\s+SHEET)", re.I | re.M),
    "cashflow": re.compile(_PRE + r"CONSOLIDATED\s+(STATEMENT\s+OF\s+CASH\s+FLOWS?|CASH\s+FLOW\s+STATEMENT)", re.I | re.M),
}


def _numeric_lines(page: str) -> int:
    return sum(1 for ln in page.split("\n") if len(_NUM_RE.findall(ln)) >= 2)
_FIELDS = {
    "income": [
        ("revenue", r"^(total )?revenues?$|^turnover$|^revenue from (contracts|operations)|^total (operating )?income$|^operating income$"
                    r"|^(total )?operating revenues?$|^(total )?net revenues?$"),
        ("cogs", r"^cost of (sales|revenues?|goods sold|services)"),
        ("gross_profit", r"^gross profit"),
        ("operating_income", r"^operating profit|^profit from operations|^operating (profit|income) before"),
        ("interest_expense", r"^finance costs?$|^interest expense"),
        ("pretax_income", r"^(\(loss\)/)?profit(/\(loss\))? before (income )?tax|^(loss|profit) before taxation"),
        ("income_tax", r"^income tax( expense| credit|\b)|^taxation$|^tax(ation)? (expense|charge)"),
    ],
    "balance": [
        ("total_assets", r"^total assets$"),
        ("total_liabilities", r"^total liabilities$"),
        ("current_assets", r"^total current assets$"),
        ("current_liabilities", r"^total current liabilities$"),
        ("equity", r"^(total )?equity attributable to (the )?(owners|equity holders|shareholders|ordinary shareholders)"),
        ("total_equity", r"^total equity$"),
        ("cash", r"^cash and cash equivalents$|^cash and bank balances$"),
    ],
    "cashflow": [
        ("cfo", r"^net cash (flows? )?(generated from|from|inflow from|\(used in\)/generated from|generated from/\(used in\)|used in/generated from)( the)? operating activities"),
        ("capex", r"^(purchases?|payments?|additions?) (of|for|to) (property,? plant and equipment|fixed assets)"),
        ("dividends_paid", r"^dividends? paid( to (the )?(owners|shareholders|equity holders))?"),
    ],
}


def _to_num(tok: str) -> float:
    if tok in ("-", "–", "—"):
        return 0.0
    neg = tok.startswith("(") and tok.endswith(")")
    t = tok.strip("()").replace(",", "")
    try:
        v = float(t)
    except ValueError:
        return np.nan
    return -v if neg else v


def _split_line(line: str):
    """Return (label, [numbers]) where numbers are the trailing numeric tokens of the line."""
    toks = list(_NUM_RE.finditer(line))
    if len(toks) < 2:
        return None, []
    # keep the trailing run of numeric tokens
    nums = []
    end = len(line.rstrip())
    for m in reversed(toks):
        if line[m.end():end].strip() == "":
            nums.append(m.group(1))
            end = m.start()
        else:
            break
    nums.reverse()
    label = line[:end].strip()
    # a convenience-currency column printed before the label, as in CK Hutchison's " 35,330 Revenue 4, 5 275,575 262,497"
    label = re.sub(r"^(?:\(?-?\d[\d,]*(?:\.\d+)?\)?|[–—-])\s+(?=[A-Za-z(])", "", label)
    # trailing note references: "4", "4, 5", "34 (a)", "2(b)"
    label = re.sub(r"(?:\s+\d+(?:\s*\(\w\))?(?:\s*,\s*\d+(?:\s*\(\w\))?)*,?)+$", "", label)
    # "Turnover 3 & 4" (the last note number was read as part of the figures), "Revenue (note)", "Revenue (notes 3, 4)"
    label = re.sub(r"(?:\s+\d+)?\s+(?:&|and)$", "", label)
    label = re.sub(r"\s*\((?:note|notes)\b[^)]*\)$", "", label, flags=re.I)
    label = re.sub(r"^[\s–—\-•·]+", "", label).strip().lower()
    # numbered lines in mainland-style statements: "1. Total operating revenue", "I. Total operating revenue"
    label = re.sub(r"^(?:\d{1,2}|[ivx]{1,4})[.)、]\s*", "", label)
    return label, [_to_num(t) for t in nums]


def parse_statements(text: str) -> dict:
    """Extract current and prior-year values of the main statement lines from a results announcement."""
    if not text:
        return {}
    pages = text.split("\f")
    out: dict = {"current": {}, "prior": {}}
    units = []
    for stmt, pattern in _HEAD.items():
        idx = next((i for i, p in enumerate(pages) if pattern.search(p) and _numeric_lines(p) >= 8), None)
        if idx is None:
            continue
        block = "\n".join(pages[idx: idx + 3])
        units += [(_CCY.get(m.group(1).upper().replace("’", ""), m.group(1).upper()), m.group(2).lower())
                  for m in _UNIT_RE.finditer(block[:3000])]
        lines = block.split("\n")
        attributable = False
        eps_section = False
        for ln in lines:
            label, nums = _split_line(ln)
            low = ln.strip().lower()
            if "attributable to" in low:
                attributable = True
            if "per share" in low and ("earnings" in low or "loss" in low):
                eps_section = True
            if label is None or len(nums) < 2:
                continue
            cur, pri = nums[-2], nums[-1]
            if stmt == "income":
                if attributable and "net_income" not in out["current"] and re.match(
                        r"^(equity holders|owners|shareholders|equity shareholders|ordinary shareholders|holders of ordinary shares)( of the (company|bank|parent))?", label):
                    out["current"]["net_income"], out["prior"]["net_income"] = cur, pri
                    continue
                if "net_income" not in out["current"] and re.match(
                        r"^(net )?profit(/\(loss\))?( for the (year|period))? attributable to (the )?(ordinary shareholders|owners|equity holders|shareholders|equity shareholders)", label):
                    out["current"]["net_income"], out["prior"]["net_income"] = cur, pri
                    continue
                if eps_section and re.match(r"^(\W*)?(basic|- basic|basic and diluted)", label):
                    out["current"].setdefault("eps_basic", cur)
                    out["prior"].setdefault("eps_basic", pri)
                    if "diluted" in label:
                        out["current"].setdefault("eps_diluted", cur)
                        out["prior"].setdefault("eps_diluted", pri)
                    continue
                if eps_section and re.match(r"^(\W*)?diluted", label):
                    out["current"].setdefault("eps_diluted", cur)
                    out["prior"].setdefault("eps_diluted", pri)
                    continue
            for field, rx in _FIELDS[stmt]:
                if field not in out["current"] and re.search(rx, label):
                    out["current"][field], out["prior"][field] = cur, pri
                    break
    if not out["current"]:
        return {}
    ccy, unit = (max(set(units), key=units.count) if units else (None, None))
    if ccy is None:  # statements in whole units: infer the currency from how often it is mentioned
        counts = {c: len(re.findall(rx, text[:300000])) for c, rx in
                  [("CNY", r"RMB|Renminbi"), ("HKD", r"HK\$|Hong Kong dollars?"), ("USD", r"US\$|United States dollars?")]}
        best = max(counts, key=counts.get)
        ccy = best if counts[best] > 0 else None
    mult = _MULT.get(unit, 1.0) if unit else 1.0
    cents = bool(re.search(r"\b(hk |us |rmb )?cents\b", text[:200000], re.I))
    for side in ("current", "prior"):
        for k, v in list(out[side].items()):
            if k.startswith("eps"):
                out[side][k] = v / 100.0 if cents and abs(v) > 5 else v
            else:
                out[side][k] = v * mult
        for k in ("revenue", "total_assets", "equity", "total_equity", "total_liabilities", "net_income",
                  "pretax_income", "operating_income", "gross_profit"):
            if out[side].get(k) == 0:
                out[side].pop(k)  # a dash in the revenue line is not a real zero
        if "revenue" not in out[side] and "gross_profit" in out[side] and "cogs" in out[side]:
            out[side]["revenue"] = out[side]["gross_profit"] + abs(out[side]["cogs"])
        if "equity" not in out[side] and "total_equity" in out[side]:
            out[side]["equity"] = out[side]["total_equity"]
        if "capex" in out[side]:
            out[side]["capex"] = abs(out[side]["capex"])
        if "dividends_paid" in out[side]:
            out[side]["dividends_paid"] = abs(out[side]["dividends_paid"])
        if "cogs" in out[side]:
            out[side]["cogs"] = abs(out[side]["cogs"])
        if "income_tax" in out[side]:
            out[side]["income_tax"] = abs(out[side]["income_tax"])
        if "interest_expense" in out[side]:
            out[side]["interest_expense"] = abs(out[side]["interest_expense"])
    out["currency"] = ccy
    out["unit"] = unit
    return out


# ---------------------------------------------------------------- leasing businesses
# Words a lessor uses about its own business. A company that only rents its offices or planes (a lessee) talks about
# "lease liabilities" and "right-of-use assets" instead, so those are not counted.
_LEASING_RE = re.compile(r"(?:finance\s+)?lease\s+receivables?|net\s+investments?\s+in\s+(?:the\s+)?(?:finance\s+)?leases?"
                         r"|leasing\s+(?:business|income|revenue|segment|services|assets|portfolio)"
                         r"|(?:aircraft|ship|vessel|equipment|financial|finance)\s+leasing", re.I)


def leasing_mentions(text: str | None) -> int | None:
    """How often a results announcement talks about lease receivables and a leasing business (first 300,000
    characters). None without a text."""
    if not text:
        return None
    return len(_LEASING_RE.findall(text[:300000]))


# ---------------------------------------------------------------- directors' dealings
def di_daily(http: Http, day: date) -> pd.DataFrame:
    """Directors' on-exchange purchases (code 1101) and sales (code 1201) from the DI daily summary."""
    url = f"https://di.hkex.com.hk/di/summary/DSM{day:%Y%m%d}C2.htm"
    html = http.get_text(url, max_age=None if day < date.today() - timedelta(days=3) else 6 * 3600)
    if not html:
        return pd.DataFrame()
    rows = []
    for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", html, re.S | re.I):
        cells = [re.sub(r"\s+", " ", unescape(re.sub(r"<[^>]+>", "", c))).strip()
                 for c in re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S | re.I)]
        cells = [c for c in cells if c != ""]
        if len(cells) < 7 or not re.match(r"^\d{5}$", cells[2] if len(cells) > 2 else ""):
            continue
        reason = next((c for c in cells if re.match(r"^1[12]01\(L\)$", c)), None)
        if not reason:
            continue
        i = cells.index(reason)
        shares = re.sub(r"[^\d]", "", cells[i + 1]) if i + 1 < len(cells) else ""
        if not shares:
            continue
        rows.append({"date": day, "code": int(cells[2]), "director": cells[4],
                     "side": "buy" if reason.startswith("1101") else "sell", "shares": float(shares)})
    return pd.DataFrame(rows)


# ---------------------------------------------------------------- short selling
def short_turnover_today(http: Http) -> pd.DataFrame:
    """Main Board short-selling turnover (shares, HK$) for the latest trading day."""
    txt = http.get_text("https://www.hkex.com.hk/eng/stat/smstat/ssturnover/ncms/ASHTMAIN.HTM", max_age=6 * 3600,
                        encoding="latin1")
    if not txt:
        return pd.DataFrame()
    m = re.search(r"(\d{1,2})\s+([A-Z]{3})\s+(\d{4})", txt)
    day = datetime.strptime(" ".join(m.groups()), "%d %b %Y").date() if m else date.today()
    rows = []
    for code, name, sh, to in re.findall(r"^\s*(\d{1,5})\s+(.+?)\s+([\d,]+)\s+([\d,]+)\s*$", txt, re.M):
        rows.append({"date": day, "code": int(code), "short_shares": float(sh.replace(",", "")),
                     "short_turnover_hkd": float(to.replace(",", ""))})
    return pd.DataFrame(rows)


def sfc_short_positions(http: Http, max_files: int = 120) -> pd.DataFrame:
    """SFC weekly aggregated reportable short positions (since 2012). Old files are cached forever."""
    page = http.get_text("https://www.sfc.hk/en/Regulatory-functions/Market/Short-position-reporting/"
                         "Aggregated-reportable-short-positions-of-specified-shares", max_age=86400)
    if not page:
        return pd.DataFrame()
    links = sorted(set(re.findall(r"https://www\.sfc\.hk/-/media/EN/pdf/spr/[\w/]+\.csv", page)))[-max_files:]
    frames = []
    for url in links:
        txt = http.get_text(url, max_age=None)
        if not txt or not txt.startswith("Date"):
            continue
        df = pd.read_csv(io.StringIO(txt))
        df.columns = ["date", "code", "name", "short_shares", "short_value_hkd"][: len(df.columns)]
        frames.append(df)
    if not frames:
        return pd.DataFrame()
    out = pd.concat(frames, ignore_index=True)
    out["date"] = pd.to_datetime(out["date"], dayfirst=True)
    out["code"] = pd.to_numeric(out["code"], errors="coerce")
    return out.dropna(subset=["code"]).astype({"code": int})


# ---------------------------------------------------------------- option implied volatility
_CALL_MONTHS = "ABCDEFGHIJKL"
_PUT_MONTHS = "MNOPQRSTUVWX"


OPTION_LIST = "https://www.hkex.com.hk/Products/Listed-Derivatives/Single-Stock/Stock-Options?sc_lang=en"


def option_classes(http: Http) -> dict[str, int]:
    """{option class: stock code}, for example {"TCH": 700}, from the exchange's own list of stock options. When its page can't be
    read, the copy of December 9, 2026 in hk_option_classes.json. (Names and prices can't tell which option belongs to which
    share: until December 23, 2026 China Resources Beer was given China Life's.)"""
    def parse(t: str) -> dict[str, int]:
        out = {}
        for r in re.findall(r"<tr[^>]*>(.*?)</tr>", t or "", re.S):
            c = [re.sub(r"\s+", " ", unescape(re.sub(r"<[^>]+>", " ", x))).strip() for x in re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", r, re.S)]
            if len(c) >= 5 and re.fullmatch(r"\d{1,3}", c[0]) and re.fullmatch(r"\d{1,5}", c[1]) and re.fullmatch(r"[A-Z0-9]{3}", c[3]):
                out[c[3]] = int(c[1])
        return out
    good = lambda raw: len(parse(raw.decode("utf-8", errors="replace"))) >= 100   # noqa: E731
    raw = http.get(OPTION_LIST, max_age=7 * 86400, keep=good)
    if raw and good(raw):
        return parse(raw.decode("utf-8", errors="replace"))
    return json.loads((Path(__file__).parent / "hk_option_classes.json").read_text())["classes"]


def _option_file(raw: bytes | None) -> str | None:
    """The name of the option prices inside the settlement zip: the final ones when they are out. None when it has none."""
    try:
        names = zipfile.ZipFile(io.BytesIO(raw or b"")).namelist()
    except zipfile.BadZipFile:
        return None
    return next((n for n in names if n.endswith("final_o.raw")), None) or next((n for n in names if n.endswith("_o.raw")), None)


def option_iv(http: Http, day: date) -> pd.DataFrame:
    """Per underlying: spot, at-the-money implied volatility for the expiry closest to 1 year
    (HKEX RP006 settlement file). Returned IVs are decimals. "code" is the share's stock code; None for contracts that were
    adjusted after a corporate action and for classes the exchange's list doesn't have."""
    url = f"https://www.hkex.com.hk/eng/market/rm/rm_dcrm/riskdata/srprices/RP006_{day:%y%m%d}.zip"
    # the file comes out in the evening. Before that the exchange answers with a tiny zip that says "No File Available Yet":
    # that must not be stored, or the day would stay empty for good (as from December 14 to 22, 2026)
    raw = http.get(url, max_age=None, keep=lambda b: _option_file(b) is not None)
    name = _option_file(raw)
    if name is None:
        return pd.DataFrame()
    lines = zipfile.ZipFile(io.BytesIO(raw)).read(name).decode("latin1").splitlines()
    import csv

    spot, opts = {}, []
    for p in csv.reader(lines):
        if len(p) < 10 or p[0] != "01" or p[3] not in ("STOCK OPTIONS", "STOCK OPTIONS 2"):      # not the ones in renminbi
            continue
        ser, cls, uname = p[1], p[4], p[5]
        if ser == f"{cls}SP":
            spot[cls] = (uname, float(p[7]))
            continue
        m = re.match(rf"^{re.escape(cls)}(\d+(?:\.\d+)?)([A-X])(\d)$", ser)
        if not m or len(p) < 11 or not p[10]:
            continue
        strike, letter, ydig = float(m.group(1)), m.group(2), int(m.group(3))
        call = letter in _CALL_MONTHS
        month = (_CALL_MONTHS if call else _PUT_MONTHS).index(letter) + 1
        year = (day.year // 10) * 10 + ydig
        if year < day.year:
            year += 10
        expiry = date(year, month, 28)
        opts.append({"cls": cls, "strike": strike, "call": call, "expiry": expiry, "iv": float(p[10]) / 100.0})
    if not opts:
        return pd.DataFrame()
    df, codes = pd.DataFrame(opts), option_classes(http)
    out = []
    for cls, g in df.groupby("cls"):
        if cls not in spot:
            continue
        uname, s = spot[cls]
        g = g.assign(days=(pd.to_datetime(g["expiry"]) - pd.Timestamp(day)).dt.days)
        g = g[g["days"] > 20]
        if g.empty:
            continue
        target = g.loc[(g["days"] - 365).abs().idxmin(), "expiry"]
        ge = g[g["expiry"] == target]
        atm = ge.loc[(ge["strike"] - s).abs().nsmallest(4).index]
        # near-month expiry (closest to 30 days): the options market's forecast for the coming weeks
        near = g.loc[(g["days"] - 30).abs().idxmin(), "expiry"]
        gn = g[g["expiry"] == near]
        atm_n = gn.loc[(gn["strike"] - s).abs().nsmallest(4).index]
        out.append({"date": day, "cls": cls, "code": codes.get(cls), "underlying": uname, "spot": s, "expiry": target,
                    "days": int(ge["days"].iloc[0]), "atm_iv": float(atm["iv"].median()),
                    "expiry_near": near, "days_near": int(gn["days"].iloc[0]), "atm_iv_near": float(atm_n["iv"].median())})
    return pd.DataFrame(out)
