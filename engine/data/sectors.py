"""Sector labels (11 GICS-style sectors).

US: from the SEC Standard Industrial Classification (SIC) code - official, but from the 1970s: Visa and Alibaba are "business services", Alphabet
    is "computer services", General Electric "electronic equipment". For well-known companies whose code misleads, BY_NAME gives the sector that
    the common GICS classification gives them.
HK: there is no free official list, so the sector is ESTIMATED from the company name and the words in its
    latest results announcement. The site labels it as estimated.
"""
from __future__ import annotations

import re
from collections import Counter

SECTORS = ["Financials", "Real Estate", "Utilities", "Energy", "Materials", "Industrials", "Consumer Discretionary",
           "Consumer Staples", "Health Care", "Information Technology", "Communication Services"]


BY_NAME = {t: sector for sector, names in {
    "Financials": "V MA PYPL FISV FI FIS GPN CPAY XYZ SPGI MCO MSCI BN TOST",
    "Communication Services": "GOOGL GOOG META RBLX TTWO EA NTES BIDU PINS SNAP ZG MTCH",
    "Consumer Discretionary": "ABNB BKNG EXPE TCOM DASH EBAY MELI BABA PDD SE GRMN SONY TM RCL CCL VIK NCLH HLT MAR",
    "Consumer Staples": "COST WMT TGT DG DLTR KR CASY SYY KMB BJ USFD PFGC",
    "Industrials": "GE GEV EMR AME ROK OTIS TT VRT VLTO VRSK HUBB CARR JCI ADP PAYX PAYC MMM CTAS CPRT FAST GWW PCAR TRI RELX EFX UBER HWM BE",
    "Health Care": "A DHR TMO WAT MTD ILMN IQV RVTY BRKR",
    "Information Technology": "ACN CTSH IT GLW ASML LRCX KLAC TER ROP TDY FLEX JBL SNX EPAM",
    "Energy": "BKR CCJ TS LNG VG KMI WMB OKE TRGP EPD ET ENB TRP MPLX PBA PAA WES DTM",
    "Materials": "SHW", "Utilities": "SRE ATO CNP NI NGG"}.items() for t in names.split()}


def us_sector(sic, ticker: str = "") -> tuple[str | None, str]:
    """(the sector, where it comes from) of a US-listed company."""
    known = BY_NAME.get(str(ticker).upper())
    code = sic_to_sector(sic)
    return (known, "common classification; the SEC industry code says " + (code or "nothing")) if known and known != code else (code, "SEC industry code" if code else "unknown")


def sic_to_sector(sic) -> str | None:
    try:
        s = int(sic)
    except (TypeError, ValueError):
        return None
    d2 = s // 100
    if s == 6798:
        return "Real Estate"
    if 2840 <= s <= 2844:                                       # soap, cleaners, cosmetics (Procter & Gamble)
        return "Consumer Staples"
    if s == 3021 or 3140 <= s <= 3149 or 1520 <= s <= 1531:      # shoes (Nike), home builders
        return "Consumer Discretionary"
    if s == 3812:                                               # navigation and defense electronics (Northrop, L3Harris)
        return "Industrials"
    if s == 4953:                                               # waste collection
        return "Industrials"
    if s in (4610, 4922):                                       # pipelines
        return "Energy"
    if s == 6324:                                               # health insurers (UnitedHealth)
        return "Health Care"
    if 2830 <= s <= 2836 or 3841 <= s <= 3851 or 8000 <= s <= 8099 or s == 5122 or s == 5912:
        return "Health Care"
    if 3570 <= s <= 3579 or 3600 <= s <= 3629 or 3640 <= s <= 3699 or 3810 <= s <= 3829 or 7370 <= s <= 7379:
        return "Information Technology"
    if 3711 <= s <= 3716 or 3630 <= s <= 3639 or s == 3751:
        return "Consumer Discretionary"
    if d2 == 13 or d2 == 29:
        return "Energy"
    if d2 in (10, 12, 14, 24, 26, 30, 32, 33) or (d2 == 28):
        return "Materials"
    if d2 in (15, 16, 17, 34, 35, 37, 40, 41, 42, 44, 45, 46, 47, 50, 51, 87, 73) or d2 == 38:
        return "Industrials"
    if d2 in (1, 2, 7, 8, 9, 20, 21) or d2 == 54:
        return "Consumer Staples"
    if d2 in (22, 23, 25, 31, 39, 52, 53, 55, 56, 57, 58, 59, 70, 72, 75, 76, 82, 83):
        return "Consumer Discretionary"
    if d2 in (27, 48, 78, 79):
        return "Communication Services"
    if d2 == 49:
        return "Utilities"
    if d2 in (60, 61, 62, 63, 64, 67):
        return "Financials"
    if d2 == 65:
        return "Real Estate"
    if d2 == 36:
        return "Information Technology"
    return None


