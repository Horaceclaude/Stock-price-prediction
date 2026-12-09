"""Expert videos: which stocks and ETFs well-known professional YouTube channels talked about, in what tone, and
what happened to those prices afterwards.

Rule-based, no AI: it reads only each video's title and description (from YouTube's public feeds). A security is
recognised by its everyday or legal name, or by an explicit ticker ($NVDA, NYSE: XOM, (MSFT), 0700.HK). The tone is
read from the sentence that mentions it: advice words (buy, undervalued, top pick / sell, overvalued, avoid), with
negations ("not a buy") flipped and questions kept as questions. A stated value ("worth $650") is compared with
today's price. Every mention is archived, so each channel's record (how the stocks it sounded positive or negative
about did against the market afterwards) builds up night after night."""
from __future__ import annotations

import logging
import math
import re
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from .. import config
from ..data import youtube as YT

log = logging.getLogger(__name__)
RECENT_DAYS = 30           # "recent mentions" window for the lists
HORIZONS = {"1m": 21, "3m": 63}  # trading days after a mention used for the record

# ---------------------------------------------------------------------------------------------- names and aliases
LEGAL = {"inc", "incorporated", "corp", "corporation", "co", "company", "companies", "ltd", "limited", "plc", "holdings",
         "holding", "group", "sa", "nv", "ag", "se", "lp", "llc", "trust", "the", "class", "adr", "ads", "spa", "ab", "asa",
         "oyj", "w", "sw", "s", "h", "de", "l", "p", "n", "v", "a", "b", "c", "reit", "hold", "co-w", "etf", "fund"}
# single words that are also everyday words: never used alone as a company name
COMMON = set("""american general united first public national international global southern northern western eastern central
pacific atlantic target shell block gap match progressive travelers enterprise arch marathon ross snap square best ball
carrier crown edison eaton dominion duke hartford principal regions state street fifth third citizens discover capital
energy health bank china hong kong sun link power great golden star focus vision future smart simon lincoln henry jack
apple amazon visa oracle meta alphabet booking chart premier prime select service services resources realty properties
financial insurance industries technologies technology systems solutions brands foods motors energy mining materials
holdings partners trust bancorp healthcare pharmaceuticals therapeutics communications entertainment media networks
international development investment investments securities exchange markets market world new old news united express
alliance summit apex pioneer frontier liberty heritage legacy unity union constellation equity element elevance
intuitive natural nature quest republic sempra southern ventas welltower zoetis fortive keysight nasdaq waters
champion corning mosaic ferguson ally bath brown camden century charter mobile mobility catalyst cardinal compass
harbor beacon anchor stellar signet regal royal noble pioneer vertex""".split())
COMMON -= {"apple", "amazon", "visa", "oracle", "meta", "alphabet", "booking", "zoetis", "sempra", "welltower", "ventas",
           "fortive", "keysight", "elevance"}  # distinctive enough on their own when capitalised
