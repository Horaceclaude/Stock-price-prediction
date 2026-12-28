"""The list of stocks and ETFs to cover: every US (NYSE/Nasdaq) and HK (Main Board/GEM) listed common stock,
or the largest N per market in phase 1, plus exchange-traded funds (a curated list of widely traded US ETFs,
and every Hong Kong ETF/leveraged-and-inverse product that trades in HKD, cut to the most traded)."""
from __future__ import annotations

import logging
import re
from datetime import date

import pandas as pd

from .. import config
from . import hkex
from .http import Http, SecNotConfigured

log = logging.getLogger(__name__)

# Used only when SEC_CONTACT_EMAIL is not configured (the SEC ticker file then cannot be downloaded).
US_SEED = """AAPL MSFT NVDA AMZN GOOGL META BRK-B AVGO TSLA LLY JPM V UNH XOM MA JNJ PG HD COST ABBV MRK
WMT NFLX CRM BAC ORCL CVX KO AMD PEP TMO ADBE LIN MCD CSCO ACN ABT WFC DHR DIS INTU QCOM TXN IBM CAT VZ
AMGN PFE GE NOW CMCSA PM UNP ISRG SPGI NEE GS RTX HON AXP LOW T BKNG UBER COP ELV PLD MS SYK BLK TJX
VRTX LMT SCHW MDT C BA CB ADP REGN MMC ADI PGR LRCX DE BMY CI GILD MU SBUX PANW KLAC SO ETN MDLZ AMT ZTS
BSX ANET FI DUK SNPS CDNS ICE SHW CME WM MO CL APH ITW EQIX TT GD MCK CVS PYPL USB EOG NOC TGT""".split()