# Whole words, one or many ("port", "ports", but not "portfolio"). A word that stands in every results announcement says
# nothing about the business: each company has bank balances, banking facilities and bank loans, buys wealth management products,
# pays social insurance and reports dealings in its listed securities. For banks, insurers, brokers and exchanges only words
# of their own business count (what they earn, lend, insure or manage for others).
KEYWORDS = {
    "Financials": ["loans and advances", "deposits from customers", "net interest income", "net interest margin",
                   "non-performing loan", "npl ratio", "distressed asset", "capital adequacy", "fee and commission income", "personal loan",
                   "consumer finance", "money lending", "mortgage loan", "insurance revenue", "insurance service result",
                   "insurance contract liabilities", "written premium", "premium income", "new business value",
                   "annualised new premium", "annual premium equivalent", "policyholder", "reinsurance", "solvency",
                   "underwriting", "investment banking", "securities brokerage", "securities trading", "securities dealing",
                   "brokerage commission", "brokerage income", "brokerage business", "margin financing", "margin loan",
                   "securities lending", "futures brokerage", "assets under management", "asset management business",
                   "wealth management business", "fund management business", "clearing house", "clearing fee", "trading fee",
                   "listing fee"],
    "Real Estate": ["property development", "real estate", "properties held for sale", "property investment",
                    "land bank", "rental income", "reit", "property sales", "contracted sales", "gross floor area",
                    "residential", "office building", "office portfolio", "office tower", "leasing", "occupancy", "square feet", "sq ft", "tenants",
                    "investment property portfolio", "development properties", "landbank", "property portfolio"],
    "Utilities": ["electricity", "power generation", "power plant", "gas supply", "town gas", "water supply",
                  "sewage", "utility", "utilities", "transmission and distribution", "scheme of control", "kwh",
                  "megawatt", "generating capacity", "on-grid tariff", "electricity tariff", "gas tariff", "water tariff", "grid", "power station", "renewable energy",
                  "nuclear", "coal-fired", "gas-fired", "energy business", "power business"],
    "Energy": ["crude oil", "oil and gas", "natural gas", "petroleum", "refinery", "refineries", "refining", "coal",
               "lng", "upstream", "oilfield"],
    "Materials": ["mining", "copper", "gold", "iron ore", "steel", "cement", "aluminium", "aluminum", "chemical",
                  "zinc", "lithium", "nonferrous", "paper", "glass"],
    "Industrials": ["construction", "engineering", "machinery", "shipping", "logistics", "container", "port",
                    "airline", "aviation", "railway", "toll road", "infrastructure", "conglomerate", "shipbuilding",
                    "equipment manufacturing", "freight"],
    "Consumer Discretionary": ["apparel", "sportswear", "footwear", "automobile", "vehicles", "casino",
                               "gaming revenue", "restaurant", "e-commerce", "jewellery", "luxury", "tourism",
                               "education services", "home appliances", "catering", "same-store sales",
                               "integrated resort", "mass gaming", "vip gaming"],
    "Consumer Staples": ["food", "beverage", "dairy", "brewery", "breweries", "beer", "supermarket", "tobacco", "personal care",
                         "edible oil", "meat", "agricultural products", "snacks", "liquor"],
    "Health Care": ["pharmaceutical", "hospital", "medical device", "biotech", "biotechnology", "biologics", "drug", "healthcare",
                    "health care", "vaccine", "clinical trial", "innovative drugs", "diagnostic"],
    "Information Technology": ["semiconductor", "software", "chip", "integrated circuit", "hardware",
                               "electronic components", "smartphone", "cloud services", "it services",
                               "optical", "printed circuit"],
    "Communication Services": ["telecommunications", "mobile network", "5g network", "online games", "social network",
                               "advertising", "media", "broadband", "streaming", "internet platform", "subscribers"],
}
# words that every report uses in another sense
EVERYDAY = re.compile(r"\bconstruction in progress\b|\bunder construction\b|\bsocial media\b")
# the exchange's short names, in whole words; with a star also as the beginning of a longer word (BANK* fits BANKCOMM; LIFE doesn't
# fit LIFETECH, a maker of heart implants, and GOLD doesn't fit GOLDWIND, a maker of wind turbines)
NAME_HINTS = {
    "Financials": ["BANK*", "BANKING", "INSUR*", "SECURIT*", "SEC", "FINANC*", "LIFE", "ASSURANCE", "CAPITAL", "PICC", "INS", "HKEX"],
    "Real Estate": ["PROPERT*", "PPT", "PROP", "LAND", "REAL ESTATE", "REIT", "ESTATE", "DEVELOPMENT", "DEV"],
    "Utilities": ["POWER", "GAS", "WATER", "ELECTRIC", "ENERGY HOLD*"],
    "Energy": ["OIL*", "PETRO*", "COAL", "CNOOC", "SINOPEC"],
    "Materials": ["MINING", "STEEL", "CEMENT", "GOLD", "COPPER", "ALUMIN*", "CHEMICAL*", "PAPER"],
    "Industrials": ["SHIPPING", "AIRLINE*", "AIRWAYS", "RAILWAY", "CONSTRUCTION", "ENGINEERING", "LOGISTICS", "PORT"],
    "Consumer Discretionary": ["MOTOR*", "AUTO", "HOTEL*", "ENT", "SPORTS", "RETAIL", "TRAVEL", "EDU*"],
    "Consumer Staples": ["FOOD*", "BEER", "BREW*", "DAIRY", "BEVERAGE", "MENGNIU", "TINGYI", "WANT WANT"],
    "Health Care": ["PHARM*", "MEDICAL", "HEALTH*", "BIO*", "HOSPITAL"],
    "Information Technology": ["TECH", "SEMI*", "SOFTWARE", "ELECTRONIC*", "SMIC"],
    "Communication Services": ["TELECOM*", "MOBILE", "UNICOM", "MEDIA", "TENCENT", "NETEASE"],
}
_word = lambda w: re.compile(rf"\b{re.escape(w)}(?:s|es)?\b")
_hint = lambda h: re.compile(rf"\b{re.escape(h.rstrip('*'))}" + ("" if h.endswith("*") else r"\b"))
_KEYS = {sec: [_word(w) for w in ws] for sec, ws in KEYWORDS.items()}
_HINTS = {sec: [_hint(h) for h in hs] for sec, hs in NAME_HINTS.items()}