# well-known everyday names that differ from the legal name (only used when the ticker is in the universe)
MANUAL = {
    "US:GOOGL": ["Google", "Alphabet"], "US:META": ["Meta", "Facebook", "Meta Platforms"], "US:AMZN": ["Amazon"],
    "US:AAPL": ["Apple"], "US:MSFT": ["Microsoft"], "US:NVDA": ["Nvidia"], "US:TSLA": ["Tesla"], "US:NFLX": ["Netflix"],
    "US:AVGO": ["Broadcom"], "US:AMD": ["AMD", "Advanced Micro Devices"], "US:INTC": ["Intel"], "US:ORCL": ["Oracle"],
    "US:CRM": ["Salesforce"], "US:ADBE": ["Adobe"], "US:IBM": ["IBM"], "US:PLTR": ["Palantir"], "US:KO": ["Coca-Cola"],
    "US:PEP": ["PepsiCo", "Pepsi"], "US:MCD": ["McDonald's", "McDonalds"], "US:WMT": ["Walmart"], "US:COST": ["Costco"],
    "US:HD": ["Home Depot"], "US:NKE": ["Nike"], "US:SBUX": ["Starbucks"], "US:DIS": ["Disney"],
    "US:JPM": ["JPMorgan", "JP Morgan", "J.P. Morgan", "JPMorgan Chase"], "US:GS": ["Goldman Sachs", "Goldman"],
    "US:MS": ["Morgan Stanley"], "US:BAC": ["Bank of America"], "US:WFC": ["Wells Fargo"], "US:C": ["Citigroup", "Citi"],
    "US:BRK-B": ["Berkshire Hathaway", "Berkshire"], "US:V": ["Visa"], "US:MA": ["Mastercard"], "US:PYPL": ["PayPal"],
    "US:XOM": ["Exxon", "ExxonMobil", "Exxon Mobil"], "US:CVX": ["Chevron"], "US:LLY": ["Eli Lilly", "Lilly"],
    "US:NVO": ["Novo Nordisk"], "US:PFE": ["Pfizer"], "US:MRK": ["Merck"], "US:JNJ": ["Johnson & Johnson", "J&J"],
    "US:UNH": ["UnitedHealth"], "US:BA": ["Boeing"], "US:CAT": ["Caterpillar"], "US:UBER": ["Uber"], "US:F": ["Ford"],
    "US:GM": ["General Motors"], "US:MU": ["Micron"], "US:QCOM": ["Qualcomm"], "US:TSM": ["TSMC", "Taiwan Semiconductor"],
    "US:ASML": ["ASML"], "US:MRVL": ["Marvell"], "US:DELL": ["Dell"], "US:SMCI": ["Super Micro", "Supermicro"],
    "US:SNOW": ["Snowflake"], "US:NOW": ["ServiceNow"], "US:SHOP": ["Shopify"], "US:SPOT": ["Spotify"],
    "US:ABNB": ["Airbnb"], "US:BABA": ["Alibaba"], "US:CLX": ["Clorox"], "US:MO": ["Altria"], "US:PM": ["Philip Morris"],
    "US:PG": ["Procter & Gamble", "P&G"], "US:CL": ["Colgate"], "US:VZ": ["Verizon"], "US:T": ["AT&T"],
    "US:CMCSA": ["Comcast"], "US:RIVN": ["Rivian"], "US:CSCO": ["Cisco"], "US:ABBV": ["AbbVie"], "US:HSBC": ["HSBC"],
    "US:MORN": ["Morningstar"], "US:SPGI": ["S&P Global"], "US:BLK": ["BlackRock"], "US:SCHW": ["Charles Schwab", "Schwab"],
    "HK:0700": ["Tencent", "騰訊"], "HK:9988": ["Alibaba", "阿里巴巴"], "HK:3690": ["Meituan", "美團"], "HK:1810": ["Xiaomi", "小米"],
    "HK:1211": ["BYD", "比亞迪"], "HK:9618": ["JD.com", "京東"], "HK:9888": ["Baidu", "百度"], "HK:9999": ["NetEase", "網易"],
    "HK:2015": ["Li Auto", "理想汽車"], "HK:9866": ["NIO", "蔚來"], "HK:9868": ["XPeng", "Xpeng", "小鵬"], "HK:1024": ["Kuaishou", "快手"],
    "HK:0005": ["HSBC", "匯豐"], "HK:1299": ["AIA", "友邦"], "HK:0941": ["China Mobile", "中國移動", "中移動"],
    "HK:2318": ["Ping An", "中國平安"], "HK:3750": ["CATL", "寧德時代"], "HK:0981": ["SMIC", "中芯"], "HK:0992": ["Lenovo", "聯想"],
    "HK:0175": ["Geely", "吉利"], "HK:2020": ["Anta", "安踏"], "HK:2331": ["Li Ning", "李寧"], "HK:9992": ["Pop Mart", "泡泡瑪特"],
    "HK:0388": ["Hong Kong Exchanges", "HKEX", "港交所"], "HK:0016": ["Sun Hung Kai Properties", "新鴻基地產"],
    "HK:0001": ["CK Hutchison", "長和"], "HK:0823": ["Link REIT", "領展"], "HK:0027": ["Galaxy Entertainment", "銀河娛樂"],
    "HK:1928": ["Sands China", "金沙中國"], "HK:0011": ["Hang Seng Bank", "恒生銀行"], "HK:2888": ["Standard Chartered", "渣打"],
    "HK:1398": ["ICBC", "工商銀行"], "HK:0939": ["China Construction Bank", "建設銀行"], "HK:3988": ["Bank of China", "中國銀行"],
    "HK:0857": ["PetroChina", "中石油"], "HK:0883": ["CNOOC", "中海油"], "HK:0386": ["Sinopec", "中石化"],
    "HK:0728": ["China Telecom", "中國電信"], "HK:0762": ["China Unicom", "中國聯通"], "HK:9961": ["Trip.com", "攜程"],
    "HK:9626": ["Bilibili", "嗶哩嗶哩"], "HK:2899": ["Zijin Mining", "紫金礦業"], "HK:0300": ["Midea", "美的"],
    "HK:6690": ["Haier", "海爾"], "HK:2800": ["Tracker Fund", "盈富基金"], "HK:2382": ["Sunny Optical", "舜宇"],
    "HK:0688": ["China Overseas Land", "中國海外發展"], "HK:2628": ["China Life", "中國人壽"],
}
# upper-case words that look like tickers but are not stock calls
STOP_UPPER = set("""AI CEO CFO CIO COO CTO ETF ETFS IPO GDP CPI PCE PPI FED FOMC ECB BOJ BOE PBOC USA US UK EU IT TV PM AM ET
PT EST LIVE NEW NOW ALL ONE TWO BIG WSJ FT CNBC AND THE FOR ARE CAN OUT YOU WHY HOW WHAT WILL BUY SELL HOLD RSI EPS PE
PEG ROE ROI DCF SEC NYSE IRA AT ON SO GO BE DO NO OR IF IN IS TO OF BY MY WE UP AN AS IRS DOJ FTC FDA NATO OPEC IMF
LLC INC USD HKD CNY JPY EUR GBP Q1 Q2 Q3 Q4 FY YTD M&A AGI GPU CPU EV EVS VC PE HR OK TBD ESG CEOS""".split())
ISSUER = re.compile(r"^(?:[\s'’s]*[A-Z][\w&.\-]*){0,5}\s+(?:ETFs?|Funds?|Trust)\b")
ROLE = re.compile(r"\b(ceo|cfo|cio|coo|cto|chief|head|co-head|strategist|economist|analyst|president|chair|chairman|"
                  r"chairwoman|partner|founder|director|executive|manager|trader|banker|officer|vice)\b", re.I)


