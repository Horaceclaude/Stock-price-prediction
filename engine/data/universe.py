"""The list of stocks to cover: every US (NYSE/Nasdaq) and HK (Main Board/GEM) listed common stock,
or the largest N per market in phase 1."""
from __future__ import annotations

import logging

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


def us_universe(http: Http) -> pd.DataFrame:
    try:
        j = http.get_json("https://www.sec.gov/files/company_tickers_exchange.json", max_age=86400)
    except SecNotConfigured:
        j = None
    if j:
        df = pd.DataFrame(j["data"], columns=j["fields"])
        df = df[df["exchange"].isin(["Nasdaq", "NYSE"])]
        t = df["ticker"].astype(str)
        df = df[~t.str.contains(r"[-.](WS|WT|U|UN|R|RT|P[A-Z]?)$", regex=True)
                & ~(t.str.len().eq(5) & t.str[-1].isin(list("WURZ")))]
        df = df.drop_duplicates("cik", keep="first")
        return pd.DataFrame({"id": "US:" + df["ticker"], "market": "US", "symbol": df["ticker"],
                             "yahoo": df["ticker"].str.replace(".", "-", regex=False), "name": df["name"],
                             "cik": df["cik"].astype(int), "hk_code": None, "board_lot": 1,
                             "trading_currency": "USD"}).reset_index(drop=True)
    log.warning("SEC_CONTACT_EMAIL not set: using the built-in list of %d large US companies.", len(US_SEED))
    return pd.DataFrame({"id": ["US:" + s for s in US_SEED], "market": "US", "symbol": US_SEED, "yahoo": US_SEED,
                         "name": US_SEED, "cik": None, "hk_code": None, "board_lot": 1, "trading_currency": "USD"})


def hk_universe(http: Http) -> pd.DataFrame:
    sec = hkex.list_securities(http)
    if sec.empty:
        return pd.DataFrame()
    sec = sec[sec["currency"] == "HKD"]
    return pd.DataFrame({"id": "HK:" + sec["code"].map(lambda c: f"{c:04d}"), "market": "HK",
                         "symbol": sec["code"].map(lambda c: f"{c:04d}"),
                         "yahoo": sec["code"].map(lambda c: f"{c:04d}.HK"), "name": sec["name"], "cik": None,
                         "hk_code": sec["code"], "board_lot": sec["board_lot"], "trading_currency": "HKD",
                         "shortsell_eligible": sec["shortsell_eligible"], "is_reit": sec["is_reit"]}).reset_index(drop=True)


def candidate_order(u: pd.DataFrame, market: str) -> pd.DataFrame:
    """Order candidates so that likely-large companies are processed first in phase 1
    (HK: short-selling-eligible designated securities first; US: SEC file order, which is by size)."""
    if market == "HK" and "shortsell_eligible" in u:
        return u.sort_values(["shortsell_eligible", "hk_code"], ascending=[False, True])
    return u


def build_universe(http: Http, phase: str | None = None, markets=("US", "HK")) -> pd.DataFrame:
    phase = phase or config.PHASE
    sizes = config.PHASE_SIZES[phase]
    parts = []
    for m in markets:
        u = us_universe(http) if m == "US" else hk_universe(http)
        if u.empty:
            continue
        u = candidate_order(u, m)
        # take a candidate pool larger than the target so the final cut can be made by market cap
        parts.append(u.head(int(sizes[m] * 1.6)).assign(target_size=sizes[m]))
    return pd.concat(parts, ignore_index=True) if parts else pd.DataFrame()