# Widely traded US ETFs: symbol | name | what it holds | daily leverage (1 = plain fund; 2, 3 = leveraged;
# negative = inverse). Leveraged and inverse funds reset every day, so over longer periods they do NOT
# deliver the multiple of the index return (see Eq 80).
US_ETFS = """
SPY|SPDR S&P 500 ETF Trust|US large companies (S&P 500)|1
VOO|Vanguard S&P 500 ETF|US large companies (S&P 500)|1
IVV|iShares Core S&P 500 ETF|US large companies (S&P 500)|1
VTI|Vanguard Total Stock Market ETF|Whole US stock market|1
QQQ|Invesco QQQ Trust|US tech-heavy (Nasdaq-100)|1
DIA|SPDR Dow Jones Industrial Average ETF Trust|US large companies (Dow Jones)|1
IWM|iShares Russell 2000 ETF|US small companies (Russell 2000)|1
RSP|Invesco S&P 500 Equal Weight ETF|US large companies, equal weight|1
VUG|Vanguard Growth ETF|US growth stocks|1
VTV|Vanguard Value ETF|US value stocks|1
SCHD|Schwab US Dividend Equity ETF|US dividend stocks|1
VIG|Vanguard Dividend Appreciation ETF|US dividend stocks|1
USMV|iShares MSCI USA Min Vol Factor ETF|US low-volatility stocks|1
MTUM|iShares MSCI USA Momentum Factor ETF|US momentum stocks|1
QUAL|iShares MSCI USA Quality Factor ETF|US quality stocks|1
XLK|Technology Select Sector SPDR Fund|US sector: technology|1
XLF|Financial Select Sector SPDR Fund|US sector: financials|1
XLE|Energy Select Sector SPDR Fund|US sector: energy|1
XLV|Health Care Select Sector SPDR Fund|US sector: health care|1
XLY|Consumer Discretionary Select Sector SPDR Fund|US sector: consumer discretionary|1
XLP|Consumer Staples Select Sector SPDR Fund|US sector: consumer staples|1
XLI|Industrial Select Sector SPDR Fund|US sector: industrials|1
XLU|Utilities Select Sector SPDR Fund|US sector: utilities|1
XLB|Materials Select Sector SPDR Fund|US sector: materials|1
XLRE|Real Estate Select Sector SPDR Fund|US sector: real estate|1
XLC|Communication Services Select Sector SPDR Fund|US sector: communication services|1
SMH|VanEck Semiconductor ETF|US theme: semiconductors|1
SOXX|iShares Semiconductor ETF|US theme: semiconductors|1
KRE|SPDR S&P Regional Banking ETF|US theme: regional banks|1
XBI|SPDR S&P Biotech ETF|US theme: biotech|1
VNQ|Vanguard Real Estate ETF|US real estate (REITs)|1
ARKK|ARK Innovation ETF|US theme: innovation (actively managed)|1
TLT|iShares 20+ Year Treasury Bond ETF|Bonds: US government, long-term|1
IEF|iShares 7-10 Year Treasury Bond ETF|Bonds: US government, medium-term|1
SHY|iShares 1-3 Year Treasury Bond ETF|Bonds: US government, short-term|1
BIL|SPDR Bloomberg 1-3 Month T-Bill ETF|Cash-like: US Treasury bills|1
AGG|iShares Core U.S. Aggregate Bond ETF|Bonds: US, broad|1
BND|Vanguard Total Bond Market ETF|Bonds: US, broad|1
LQD|iShares iBoxx $ Investment Grade Corporate Bond ETF|Bonds: company, investment grade|1
HYG|iShares iBoxx $ High Yield Corporate Bond ETF|Bonds: company, high yield|1
TIP|iShares TIPS Bond ETF|Bonds: inflation-protected|1
EMB|iShares J.P. Morgan USD Emerging Markets Bond ETF|Bonds: emerging markets|1
GLD|SPDR Gold Shares|Commodity: gold|1
IAU|iShares Gold Trust|Commodity: gold|1
SLV|iShares Silver Trust|Commodity: silver|1
USO|United States Oil Fund|Commodity: crude oil (futures)|1
UNG|United States Natural Gas Fund|Commodity: natural gas (futures)|1
DBC|Invesco DB Commodity Index Tracking Fund|Commodity: broad basket (futures)|1
IBIT|iShares Bitcoin Trust ETF|Crypto: bitcoin|1
EFA|iShares MSCI EAFE ETF|Developed markets outside the US|1
VEA|Vanguard FTSE Developed Markets ETF|Developed markets outside the US|1
VGK|Vanguard FTSE Europe ETF|Europe|1
EEM|iShares MSCI Emerging Markets ETF|Emerging markets|1
VWO|Vanguard FTSE Emerging Markets ETF|Emerging markets|1
FXI|iShares China Large-Cap ETF|China large companies|1
MCHI|iShares MSCI China ETF|China|1
KWEB|KraneShares CSI China Internet ETF|China internet|1
EWH|iShares MSCI Hong Kong ETF|Hong Kong|1
EWJ|iShares MSCI Japan ETF|Japan|1
EWT|iShares MSCI Taiwan ETF|Taiwan|1
EWY|iShares MSCI South Korea ETF|South Korea|1
INDA|iShares MSCI India ETF|India|1
EWZ|iShares MSCI Brazil ETF|Brazil|1
SSO|ProShares Ultra S&P500|S&P 500, 2x daily|2
UPRO|ProShares UltraPro S&P500|S&P 500, 3x daily|3
SPXL|Direxion Daily S&P 500 Bull 3X Shares|S&P 500, 3x daily|3
SH|ProShares Short S&P500|S&P 500, inverse (-1x daily)|-1
SDS|ProShares UltraShort S&P500|S&P 500, inverse (-2x daily)|-2
SPXS|Direxion Daily S&P 500 Bear 3X Shares|S&P 500, inverse (-3x daily)|-3
QLD|ProShares Ultra QQQ|Nasdaq-100, 2x daily|2
TQQQ|ProShares UltraPro QQQ|Nasdaq-100, 3x daily|3
PSQ|ProShares Short QQQ|Nasdaq-100, inverse (-1x daily)|-1
SQQQ|ProShares UltraPro Short QQQ|Nasdaq-100, inverse (-3x daily)|-3
TNA|Direxion Daily Small Cap Bull 3X Shares|Russell 2000, 3x daily|3
TZA|Direxion Daily Small Cap Bear 3X Shares|Russell 2000, inverse (-3x daily)|-3
SOXL|Direxion Daily Semiconductor Bull 3X Shares|Semiconductors, 3x daily|3
SOXS|Direxion Daily Semiconductor Bear 3X Shares|Semiconductors, inverse (-3x daily)|-3
FAS|Direxion Daily Financial Bull 3X Shares|US financials, 3x daily|3
TMF|Direxion Daily 20+ Year Treasury Bull 3X Shares|Long-term US Treasuries, 3x daily|3
TBT|ProShares UltraShort 20+ Year Treasury|Long-term US Treasuries, inverse (-2x daily)|-2
YINN|Direxion Daily FTSE China Bull 3X Shares|China large companies, 3x daily|3
NVDL|GraniteShares 2x Long NVDA Daily ETF|Single stock: NVIDIA, 2x daily|2
TSLL|Direxion Daily TSLA Bull 2X Shares|Single stock: Tesla, 2x daily|2
UVXY|ProShares Ultra VIX Short-Term Futures ETF|Volatility (VIX futures), 1.5x daily|1.5
"""