def _clean_name(name: str) -> list[str]:
    s = re.sub(r"\(.*?\)", " ", str(name))
    s = s.replace("&", " and ").replace("-W", " ").replace("-SW", " ")
    toks = [t for t in re.split(r"[^A-Za-z0-9'.]+", s) if t]
    toks = [t.strip(".'").lower() for t in toks]
    while toks and toks[-1] in LEGAL:
        toks.pop()
    return [t for t in toks if t]


def build_aliases(securities: list[dict]) -> dict:
    """securities: [{'id', 'symbol', 'name', 'market', 'is_etf'}]. Returns matchers for find_mentions."""
    ids = {s["id"] for s in securities}
    multi, single, tick_us, tick_hk, etf = [], [], {}, {}, set()
    for s in securities:
        sid, sym = s["id"], str(s["symbol"])
        if s["market"] == "US":
            tick_us[sym.upper()] = sid
            if s.get("is_etf"):
                etf.add(sym.upper())
        else:
            tick_hk[sym.zfill(4)] = sid
        toks = _clean_name(s.get("name") or "")
        if s.get("is_etf") or not toks:
            continue
        if len(toks) >= 2 and len(" ".join(toks)) >= 8:
            multi.append((toks, sid))
        elif (s["market"] == "US" and len(toks) == 1 and len(toks[0]) >= 5 and toks[0] not in COMMON
              and not toks[0].isdigit()):
            single.append((toks[0], sid))
    for sid, names in MANUAL.items():
        if sid not in ids:
            continue
        for n in names:
            if re.search(r"[一-鿿]", n):
                multi.append(([n], sid))            # Chinese names: plain substring
            elif " " in n:
                multi.append((n.replace("&", " and ").lower().split(), sid))
            else:
                single.append((n, sid))
    pats = []
    for toks, sid in multi:
        if re.search(r"[一-鿿]", toks[0]):
            pats.append((re.compile(re.escape(toks[0])), sid, len(toks[0]) * 3))
            continue
        body = r"[\s\-]+".join(r"(?:and|&)" if t == "and" else re.escape(t) for t in toks)
        pats.append((re.compile(r"(?<![\w$])" + body + r"(?![\w])", re.I), sid, len(" ".join(toks))))
    for w, sid in single:
        forms = {w.upper()} if w.isupper() else {w if w[0].isupper() else w.capitalize(), w.upper()}
        if w.lower() in MANUAL_CASED:
            forms = {MANUAL_CASED[w.lower()], MANUAL_CASED[w.lower()].upper()}
        pats.append((re.compile(r"(?<![\w$])(?:" + "|".join(re.escape(f) for f in sorted(forms)) + r")(?![\w])"), sid, len(w)))
    return {"patterns": pats, "us": tick_us, "hk": tick_hk, "etf": etf}


# names whose capitalisation matters (short names that are everyday words in lower case)
MANUAL_CASED = {"ford": "Ford", "dell": "Dell", "visa": "Visa", "nike": "Nike", "uber": "Uber", "citi": "Citi", "meta": "Meta",
                "apple": "Apple", "amazon": "Amazon", "oracle": "Oracle", "anta": "Anta", "nio": "NIO", "amd": "AMD",
                "ibm": "IBM", "aia": "AIA", "byd": "BYD", "hsbc": "HSBC", "catl": "CATL", "smic": "SMIC", "icbc": "ICBC",
                "hkex": "HKEX", "asml": "ASML", "tsmc": "TSMC", "cnooc": "CNOOC", "lilly": "Lilly", "merck": "Merck",
                "intel": "Intel", "tesla": "Tesla", "micron": "Micron", "xpeng": "XPeng", "midea": "Midea", "haier": "Haier",
                "geely": "Geely", "baidu": "Baidu", "colgate": "Colgate", "goldman": "Goldman", "j&j": "J&J", "p&g": "P&G"}