def hk_sector(name: str, text: str | None = None, is_reit: bool = False) -> tuple[str | None, float]:
    """Return (sector, confidence 0-1) from keyword counts in the report (and name hints)."""
    if is_reit:
        return "Real Estate", 1.0
    score: Counter = Counter()
    up = (name or "").upper()
    for sec, hints in _HINTS.items():
        for hnt in hints:
            if hnt.search(up):
                score[sec] += 25
    if text:
        low = EVERYDAY.sub(" ", re.sub(r"\s+", " ", text[:60000].lower()))         # a line break may stand inside "loans and advances"
        for sec, words in _KEYS.items():
            n = [min(len(w.findall(low)), 15) for w in words]                      # no single word dominates
            if sec == "Financials" and not score[sec] and sum(x > 0 for x in n) < 3:
                continue                                                           # a word or two: a treasury or a customer, not a lender
            score[sec] += sum(n)
    score = +score
    if not score:
        return None, 0.0
    (best, top), *rest = score.most_common(2) + [(None, 0)]
    second = rest[0][1] if rest else 0
    conf = float(top / (top + second)) if top + second > 0 else 0.0
    if top < 5 or conf < 0.57:
        return "Mixed / unclear", conf  # don't guess: conglomerates and unclear reports stay unlabeled
    return best, conf