def us_etfs() -> pd.DataFrame:
    rows = []
    for line in US_ETFS.strip().splitlines():
        sym, name, cat, lev = [x.strip() for x in line.split("|")]
        lev = float(lev)
        rows.append({"id": "US:" + sym, "market": "US", "symbol": sym, "yahoo": sym, "name": name, "cik": None,
                     "hk_code": None, "board_lot": 1, "trading_currency": "USD", "is_etf": True,
                     "etf_category": cat, "leverage": lev, "leveraged_inverse": lev != 1, "stamp_duty": False})
    return pd.DataFrame(rows)


# HKEX short names of leveraged & inverse products: F/X + L (leveraged) or I (inverse) + multiple, e.g.
# "FL2 CSOP HSI" = 2x Hang Seng Index, "FI CSOP HSI" = -1x, "XI2CSOPHSTECH" = -2x Hang Seng TECH.
_LI_RE = re.compile(r"^\s*[FX]([LI])(\d)?(?=[\sA-Z])")
# Covered-call funds sell call options on what they hold: income now, but most of the upside is given away.
# HKEX short names end in "CC" ("A GX HSICC" = Global X Hang Seng Index covered call); "ACC" is an accumulating class.
_CC_RE = re.compile(r"(?<!A)CC\s*$|COVERED\s*CALL|COV\.?\s*CALL|BUY-?WRITE")


def is_covered_call(name: str) -> bool:
    return bool(_CC_RE.search(str(name).upper().strip()))


_HK_CATS = [  # (keywords in the HKEX short name, category); first match wins
    (("HSTECH", "HS TECH", "HSTEC", "HSTCH"), "Hang Seng TECH"),
    (("HSCEI", "H-SH", "HSCE", "CHINA ENT"), "China H-shares (HSCEI)"),
    (("TRACKER", "HSI", "HANG SENG IDX", "HS INDEX"), "Hong Kong large companies (Hang Seng Index)"),
    (("A50", "CSI300", "CSI 300", "CSI500", "CSI1000", "CHINEXT", "STAR50", "STAR 50", "CHINA A", "MSCI A"), "China A-shares"),
    (("GOLD",), "Commodity: gold"), (("SILVER",), "Commodity: silver"), (("OIL",), "Commodity: oil"),
    (("BTC", "BITCOIN", "ETHER", " ETH ", " SOL ", "CRYPTO"), "Crypto"),
    (("NASDAQ", "NDQ", "S&P", "SP500", "SPX", "DOW", " US ", "USA", "AMERICA"), "US stocks"),
    (("NIKKEI", "JAPAN", "TOPIX", "JPX"), "Japan"),
    ((" MM ", "MONEY", " CASH"), "Cash-like: money market"),
    (("BOND", "TREAS", "GOVT", "GOV ", "CGB", "ABF", "UST", "TBILL", "T-BILL"), "Bonds"),
    (("DIV", "HIDIV", "YIELD"), "High-dividend stocks"),
    (("SAUDI", "VIET", "INDIA", "ASEAN", "KOREA", "KOSPI", "TAIWAN", "INDONESIA", "THAI", "EUROPE", "EURO", "ASIA", "EM "), "Other markets"),
    (("CHINA", " CN ", "CSI", "CHN"), "China stocks (other)"),
    ((" HK ", "HONG KONG", "HANG SENG", " HS "), "Hong Kong stocks (other)"),
]


_HK_SINGLE = {"NVDA": "NVIDIA", "TSLA": "Tesla", "COIN": "Coinbase", "MSTR": "MicroStrategy", "SMSN": "Samsung Electronics",
              "HYNIX": "SK hynix", "BRKB": "Berkshire Hathaway", "KIOXIA": "Kioxia", "AAPL": "Apple", "MSFT": "Microsoft",
              "AMZN": "Amazon", "META": "Meta", "GOOG": "Alphabet", "AMD": "AMD", "TSMC": "TSMC", "PLTR": "Palantir"}


def hk_etf_category(name: str, single_stock: bool = False) -> str:
    if not single_stock and is_covered_call(name):
        under = hk_etf_category(re.sub(r"CC\s*$", " ", str(name).upper().strip()))
        return "Covered-call (option income)" + ("" if under == "Other / theme" else f" on {under}")
    n = " " + str(name).upper() + " "
    if single_stock:
        for k, v in _HK_SINGLE.items():
            if k in n:
                return f"Single stock: {v}"
    for kws, cat in _HK_CATS:
        if any(k in n for k in kws):
            return cat
    return "Other / theme"