TICKER_FORMS = [
    (re.compile(r"\$([A-Z]{1,5}(?:[.\-][A-Z])?)\b"), "us"),
    (re.compile(r"\b(?:NYSE(?:\s?Arca)?|NASDAQ|Nasdaq|AMEX|BATS)\s*:\s*([A-Z]{1,5}(?:[.\-][A-Z])?)\b"), "us"),
    (re.compile(r"\(([A-Z]{2,5})\)"), "us"),
    (re.compile(r"\b([A-Z]{2,5})\s+(?:stock|shares)\b"), "us"),
    (re.compile(r"\b(\d{1,5})\.HK\b"), "hk"),
    (re.compile(r"\b(?:HKEX|HK|SEHK)\s*:\s*(\d{1,5})\b"), "hk"),
    (re.compile(r"\b(\d{4})\s+HK\b"), "hk"),
]


def find_mentions(sentence: str, al: dict) -> list[tuple[str, int, int]]:
    """(security id, start, end) for each security named in the sentence; overlapping matches keep the longest."""
    hits = []
    for pat, sid, size in al["patterns"]:
        for m in pat.finditer(sentence):
            if ISSUER.match(sentence[m.end():]):
                continue  # 'JPMorgan Equity Premium ETF', 'Vanguard ... Fund': a fund by that company, not its stock
            hits.append((m.start(), m.end(), sid, size))
    for pat, kind in TICKER_FORMS:
        for m in pat.finditer(sentence):
            t = m.group(1)
            if kind == "us":
                t = t.replace(".", "-")
                if t in STOP_UPPER and not m.group(0).startswith("$"):
                    continue
                sid = al["us"].get(t)
            else:
                sid = al["hk"].get(t.zfill(4))
            if sid:
                hits.append((m.start(), m.end(), sid, 100))
    # ETF tickers on their own (rarely English words), e.g. "SPY", "QQQ", "SOXL"
    for m in re.finditer(r"(?<![\w$])([A-Z]{3,5})(?![\w])", sentence):
        t = m.group(1)
        if t in al["etf"] and t not in STOP_UPPER and not sentence.isupper():
            hits.append((m.start(), m.end(), al["us"][t], 50))
    hits.sort(key=lambda h: (-h[3], -(h[1] - h[0])))
    kept = []
    for h in hits:
        if any(not (h[1] <= k[0] or h[0] >= k[1]) for k in kept):
            continue
        kept.append(h)
    return [(h[2], h[0], h[1]) for h in sorted(kept)]


def person_of(sentence: str, start: int, end: int) -> bool:
    """'Microsoft's Amy Hood on ...': an executive speaking; what follows is their topic, not a call on the stock."""
    return bool(re.match(r"\s*['’]s?\s+[A-Z][a-z]+(?:[\s-][A-Z][\w'’-]+)+", sentence[end:end + 60]))


# a guest credit: 'Headline — Liz Ann Sonders, Charles Schwab', 'with Jan Hatzius (Goldman Sachs)'
GUEST = re.compile(r"(?:[—–|•:]\s*|\s-\s+|\b(?i:with|featuring|guests?|joined by|speaks? (?:to|with)|talks? (?:to|with)|"
                   r"interviews?)\s+)((?:[A-Z][a-z'’\-]+\.?\s+){1,3}[A-Z][a-z'’\-]+)\s*[,(]\s*$")


def is_affiliation(sentence: str, start: int, spans: list[tuple[int, int]] = ()) -> bool:
    """'co-head of M&A at JPMorgan', 'chief strategist at Goldman Sachs', '— Veronica Clark, Citi Research': the
    company is a guest's employer. `spans` are the other securities named in the sentence: 'Wells Fargo, Citigroup'
    is a list of companies, not a person and their employer."""
    before = sentence[max(0, start - 70):start]
    if re.search(r"\b(at|of|from|with)\s+(the\s+)?$", before, re.I) and ROLE.search(before):
        return True
    g = GUEST.search(sentence[:start])
    if g and not any(a < g.end(1) and b > g.start(1) for a, b in spans):
        return True
    after = sentence[start:start + 90]
    if re.match(r"[\w.&\- ]+?['’]s\s+(?:[\w\-]+\s+){0,4}?" + ROLE.pattern, after, re.I):
        return True
    # a bank's research about something else: "JPMorgan's note on Nvidia", "Goldman's price target for Apple"
    return bool(re.match(r"[\w.&\- ]+?['’]s\s+(?:[\w\-]+\s+){0,2}?(?:notes?|reports?|research|calls?|upgrade|downgrade|"
                         r"price targets?|ratings?|survey|team|desk|forecasts?|outlook)\s+(?:on|for|of|about)\b", after, re.I))


def is_figure_of_speech(sentence: str, start: int, end: int) -> bool:
    """'the Goldman Sachs of Turkey', 'the Nvidia of China': a comparison, not news about that company."""
    return bool(re.search(r"\bthe\s+$", sentence[max(0, start - 6):start], re.I)
                and re.match(r"\s+(?:of|for)\s+(?:the\s+)?[A-Z]", sentence[end:end + 30]))


