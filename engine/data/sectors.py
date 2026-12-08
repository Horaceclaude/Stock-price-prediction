"""Sector labels (11 GICS-style sectors).

US: from the SEC Standard Industrial Classification (SIC) code - official.
HK: there is no free official list, so the sector is ESTIMATED from the company name and the words in its
    latest results announcement. The site labels it as estimated.
"""
from __future__ import annotations

import re
from collections import Counter

SECTORS = ["Financials", "Real Estate", "Utilities", "Energy", "Materials", "Industrials", "Consumer Discretionary",
           "Consumer Staples", "Health Care", "Information Technology", "Communication Services"]


def sic_to_sector(sic) -> str | None:
    try:
        s = int(sic)
    except (TypeError, ValueError):
        return None
    d2 = s // 100
    if s == 6798:
        return "Real Estate"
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


KEYWORDS = {
    "Financials": ["bank", "banking", "insurance", "insurer", "reinsurance", "securities", "brokerage",
                   "asset management", "wealth management", "loans and advances", "deposits from customers",
                   "life insurance", "net interest income", "financial services"],
    "Real Estate": ["property development", "real estate", "properties held for sale", "property investment",
                    "land bank", "rental income", "reit", "property sales", "contracted sales", "gross floor area",
                    "residential", "office", "leasing", "occupancy", "square feet", "sq ft", "tenants",
                    "investment property portfolio", "development properties", "landbank", "property portfolio"],
    "Utilities": ["electricity", "power generation", "power plant", "gas supply", "town gas", "water supply",
                  "sewage", "utility", "utilities", "transmission and distribution", "scheme of control", "kwh",
                  "megawatt", "generating capacity", "tariff", "grid", "power station", "renewable energy",
                  "nuclear", "coal-fired", "gas-fired", "energy business", "power business"],
    "Energy": ["crude oil", "oil and gas", "natural gas", "petroleum", "refinery", "refining", "coal",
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
    "Consumer Staples": ["food", "beverage", "dairy", "brewery", "beer", "supermarket", "tobacco", "personal care",
                         "edible oil", "meat", "agricultural products", "snacks", "liquor"],
    "Health Care": ["pharmaceutical", "hospital", "medical device", "biotech", "biologics", "drug", "healthcare",
                    "health care", "vaccine", "clinical trial", "innovative drugs", "diagnostic"],
    "Information Technology": ["semiconductor", "software", "chip", "integrated circuit", "hardware",
                               "electronic components", "smartphone", "cloud services", "it services",
                               "optical", "printed circuit"],
    "Communication Services": ["telecommunications", "mobile network", "5g network", "online games", "social network",
                               "advertising", "media", "broadband", "streaming", "internet platform", "subscribers"],
}
NAME_HINTS = {
    "Financials": ["BANK", "INSURANCE", "INSUR", "SECURITIES", "FINANCIAL", "LIFE", "ASSURANCE", "CAPITAL"],
    "Real Estate": ["PROPERTIES", "PROPERTY", "PPT", "PROP", "LAND", "REAL ESTATE", "REIT", "ESTATE",
                    "DEVELOPMENT", "DEV"],
    "Utilities": ["POWER", "GAS", "WATER", "ELECTRIC", "ENERGY HOLD"],
    "Energy": ["OIL", "PETRO", "COAL", "CNOOC", "SINOPEC"],
    "Materials": ["MINING", "STEEL", "CEMENT", "GOLD", "COPPER", "ALUMIN", "CHEMICAL", "PAPER"],
    "Industrials": ["SHIPPING", "AIRLINE", "AIRWAYS", "RAILWAY", "CONSTRUCTION", "ENGINEERING", "LOGISTICS", "PORT"],
    "Consumer Discretionary": ["MOTOR", "AUTO", "HOTEL", "ENT", "SPORTS", "RETAIL", "TRAVEL", "EDU"],
    "Consumer Staples": ["FOOD", "BEER", "BREW", "DAIRY", "BEVERAGE", "MENGNIU", "TINGYI", "WANT WANT"],
    "Health Care": ["PHARM", "MEDICAL", "HEALTH", "BIO", "HOSPITAL"],
    "Information Technology": ["TECH", "SEMI", "SOFTWARE", "ELECTRONIC", "SMIC"],
    "Communication Services": ["TELECOM", "MOBILE", "UNICOM", "MEDIA", "TENCENT", "NETEASE"],
}


def hk_sector(name: str, text: str | None = None, is_reit: bool = False) -> tuple[str | None, float]:
    """Return (sector, confidence 0-1) from keyword counts in the report (and name hints)."""
    if is_reit:
        return "Real Estate", 1.0
    score: Counter = Counter()
    up = (name or "").upper()
    for sec, hints in NAME_HINTS.items():
        for hnt in hints:
            if re.search(rf"\b{re.escape(hnt)}", up):
                score[sec] += 25
    if text:
        low = text[:60000].lower()
        for sec, words in KEYWORDS.items():
            for w in words:
                score[sec] += min(len(re.findall(rf"\b{re.escape(w)}", low)), 15)  # no single word dominates
    if not score:
        return None, 0.0
    (best, top), *rest = score.most_common(2) + [(None, 0)]
    second = rest[0][1] if rest else 0
    conf = float(top / (top + second)) if top + second > 0 else 0.0
    if top < 5 or conf < 0.57:
        return "Mixed / unclear", conf  # don't guess: conglomerates and unclear reports stay unlabelled
    return best, conf