def hk_li_leverage(name: str) -> float | None:
    """Daily leverage factor parsed from an HKEX leveraged/inverse product short name (None if unclear)."""
    m = _LI_RE.match(str(name).upper())
    if not m:
        return None
    k = int(m.group(2)) if m.group(2) else 1
    return float(k) if m.group(1) == "L" and m.group(2) else (-float(k) if m.group(1) == "I" else None)


def hk_etfs(http: Http) -> pd.DataFrame:
    etp = hkex.list_etps(http)
    if etp.empty:
        return pd.DataFrame()
    etp = etp[etp["currency"] == "HKD"]
    li = etp["leveraged_inverse"]
    lev = [hk_li_leverage(n) if x else 1.0 for n, x in zip(etp["name"], li)]
    cats = []
    for n, x, lv in zip(etp["name"], li, lev):
        base = hk_etf_category(re.sub(r"^\s*[FX][LI]\d?\s*", "", str(n).upper()), True) if x else hk_etf_category(n)
        if x:
            base += f", {lv:+g}x daily" if lv is not None else ", leveraged or inverse (daily reset)"
        cats.append(base)
    return pd.DataFrame({"id": "HK:" + etp["code"].map(lambda c: f"{c:04d}"), "market": "HK",
                         "symbol": etp["code"].map(lambda c: f"{c:04d}"),
                         "yahoo": etp["code"].map(lambda c: f"{c:04d}.HK"), "name": etp["name"], "cik": None,
                         "hk_code": etp["code"], "board_lot": etp["board_lot"], "trading_currency": "HKD",
                         "shortsell_eligible": etp["shortsell_eligible"], "is_reit": False, "is_etf": True,
                         "etf_category": cats, "leverage": lev, "leveraged_inverse": li.values,
                         "covered_call": [bool(not x and is_covered_call(n)) for n, x in zip(etp["name"], li)],
                         "stamp_duty": etp["stamp_duty"].values}).reset_index(drop=True)


# Where US companies trade: Cboe's own share trades on Cboe, Energy Transfer's on the Texas exchange (TXSE)
US_EXCHANGES = ("Nasdaq", "NYSE", "CBOE", "TXSE")
LATE_SHARES, LATE_MAX, LATE_ROOM = 5e8, 25, 100
_FUND_NAME = re.compile(r"\b(ETF|ETN|TRUST|FUNDS?|ISHARES|PROSHARES|GRAYSCALE)\b", re.I)


def us_universe(http: Http) -> pd.DataFrame:
    try:
        j = http.get_json("https://www.sec.gov/files/company_tickers_exchange.json", max_age=86400)
    except SecNotConfigured:
        j = None
    if j:
        df = pd.DataFrame(j["data"], columns=j["fields"])
        # the file runs from the largest company to the smallest; funds, and the companies whose size the SEC doesn't know, stand behind them
        funds = df.index[df["ticker"].isin(set(us_etfs()["symbol"]))]
        df["unsized"] = df.index >= (funds[0] - LATE_ROOM if len(funds) >= 5 else len(df))
        df = df[df["exchange"].isin(US_EXCHANGES)]
        t = df["ticker"].astype(str)
        df = df[~t.str.contains(r"[-.](WS|WT|U|UN|R|RT|P[A-Z]?)$", regex=True)
                & ~(t.str.len().eq(5) & t.str[-1].isin(list("WURZ")))]
        df = df.drop_duplicates("cik", keep="first")
        df = df[~df["ticker"].isin(set(us_etfs()["symbol"]))]  # ETFs are added separately, with their own analysis
        return pd.DataFrame({"id": "US:" + df["ticker"], "market": "US", "symbol": df["ticker"],
                             "yahoo": df["ticker"].str.replace(".", "-", regex=False), "name": df["name"],
                             "cik": df["cik"].astype(int), "hk_code": None, "board_lot": 1,
                             "trading_currency": "USD", "unsized": df["unsized"]}).reset_index(drop=True)
    log.warning("SEC_CONTACT_EMAIL not set: using the built-in list of %d large US companies.", len(US_SEED))
    return pd.DataFrame({"id": ["US:" + s for s in US_SEED], "market": "US", "symbol": US_SEED, "yahoo": US_SEED,
                         "name": US_SEED, "cik": None, "hk_code": None, "board_lot": 1, "trading_currency": "USD"})