# ---------------------------------------------------------------------------------------------- tone
POS = [r"\bbuy(?:s|ing)?\b(?![\s-]?backs?)", r"\bbought\b", r"\badd(?:s|ed|ing)? to\b", r"\binitiat(?:e|es|ed|ing) (?:a )?position\b", r"\bundervalued\b", r"\bbullish\b", r"\btop (?:stock )?picks?\b",
       r"\bbest (?:stock|idea|pick)s?\b", r"\bstrong buy\b", r"\bupgrade[sd]?\b", r"\boutperform(?:s|ing)?\b",
       r"\boverweight\b", r"\battractive\b", r"\bbargains?\b", r"\bcheap\b", r"\bopportunit(?:y|ies)\b",
       r"\baccumulat(?:e|ing)\b", r"\bupside\b", r"\bworth (?:buying|owning)\b", r"\bconviction\b",
       r"\bfavou?rites?\b", r"\benter the stock\b", r"\bload(?:ing)? up\b", r"\bbeats? (?:estimates|expectations)\b",
       r"\brais(?:e|es|ed|ing) (?:its |the |our )?(?:fair value|price target|guidance|outlook)\b"]
NEG = [r"\bsell(?:s|ing)?\b(?![\s-]?offs?)", r"\bsold\b(?!\s+(?:out|off))", r"\btrimm(?:ed|ing)\b", r"\bexit(?:ed|ing)\b", r"\bovervalued\b", r"\bbearish\b", r"\bavoid(?:s|ing)?\b",
       r"\bshort(?:s|ing)?\b(?![\s-](?:term|interest|squeeze|seller|sellers))", r"\bdowngrade[sd]?\b",
       r"\bunderperform(?:s|ing)?\b", r"\bunderweight\b", r"\bexpensive\b", r"\bbubble\b", r"\boverpriced\b",
       r"\bcut (?:its |the |our )?(?:stock'?s )?(?:fair value|price target|guidance|outlook)\b", r"\bstay away\b",
       r"\bred flags?\b", r"\bmiss(?:es|ed)? (?:estimates|expectations)\b", r"\bdumping\b"]
NEGATION = re.compile(r"\b(?:not|no longer|never|stop|don'?t|doesn'?t|isn'?t|aren'?t|won'?t|wasn'?t|no)\b(?:\s+\w+){0,2}\s*$", re.I)
POS_RE = [re.compile(p, re.I) for p in POS]
NEG_RE = [re.compile(p, re.I) for p in NEG]
VALUE_BEFORE = re.compile(r"(?:US)?\$\s?([\d,]+(?:\.\d+)?)\s*(trillion|billion|million|tn|bn|t|b|m)?\s+(?:per[\s-]share\s+)?"
                          r"(?:fair[\s-]value|price target|target price|valuation)\b", re.I)
VALUE_RE = re.compile(r"(?:\bworth|\bfair value(?: estimate)?(?: of| is| at| to)?|\bvalued?\b (?:it |the stock |the company |"
                      r"them |the shares )?at|\bprice target(?: of| to)?|\btarget price(?: of)?)\s*(?:is\s*|of\s*)?(?:US)?\$\s?"
                      r"([\d,]+(?:\.\d+)?)\s*(trillion|billion|million|tn|bn|t|b|m)?\b", re.I)
SCALE = {"trillion": 1e12, "tn": 1e12, "t": 1e12, "billion": 1e9, "bn": 1e9, "b": 1e9, "million": 1e6, "m": 1e6}


HEDGE = re.compile(r"\b(?:find out (?:if|whether)|whether|wonder(?:s|ing)? (?:if|whether)|should you|is it time|"
                   r"is now the time|ask(?:s|ed)? (?:if|whether))\b", re.I)
CLAUSE = re.compile(r"\s*(?:[,;:()\[\]—–]|\s-\s|\bbut\b|\bwhile\b|\bwhereas\b|\balthough\b|\bthough\b)\s*", re.I)


def clause_at(sentence: str, start: int, end: int) -> str:
    """The part of the sentence around a mention, between punctuation or 'but/while/although'. A question mark at
    the end of the sentence is kept, so questions stay questions."""
    cuts = [0] + [m.end() for m in CLAUSE.finditer(sentence) if m.end() <= start] 
    stops = [m.start() for m in CLAUSE.finditer(sentence) if m.start() >= end] + [len(sentence)]
    part = sentence[max(cuts):min(stops)].strip()
    return part + ("?" if sentence.rstrip().endswith("?") and not part.endswith("?") else "")


def tone(sentence: str) -> str:
    """positive / negative / mixed / question / neutral, from advice words in one sentence (or clause)."""
    s = re.sub(r"#\w+", " ", sentence).strip()          # hashtags such as '#shorts' are not advice
    if "?" in s or HEDGE.search(s):
        return "question"
    pos = neg = 0
    for rx, sign in [(r, 1) for r in POS_RE] + [(r, -1) for r in NEG_RE]:
        for m in rx.finditer(s):
            flip = NEGATION.search(s[:m.start()]) is not None
            if (sign > 0) != flip:
                pos += 1
            else:
                neg += 1
    if pos and neg:
        return "mixed"
    return "positive" if pos else "negative" if neg else "neutral"


def stated_value(sentence: str) -> tuple[float, bool] | None:
    """('worth $650' -> (650, False)); ('valued at $1.5 trillion' -> (1.5e12, True) = a whole-company value)."""
    m = VALUE_RE.search(sentence) or VALUE_BEFORE.search(sentence)
    if not m:
        return None
    try:
        v = float(m.group(1).replace(",", ""))
    except ValueError:
        return None
    sc = (m.group(2) or "").lower()
    return (v * SCALE[sc], True) if sc in SCALE else (v, False)


# ---------------------------------------------------------------------------------------------- videos
PROMO = re.compile(r"@\w|#\w|subscribe|sponsor|use code|promo|discount|% off|follow us|disclaimer|"
                   r"not (?:investment|financial) advice|patreon|merch|newsletter|sign up|membership|affiliate|"
                   r"podcast app|apple podcasts|spotify|instagram|linkedin|facebook|tiktok", re.I)


def sentences(title: str, description: str) -> list[tuple[str, bool]]:
    """(sentence, is_title). Promotional and link lines are dropped; chapter timestamps are stripped."""
    out = [(title.strip(), True)]
    for line in (description or "").splitlines():
        line = re.sub(r"^\s*\d{1,2}:\d{2}(?::\d{2})?\s*[-–—:]?\s*", "", line)
        line = re.sub(r"https?://\S+|www\.\S+", " ", line).strip()   # keep the words around a link
        if not line or PROMO.search(line):
            continue
        for s in re.split(r"(?<=[.!?])\s+(?=[A-Z0-9\"'“])", line):
            s = s.strip()
            if len(s) >= 12:
                out.append((s, False))
    return out


EVIDENCE_CHARS = 240