def late_companies(http: Http, u: pd.DataFrame, first: int, today: date | None = None) -> pd.DataFrame:
    """Large companies that the SEC's file has at its end, among the funds, because the SEC doesn't know their size (December 28, 2026: TSMC,
    TC Energy, Woodside): the names there with at least 500 million shares in the SEC's own list of share counts. "first": the number of
    companies taken from the top of the file. Left out: funds, and names that begin like a company from the top (a bank's notes). Nothing says
    that these are large, so they get no place in the order of size (run.py), and count only with a known number of shares per receipt."""
    late = u.iloc[first:]
    late = late[late["unsized"].astype(bool)] if "unsized" in u else late.iloc[:0]
    head = {str(n).split()[0].upper() for n in u["name"].iloc[:first] if str(n).split()}
    late = late[[not _FUND_NAME.search(str(n)) and str(n).split()[:1] != [] and str(n).split()[0].upper() not in head for n in late["name"]]]
    if late.empty:
        return late
    t, count = today or date.today(), {}
    q = t.year * 4 + (t.month - 1) // 3                                      # the last six quarters, the newest last: its count wins
    for k in range(q - 5, q + 1):
        j = http.get_json(f"https://data.sec.gov/api/xbrl/frames/dei/EntityCommonStockSharesOutstanding/shares/CY{k // 4}Q{k % 4 + 1}I.json", max_age=7 * 86400)
        count.update({x["cik"]: x["val"] for x in (j or {}).get("data") or []})
    if not count:
        log.warning("the SEC's list of share counts wasn't read: large companies at the end of its file are not looked for")
    late = late.assign(n=late["cik"].map(count).astype(float))
    late = late[late["n"] >= LATE_SHARES].sort_values("n", ascending=False).head(LATE_MAX)
    log.info("large share counts at the end of the SEC's file: %s", ", ".join(late["symbol"]) or "none")
    return late.drop(columns="n")


def hk_universe(http: Http) -> pd.DataFrame:
    sec = hkex.list_securities(http)
    if sec.empty:
        return pd.DataFrame()
    sec = sec[sec["currency"] == "HKD"]
    return pd.DataFrame({"id": "HK:" + sec["code"].map(lambda c: f"{c:04d}"), "market": "HK",
                         "symbol": sec["code"].map(lambda c: f"{c:04d}"),
                         "yahoo": sec["code"].map(lambda c: f"{c:04d}.HK"), "name": sec["name"], "cik": None,
                         "hk_code": sec["code"], "board_lot": sec["board_lot"], "trading_currency": "HKD",
                         "shortsell_eligible": sec["shortsell_eligible"], "is_reit": sec["is_reit"],
                         "stamp_duty": sec["stamp_duty"]}).reset_index(drop=True)


def candidate_order(u: pd.DataFrame, market: str) -> pd.DataFrame:
    """Order candidates so that likely-large companies are processed first in phase 1
    (HK: short-selling-eligible designated securities first; US: SEC file order, which is by size)."""
    if market == "HK" and "shortsell_eligible" in u:
        return u.sort_values(["shortsell_eligible", "hk_code"], ascending=[False, True])
    return u


def build_universe(http: Http, phase: str | None = None, markets=("US", "HK")) -> pd.DataFrame:
    phase = phase or config.PHASE
    sizes = config.PHASE_SIZES[phase]
    etf_sizes = config.ETF_SIZES[phase]
    parts = []
    for m in markets:
        u = us_universe(http) if m == "US" else hk_universe(http)
        if not u.empty:
            u = candidate_order(u, m)
            # take a candidate pool larger than the target so the final cut can be made by market cap
            top = int(sizes[m] * 1.6)
            part = u.head(top).assign(late=False)
            if m == "US" and top >= 500:                                     # not in the small test runs
                try:
                    part = pd.concat([part, late_companies(http, u, top).assign(late=True)], ignore_index=True)
                except Exception as exc:  # noqa: BLE001  (the list from the top of the file stays)
                    log.warning("large companies at the end of the SEC's file not looked for: %s", exc)
            parts.append(part.drop(columns="unsized", errors="ignore").assign(target_size=sizes[m], is_etf=False))
        e = us_etfs() if m == "US" else hk_etfs(http)
        if len(e) and etf_sizes[m] > 0:
            # ETFs are cut later by traded value (prices only, so the whole candidate list is cheap to download)
            # (all of the curated US list; the first part of the long HK list in small test runs)
            parts.append((e if m == "US" else e.head(max(etf_sizes[m] * 5, etf_sizes[m]))).assign(target_size=etf_sizes[m]))
    if not parts:
        return pd.DataFrame()
    out = pd.concat(parts, ignore_index=True)
    for c in ("is_etf", "late"):
        out[c] = out[c].astype("boolean").fillna(False).astype(bool) if c in out else False
    return out