def _window(s: str, a: int, b: int, size: int = EVIDENCE_CHARS) -> str:
    """At most `size` characters of the sentence around the mention at [a, b), so the quote always contains it."""
    if len(s) <= size:
        return s
    lo = max(0, min(a - (size - (b - a)) // 2, len(s) - size))
    hi = lo + size
    return ("…" if lo else "") + s[lo:hi].strip() + ("…" if hi < len(s) else "")


def analyse_video(v: dict, al: dict, self_ids: set[str], prices: dict) -> dict:
    """Mentions in one video: {id: {tone, evidence, in_title, value}}."""
    found: dict[str, dict] = {}
    for s, is_title in sentences(v["title"], v.get("description", "")):
        named = find_mentions(s, al)
        spans = [(a, b) for _, a, b in named]
        ms = [(sid, a, b) for sid, a, b in named if sid not in self_ids and not is_affiliation(s, a, spans)
              and not is_figure_of_speech(s, a, b)]
        if not ms:
            continue
        ids_here = {sid for sid, _, _ in ms}
        val = stated_value(s) if len(ids_here) == 1 else None
        tone_of, span_of = {}, {}
        for sid, a, b in ms:  # the tone around each mention, not of the whole sentence
            span_of.setdefault(sid, (a, b))
            t = "neutral" if person_of(s, a, b) else tone(clause_at(s, a, b))
            if tone_of.get(sid) in (None, "neutral", "question"):
                tone_of[sid] = t
        for sid in ids_here:
            t = tone_of[sid]
            rec = found.setdefault(sid, {"tones": [], "evidence": None, "in_title": False, "value": None})
            rec["tones"].append((t, is_title))
            if is_title:
                rec["in_title"] = True
            if val and rec["value"] is None:
                p = prices.get(sid) or {}
                ref = p.get("market_cap") if val[1] else (p.get("price") if p.get("market") == "US" else None)
                if ref and ref > 0:
                    rec["value"] = {"stated": val[0], "whole_company": val[1], "upside": val[0] / ref - 1}
                    rec["evidence"], rec["_ev_tone"] = _window(s, *span_of[sid]), "value"   # the sentence with the value
            if rec.get("_ev_tone") != "value" and (rec["evidence"] is None or (
                    t in ("positive", "negative") and rec.get("_ev_tone") not in ("positive", "negative"))):
                rec["evidence"] = _window(s, *span_of[sid])
                rec["_ev_tone"] = t
    out = {}
    for sid, rec in found.items():
        tt = [t for t, _ in rec["tones"]]
        title_t = [t for t, it in rec["tones"] if it]
        if rec["value"] is not None and abs(rec["value"]["upside"]) >= 0.10:
            final = "positive" if rec["value"]["upside"] > 0 else "negative"
        elif title_t and title_t[0] != "neutral":
            final = title_t[0]
        else:
            p, n = tt.count("positive"), tt.count("negative")
            final = "mixed" if p and n else "positive" if p else "negative" if n else (
                "question" if "question" in tt else "mixed" if "mixed" in tt else "neutral")
        out[sid] = {"tone": final, "evidence": rec["evidence"], "in_title": rec["in_title"], "value": rec["value"]}
    return out


# ---------------------------------------------------------------------------------------------- record
def track_record(arch: pd.DataFrame, adj: dict, idx_level: dict, market_of: dict) -> dict:
    """For archived positive/negative mentions old enough: the stock's return minus the market's over 1 and 3 months,
    entering at the first close after the video was published."""
    rows = []
    for r in arch.itertuples(index=False):
        if r.tone not in ("positive", "negative"):
            continue
        s, m = adj.get(r.id), market_of.get(r.id)
        L = idx_level.get(m)
        if s is None or L is None or len(s) < 5:
            continue
        d0 = pd.Timestamp(r.published)
        pos = s.index.searchsorted(d0, side="right")
        if pos >= len(s):
            continue
        rec = {"channel": r.channel, "tone": r.tone}
        for k, h in HORIZONS.items():
            if pos + h < len(s):
                t0, t1 = s.index[pos], s.index[pos + h]
                lm0, lm1 = L.asof(t0), L.asof(t1)
                if np.isfinite(lm0) and np.isfinite(lm1) and lm0 > 0:
                    rec[k] = float(s.iloc[pos + h] / s.iloc[pos] - 1) - float(lm1 / lm0 - 1)
        if len(rec) > 2:
            rows.append(rec)
    if not rows:
        return {}
    df = pd.DataFrame(rows)
    out = {}
    for (ch, tn), g in list(df.groupby(["channel", "tone"])) + [(("All channels", tn), g) for tn, g in df.groupby("tone")]:
        e = {}
        for k in HORIZONS:
            if k in g and g[k].notna().any():
                x = g[k].dropna()
                hit = (x > 0).mean() if tn == "positive" else (x < 0).mean()
                e[k] = {"n": int(len(x)), "mean_excess": float(x.mean()), "median_excess": float(x.median()), "hit_rate": float(hit)}
        if e:
            out.setdefault(ch, {})[tn] = e
    return out


# ---------------------------------------------------------------------------------------------- nightly step
def still_named(row, al: dict, self_ids: set[str], known: set[str], seen: dict) -> bool:
    """Does an archived mention still pass tonight's rules? It is checked against its own stored quote and the video
    title, so improvements to the rules also clean up the record of videos that have left the feed."""
    if row.id in self_ids:
        return False
    if row.id not in known:
        return True                  # not in tonight's universe: keep its history untouched
    texts = [t for t in (row.evidence, row.title) if isinstance(t, str) and t]
    named_anywhere = False
    for text in texts:
        if text not in seen:
            named = find_mentions(text, al)
            spans = [(x, y) for _, x, y in named]
            seen[text] = ({sid for sid, _, _ in named},
                          {sid for sid, x, y in named
                           if not is_affiliation(text, x, spans) and not is_figure_of_speech(text, x, y)})
        anywhere, passing = seen[text]
        if row.id in passing:
            return True
        named_anywhere |= row.id in anywhere
    # not named at all: a quote cut at a fixed length (older archive rows) may have lost the mention, so keep it
    ev = row.evidence if isinstance(row.evidence, str) else ""
    return not named_anywhere and len(ev) >= EVIDENCE_CHARS


def run(http, results: list[dict], adj: dict, idx_ret: dict, store: Path, today: date | None = None) -> dict:
    """Fetch every expert channel's feed, find the securities each video talks about, archive the mentions and
    return the website's experts.json."""
    today = today or date.today()
    cfg = YT.load_channels()
    secs = [{"id": r["id"], "symbol": r["symbol"], "name": r["name"], "market": r["market"], "is_etf": r.get("is_etf")}
            for r in results]
    al = build_aliases(secs)
    info = {r["id"]: {"symbol": r["symbol"], "name": r["name"], "market": r["market"], "price": r["price"],
                      "currency": r.get("currency"), "market_cap": r.get("market_cap"),
                      "rating": (r.get("scorecard") or {}).get("rating"), "score": (r.get("scorecard") or {}).get("score"),
                      "is_etf": bool(r.get("is_etf"))} for r in results}
    sym_to_id = {}
    for r in results:
        sym_to_id.setdefault(f"{r['market']}:{r['symbol']}", r["id"])
    channels, new_rows, fetched, self_by_channel = [], [], set(), {}
    fails = 0
    for ch in cfg.get("channels", []):
        vids = YT.fetch_channel(http, ch["id"]) if fails < 3 else []   # YouTube unreachable: don't keep trying
        fails = 0 if vids else fails + 1
        self_ids = {sym_to_id.get(f"US:{t}") for t in ch.get("self", [])} - {None}
        self_by_channel[ch["name"]] = self_ids
        items = []
        for v in vids:
            fetched.add(v["video_id"])
            ments = analyse_video(v, al, self_ids, info)
            items.append({"video_id": v["video_id"], "title": v["title"], "url": v["url"], "published": v["published"][:10],
                          "views": v.get("views"),
                          "mentions": [{"id": sid, "s": info[sid]["symbol"], "tone": m["tone"]} for sid, m in ments.items()],
                          "_m": ments})
            for sid, m in ments.items():
                new_rows.append({"video_id": v["video_id"], "channel": ch["name"], "published": v["published"][:10],
                                 "id": sid, "tone": m["tone"], "in_title": m["in_title"],
                                 "upside": (m["value"] or {}).get("upside"), "title": v["title"][:200],
                                 "url": v["url"], "evidence": m["evidence"] or ""})
        channels.append({k: ch.get(k) for k in ("name", "id", "kind", "focus", "who", "why")} |
                        {"url": f"https://www.youtube.com/channel/{ch['id']}", "ok": bool(vids),
                         "videos": [{k: x[k] for k in ("video_id", "title", "url", "published", "views", "mentions")} for x in items[:8]]})
    # archive (YouTube's feeds only hold the latest ~15 videos per channel, so history must be kept)
    folder = Path(store) / "experts"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / "mentions.csv.gz"
    old = pd.read_csv(path) if path.exists() else pd.DataFrame()
    rechecked_out = 0
    if len(old):
        old = old[~old["video_id"].isin(fetched)]   # videos still in the feed were re-analysed tonight
        known, seen, n0 = set(info), {}, len(old)
        if n0:
            old = old[[still_named(r, al, self_by_channel.get(r.channel, set()), known, seen)
                       for r in old.itertuples(index=False)]]
        rechecked_out = n0 - len(old)
    arch = pd.concat([old, pd.DataFrame(new_rows)], ignore_index=True) if new_rows else old
    if len(arch):
        arch = arch.drop_duplicates(subset=["video_id", "id"], keep="last").sort_values("published")
        arch.to_csv(path, index=False, compression="gzip")
    # recent mentions per security
    cutoff = (today - timedelta(days=RECENT_DAYS)).isoformat()
    rec = arch[arch["published"] >= cutoff] if len(arch) else arch
    by_sec = {}
    for sid, g in (rec.groupby("id") if len(rec) else []):
        if sid not in info:
            continue
        g = g.sort_values("published", ascending=False)
        latest_per_channel = g.drop_duplicates("channel")
        # videos with a call (a positive/negative tone or a stated value) first, then the news, newest first
        g = g.assign(_call=g["tone"].isin(["positive", "negative"]) | g["upside"].notna()) \
             .sort_values(["_call", "published"], ascending=[False, False])
        tones = latest_per_channel["tone"].value_counts().to_dict()
        by_sec[sid] = {"symbol": info[sid]["symbol"], "name": info[sid]["name"], "market": info[sid]["market"],
                       "rating": info[sid]["rating"], "score": info[sid]["score"], "is_etf": info[sid]["is_etf"],
                       "n_videos": int(len(g)), "n_channels": int(g["channel"].nunique()),
                       "positive": int(tones.get("positive", 0)), "negative": int(tones.get("negative", 0)),
                       "other": int(sum(v for k, v in tones.items() if k not in ("positive", "negative"))),
                       "videos": [{"channel": x.channel, "title": x.title, "url": x.url, "published": x.published,
                                   "tone": x.tone, "evidence": x.evidence if isinstance(x.evidence, str) else "",
                                   "upside": None if pd.isna(x.upside) else float(x.upside)}
                                  for x in g.head(8).itertuples(index=False)]}
    good, bad = ("Strong Buy", "Buy"), ("Reduce", "Avoid")
    lists = {
        "agree_positive": [k for k, v in by_sec.items() if v["positive"] and not v["negative"] and v["rating"] in good],
        "experts_positive_model_negative": [k for k, v in by_sec.items() if v["positive"] and not v["negative"] and v["rating"] in bad],
        "experts_negative_model_positive": [k for k, v in by_sec.items() if v["negative"] and not v["positive"] and v["rating"] in good],
        "most_discussed": sorted(by_sec, key=lambda k: (-by_sec[k]["n_channels"], -by_sec[k]["n_videos"]))[:25],
    }
    for k in ("agree_positive", "experts_positive_model_negative", "experts_negative_model_positive"):
        lists[k].sort(key=lambda s: (-by_sec[s]["positive"] - by_sec[s]["negative"], -(by_sec[s]["score"] or 0)))
    idx_level = {m: np.exp(s.cumsum()) for m, s in idx_ret.items() if s is not None and len(s)}
    market_of = {r["id"]: r["market"] for r in results}
    record = track_record(arch, adj, idx_level, market_of) if len(arch) else {}
    first = str(arch["published"].min()) if len(arch) else None
    log.info("experts: %d channels, %d videos with mentions, %d securities mentioned in %d days",
             sum(c["ok"] for c in channels), len({r["video_id"] for r in new_rows}), len(by_sec), RECENT_DAYS)
    return {"generated": datetime.now(timezone.utc).isoformat(timespec="minutes"), "criteria": cfg.get("criteria", []),
            "recent_days": RECENT_DAYS, "channels": channels, "securities": by_sec, "lists": lists,
            "track_record": record, "archive_since": first, "n_archived_mentions": int(len(arch)),
            "rechecked_out": int(rechecked_out)}
