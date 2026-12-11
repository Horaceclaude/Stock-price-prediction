"""Expert videos: which stocks and ETFs well-known professional YouTube channels talked about, in what tone, and
what happened to those prices afterwards.

Rule-based, no AI: it reads only each video's title and description (from YouTube's public feeds). A security is
recognised by its everyday or legal name, or by an explicit ticker ($NVDA, NYSE: XOM, (MSFT), 0700.HK). The tone is
read from the sentence that mentions it: advice words (buy, undervalued, top pick / sell, overvalued, avoid), with
negations ("not a buy") flipped and questions kept as questions. A stated value ("worth $650") is compared with
today's price. Chinese titles and descriptions (Hong Kong channels) are read the same way: HKEX's official Chinese
names and the usual press nicknames, Cantonese/Chinese advice words (推介, 增持 / 看淡, 減持), negation (唔好買) and
question words (點睇, 邊隻). Every mention is archived, so each channel's record (how the stocks it sounded positive or negative
about did against the market afterwards) builds up night after night."""
from __future__ import annotations

import logging
import math
import re
import unicodedata
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from .. import config
from ..data import hkex as HKX
from ..data import news as NEWS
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
    "HK:2318": ["Ping An", "中國平安"], "HK:3750": ["CATL", "寧德時代"], "HK:0981": ["SMIC", "中芯"], "HK:0992": ["Lenovo", "聯想集團"],
    "HK:0175": ["Geely", "(?<!大)吉利(?!是)"], "HK:2020": ["Anta", "安踏"], "HK:2331": ["Li Ning", "李寧"], "HK:9992": ["Pop Mart", "泡泡瑪特"],
    "HK:0388": ["Hong Kong Exchanges", "HKEX", "港交所"], "HK:0016": ["Sun Hung Kai Properties", "新鴻基地產"],
    "HK:0001": ["CK Hutchison", "長和"], "HK:0823": ["Link REIT", "領展"], "HK:0027": ["Galaxy Entertainment", "銀河娛樂"],
    "HK:1928": ["Sands China", "金沙中國"], "HK:0011": ["Hang Seng Bank", "恒生銀行"], "HK:2888": ["Standard Chartered", "渣打"],
    "HK:1398": ["ICBC", "工商銀行"], "HK:0939": ["China Construction Bank", "建設銀行"], "HK:3988": ["Bank of China", "中國銀行"],
    "HK:0857": ["PetroChina", "中石油"], "HK:0883": ["CNOOC", "中海油"], "HK:0386": ["Sinopec", "中石化"],
    "HK:0728": ["China Telecom", "中國電信"], "HK:0762": ["China Unicom", "中國聯通"], "HK:9961": ["Trip.com", "攜程"],
    "HK:9626": ["Bilibili", "嗶哩嗶哩"], "HK:2899": ["Zijin Mining", "紫金礦業"], "HK:0300": ["Midea", "美的集團"],
    "HK:6690": ["Haier", "海爾"], "HK:2800": ["Tracker Fund", "盈富基金"], "HK:2382": ["Sunny Optical", "舜宇"],
    "HK:0688": ["China Overseas Land", "中國海外發展"], "HK:2628": ["China Life", "中國人壽"],
}
# upper-case words that look like tickers but are not stock calls
STOP_UPPER = set("""AI CEO CFO CIO COO CTO ETF ETFS IPO GDP CPI PCE PPI FED FOMC ECB BOJ BOE PBOC USA US UK EU IT TV PM AM ET
PT EST LIVE NEW NOW ALL ONE TWO BIG WSJ FT CNBC AND THE FOR ARE CAN OUT YOU WHY HOW WHAT WILL BUY SELL HOLD RSI EPS PE
PEG ROE ROI DCF SEC NYSE IRA AT ON SO GO BE DO NO OR IF IN IS TO OF BY MY WE UP AN AS IRS DOJ FTC FDA NATO OPEC IMF
LLC INC USD HKD CNY JPY EUR GBP Q1 Q2 Q3 Q4 FY YTD M&A AGI GPU CPU EV EVS VC PE HR OK TBD ESG CEOS PB PS ROA ROIC EBIT
EBITDA NAV AUM HIBOR LIBOR SOFR QE QT RRR LPR MLF PMI YOY MOM HK CN ADR AH KOL VIX DJ ATH OTC MQ IG FB YT KK HSI HSCEI
TECH SPX NDX DXY GOLD OIL REIT REITS APP""".split())
ISSUER = re.compile(r"^(?:[\s'’s]*[A-Z][\w&.\-]*){0,5}\s+(?:ETFs?|Funds?|Trust)\b")
ROLE = re.compile(r"\b(ceo|cfo|cio|coo|cto|chief|head|co-head|strategist|economist|analyst|president|chair|chairman|"
                  r"chairwoman|partner|founder|director|executive|manager|trader|banker|officer|vice)\b", re.I)


# ---------------------------------------------------------------------------------------------- Chinese (Hong Kong)
CJK = "\u4e00-\u9fff"
HAS_CJK = re.compile(f"[{CJK}]")
ZH_SUFFIX = re.compile(r"(?:-[A-Z]{1,3}|[A-Z])$")                 # 小米集團-W, 太古股份公司A (after normalising)
ZH_GENERIC = ("控股有限公司", "股份有限公司", "有限公司", "股份公司", "控股", "集團", "股份")
# short forms that are everyday words, places, or shared by several companies: never used on their own
ZH_COMMON = set("""美的 北京 上海 中信 上美 聯想 中國 香港 國際 環球 亞洲 東方 時代 世界 未來 創新 中華 平安 華夏 南方 光大
安信 理想 電能 煤氣 創科 中生 國泰 金融 科技 能源 銀行 地產 保險 證券 首程 思科""".split())
# usual Hong Kong press names (checked against HKEX's official Chinese names) and Chinese names of US companies.
# A '(?!...)' tail keeps a name from matching inside an everyday word (高通脹 = high inflation, 新地標 = new landmark).
# US banks and brokers are left out: in Chinese financial news they are nearly always the source of a research note.
ZH_NAMES = {
    "HK:0016": ["新地(?!方|盤|標|區|段|產|皮)"], "HK:0012": ["恒地"], "HK:1113": ["長實"], "HK:0004": ["九倉"],
    "HK:0066": ["港鐵"], "HK:0002": ["中電(?!信|網|力|子|池|動|視)"], "HK:0003": ["中華煤氣"], "HK:0019": ["太古(?!地產|城|廣場)"],
    "HK:0027": ["銀娛"], "HK:0880": ["澳博"], "HK:2282": ["美高梅"], "HK:1128": ["永利"], "HK:0939": ["建行(?!人)"],
    "HK:1398": ["(?<![化加施手人分員勞])工行"], "HK:3988": ["(?<![集空途])中行(?!動|走|駛|程|情)"], "HK:1288": ["農行"], "HK:3328": ["(?<![成外社])交行(?!情|動|為)"], "HK:3968": ["招行"],
    "HK:2318": ["平保"], "HK:2628": ["國壽"], "HK:2601": ["太保"], "HK:1339": ["(?<![個老病投])人保(?!險|障|護)"], "HK:1088": ["神華"],
    "HK:1347": ["華虹"], "HK:2018": ["瑞聲"], "HK:9863": ["零跑"], "HK:9988": ["阿里(?!健康|影業|山)"], "HK:9626": ["B站"],
    "HK:2319": ["蒙牛"], "HK:2313": ["申洲"], "HK:9926": ["康方"], "HK:3692": ["翰森"], "HK:1109": ["潤地"],
    "HK:0014": ["希慎"], "HK:0083": ["信置"], "HK:0688": ["中海外"], "HK:1997": ["九置"], "HK:0728": ["中電信"],
    "HK:2800": ["盈富"], "HK:3908": ["中金(?!所|黃金)"], "HK:2899": ["紫金"], "HK:1928": ["金沙"], "HK:0778": ["置富"],
    "HK:2778": ["冠君"], "HK:0005": ["匯控", "滙控", "滙豐"],
    "US:NVDA": ["英偉達", "輝達"], "US:AAPL": ["蘋果(?!日報)"], "US:MSFT": ["微軟"], "US:TSLA": ["特斯拉"],
    "US:AMZN": ["亞馬遜"], "US:GOOGL": ["谷歌"], "US:AVGO": ["博通"], "US:MU": ["美光"], "US:AMD": ["超微(?!電腦)"],
    "US:INTC": ["英特爾"], "US:ORCL": ["甲骨文"], "US:NFLX": ["網飛"], "US:TSM": ["台積電"], "US:QCOM": ["高通(?!脹)"],
    "US:ASML": ["阿斯麥"], "US:ARM": ["安謀"], "US:LLY": ["禮來"], "US:PFE": ["輝瑞"], "US:BA": ["波音"],
    "US:DIS": ["迪士尼"], "US:SBUX": ["星巴克"], "US:KO": ["可口可樂"], "US:MCD": ["麥當勞"], "US:WMT": ["沃爾瑪"],
    "US:COST": ["好市多"], "US:NKE": ["耐克"], "US:XOM": ["埃克森美孚"], "US:CVX": ["雪佛龍"], "US:MA": ["萬事達"],
    "US:BRK-B": ["巴郡"], "US:PDD": ["拼多多"], "US:FUTU": ["富途"], "US:UNH": ["聯合健康"], "US:SMCI": ["超微電腦"],
    "US:MSTR": ["微策略"], "US:CSCO": ["思科"], "US:NVO": ["諾和諾德"],
}
# banks and brokers: "匯豐料…" / "中金指…" is their research speaking, not news about their own shares
ZH_BROKERS = {"HK:0005", "HK:2888", "HK:0011", "HK:2388", "HK:0023", "HK:3988", "HK:1398", "HK:0939", "HK:1288",
              "HK:3328", "HK:3968", "HK:0998", "HK:6030", "HK:3908", "HK:6837", "HK:2611", "HK:6881", "HK:1776",
              "HK:6066", "HK:3699", "HK:1428", "HK:0665"}
# US banks and brokers whose staff are quoted on markets all day: "JPMorgan's Michele Says" is not news about JPMorgan
BROKERS_US = {"US:JPM", "US:GS", "US:MS", "US:C", "US:BAC", "US:WFC", "US:SCHW", "US:BLK", "US:UBS"}
COMPANY_NEWS = re.compile(r"['’]s\s+(?:Earnings|Profits?|Revenue|Results|Shares|Stock|Q[1-4]|Quarter(?:ly)?|Dividend|Buyback|"
                          r"CEO|CFO|Board|Deal|Merger|Acquisition|Bid|Fine|Settlement|Lawsuit|Probe|Outlook|Guidance|"
                          r"Margins?|Sales|Growth|Loans?|Deposits|Trading|Bonus(?:es)?|Layoffs|Jobs?|Staff|Headcount|"
                          r"Branch(?:es)?|Unit|Division|Business|Stake|Valuation)\b")
ZH_SPEECH = re.compile(r"\s*(?:研究|研報|報告|料|預料|預期|預計|指|認為|表示|稱|唱好|唱淡|看好|看淡|睇好|睇淡|給予|評級|維持|"
                       r"上調|下調|調高|調低|首予|發表|策略師|分析師|經濟師|環球|首席)")
ZH_ROLE = re.compile(r"[^\s,;:|()。、]{0,14}?(?:主席|行政總裁|總裁|董事|總經理|經理|總監|主管|策略師|分析師|經濟師|研究部|首席|"
                     r"負責人|合夥人|創辦人|發言人)")


def norm(text: str) -> str:
    """Full-width letters, digits and punctuation to plain ones (ＡＢＣ１２３，？｜ → ABC123,?|), as in HKEX names."""
    return unicodedata.normalize("NFKC", text or "")


def _clean_zh(name: str, etf: bool = False) -> list[str]:
    """Chinese aliases from an HKEX short name: 騰訊控股 → 騰訊控股, 騰訊; 小米集團－Ｗ → 小米集團, 小米."""
    n = re.sub(r"\s+", "", ZH_SUFFIX.sub("", norm(name).strip()))
    if not HAS_CJK.search(n) or (etf and (len(n) < 4 or re.match(r"[A-Z]{1,3}二", n))):
        return []                    # leveraged and inverse products (XL二…) are never named that way in a video
    out = {n} if (len(n) >= 3 or n not in ZH_COMMON) and len(n) >= 2 else set()
    if not etf:
        for g in ZH_GENERIC:
            if n.endswith(g) and len(n) - len(g) >= 2:
                short = n[: -len(g)]
                if short not in ZH_COMMON:
                    out.add(short)
                break
    return sorted(out)


def _clean_name(name: str) -> list[str]:
    s = re.sub(r"\(.*?\)", " ", str(name))
    s = s.replace("&", " and ").replace("-W", " ").replace("-SW", " ")
    toks = [t for t in re.split(r"[^A-Za-z0-9'.]+", s) if t]
    toks = [t.strip(".'").lower() for t in toks]
    while toks and toks[-1] in LEGAL:
        toks.pop()
    return [t for t in toks if t]


def build_aliases(securities: list[dict]) -> dict:
    """securities: [{'id', 'symbol', 'name', 'market', 'is_etf', 'name_zh'}]. Returns matchers for find_mentions."""
    ids = {s["id"] for s in securities}
    multi, single, tick_us, tick_hk, etf = [], [], {}, {}, set()
    zh_owner: dict[str, set] = {}                       # Chinese alias -> securities it could mean
    brokers = set(ZH_BROKERS) | BROKERS_US
    for s in securities:
        sid, sym = s["id"], str(s["symbol"])
        if s["market"] == "US":
            tick_us[sym.upper()] = sid
            if s.get("is_etf"):
                etf.add(sym.upper())
        else:
            tick_hk[sym.zfill(4)] = sid
        if s.get("name_zh"):
            for z in _clean_zh(s["name_zh"], etf=bool(s.get("is_etf"))):
                zh_owner.setdefault(z, set()).add(sid)
            if re.search(r"證券|証券|銀行", norm(s["name_zh"])):
                brokers.add(sid)
        toks = _clean_name(s.get("name") or "")
        if s.get("is_etf") or not toks:
            continue
        if len(toks) >= 2 and len(" ".join(toks)) >= 8:
            multi.append((toks, sid))
        elif (s["market"] == "US" and len(toks) == 1 and len(toks[0]) >= 5 and toks[0] not in COMMON
              and not toks[0].isdigit()):
            single.append((toks[0], sid))
    zh_pats = {}                                         # Chinese alias (plain or regex) -> security
    for z, owners in zh_owner.items():
        if len(owners) == 1:                             # a name shared by two securities says nothing
            zh_pats[re.escape(z)] = next(iter(owners))
    for sid, names in list(MANUAL.items()) + list(ZH_NAMES.items()):
        if sid not in ids:
            continue
        for n in names:
            if HAS_CJK.search(n):
                n = norm(n)
                zh_pats[n if "(?" in n else re.escape(n)] = sid   # an explicit name wins over a derived one
            elif " " in n:
                multi.append((n.replace("&", " and ").lower().split(), sid))
            else:
                single.append((n, sid))
    pats = []
    for z, sid in zh_pats.items():                       # Chinese: no spaces between words, so a plain search
        body = re.sub(r"\(\?<?[!=].*?\)", "", z).replace("\\", "")
        pats.append((re.compile(z), sid, len(body) * 3))
    for toks, sid in multi:
        body = r"[\s\-]+".join(r"(?:and|&)" if t == "and" else re.escape(t) for t in toks)
        pats.append((re.compile(r"(?<![\w$])" + body + r"(?![\w])", re.I), sid, len(" ".join(toks))))
    for w, sid in single:
        forms = {w.upper()} if w.isupper() else {w if w[0].isupper() else w.capitalize(), w.upper()}
        if w.lower() in MANUAL_CASED:
            forms = {MANUAL_CASED[w.lower()], MANUAL_CASED[w.lower()].upper()}
        pats.append((re.compile(r"(?<![\w$])(?:" + "|".join(re.escape(f) for f in sorted(forms)) + r")(?![\w])"), sid, len(w)))
    return {"patterns": pats, "us": tick_us, "hk": tick_hk, "etf": etf, "brokers": brokers}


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
    (re.compile(r"\(\s*(0\d{4})(?:\.HK)?\s*\)"), "hk"),
    (re.compile(r"\bUS\.([A-Z]{1,5})\b"), "us"),             # broker-app style: US.PANW, HK.00700
    (re.compile(r"\bHK\.(\d{4,5})\b"), "hk"),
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
                sid = al["hk"].get(str(int(t)).zfill(4))        # 00019, 0019 and 19 are the same code
            if sid:
                hits.append((m.start(), m.end(), sid, 100))
    # in Chinese text a ticker stands out on its own: "CRWD、PANW與NET誰最具備…"
    if HAS_CJK.search(sentence):
        for m in re.finditer(r"(?<![A-Za-z0-9$&])([A-Z]{2,5})(?![A-Za-z0-9&])", sentence):
            t = m.group(1)
            near = sentence[max(0, m.start() - 1):m.start()] + sentence[m.end():m.end() + 1]
            if t in al["us"] and t not in STOP_UPPER and re.search(f"[{CJK}、]", near):
                hits.append((m.start(), m.end(), al["us"][t], 60))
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
    """'Microsoft's Amy Hood on ...', '騰訊總裁劉熾平表示…': an executive speaking; what follows is their topic, not a
    call on the stock."""
    if HAS_CJK.search(sentence[end:end + 2]) and ZH_ROLE.match(sentence[end:end + 24]):
        return True
    return bool(re.match(r"\s*['’]s?\s+[A-Z][a-z]+(?:[\s-][A-Z][\w'’-]+)+", sentence[end:end + 60]))


# a guest credit: 'Headline — Liz Ann Sonders, Charles Schwab', 'with Jan Hatzius (Goldman Sachs)'
GUEST = re.compile(r"(?:[—–|•:]\s*|\s-\s+|\b(?i:with|featuring|guests?|joined by|speaks? (?:to|with)|talks? (?:to|with)|"
                   r"interviews?)\s+)((?:[A-Z][a-z'’\-]+\.?\s+){1,3}[A-Z][a-z'’\-]+)\s*[,(]\s*$")


def is_affiliation(sentence: str, start: int, spans: list[tuple[int, int]] = (), sid: str | None = None,
                   end: int | None = None, brokers: set[str] = frozenset()) -> bool:
    """'co-head of M&A at JPMorgan', 'chief strategist at Goldman Sachs', '— Veronica Clark, Citi Research': the
    company is a guest's employer. `spans` are the other securities named in the sentence: 'Wells Fargo, Citigroup'
    is a list of companies, not a person and their employer. In Chinese, a bank or broker followed by 'says',
    'expects', 'research' or a job title (匯豐料…, 光大證券國際策略師…) is its research or its staff."""
    if sid in brokers and end is not None and HAS_CJK.search(sentence) and ZH_SPEECH.match(sentence[end:end + 16]):
        return True
    if sid in brokers and end is not None and re.match(r"['’]s\s+[A-Z][a-z]+", sentence[end:end + 30]) \
            and not COMPANY_NEWS.match(sentence[end:end + 40]):
        return True                  # "JPMorgan's Michele Says…": a strategist on markets, not the bank's own news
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
# Chinese (Cantonese as used by Hong Kong financial media). 上調…目標價 also covers "上調騰訊目標價".
POS_ZH = ["推介", "首選", "心水", "買入", "吸納", "低吸", "增持", "看好", "唱好", "睇好", "跑贏", "值博", "估值吸引", "撈底",
          "加倉", "上調.{0,8}目標價", "調高.{0,8}目標價", "目標價.{0,2}上調", "看高", "可關注", "值得關注", "可留意", "可吼",
          "上車", "上升空間", "重估空間", "跑出", "可?續持", "看升", "上望", "首望", "料可達", "可追", "可吸", "可買", "可博"]
NEG_ZH = ["沽出", "減持", "看淡", "唱淡", "睇淡", "跑輸", "避開", "高估", "下調.{0,8}目標價", "調低.{0,8}目標價",
          "目標價.{0,2}下調", "止蝕", "減磅", "看低", "小心", "慎防", "沽貨", "走貨", "降級", "下望", "看跌",
          "不宜(?:沾|追|買|吸|入|博|持)", "有機會(?:落|跌|下試)"]
# a negation just before the advice word flips it (唔好買入, 不看好); 不妨/未來/非常 etc. are not negations
ZH_NEGATION = re.compile(r"唔|未(?!來)|無(?!論|疑)|冇|沒|非(?!常)|勿|別(?!具)|莫|不(?!妨|錯|斷|少|過|僅|但|同)")
ZH_HEDGE = re.compile(r"點睇|點部署|點揀|點買|點走|邊隻|邊個|會否|能否|可否|是否|係咪|好唔好|值唔值|吼唔吼|買唔買|揸唔揸|"
                      r"走唔走|有冇|有無|何時|定係|還是|抑或|誰")
NEGATION = re.compile(r"\b(?:not|no longer|never|stop|don'?t|doesn'?t|isn'?t|aren'?t|won'?t|wasn'?t|no)\b(?:\s+\w+){0,2}\s*$", re.I)
POS_RE = [re.compile(p, re.I) for p in POS]
NEG_RE = [re.compile(p, re.I) for p in NEG]
# News headlines use "buy", "sell", "sold", "cheap", "opportunity" for deals and price moves ("Microsoft to buy...",
# "stocks sold off"), so for newsrooms only the language of analyst calls counts.
# an upgrade or downgrade of a forecast, guidance or outlook ("upgrades its full-year revenue forecast", "China's
# growth forecast", "2027 GDP forecast") is not a call on the shares; "upgrades Nvidia, citing strong guidance" is
NOT_A_STOCK_CALL = (r"(?!\s+(?:its|their|the|his|her|this|next|full[- ]year|annual|fy\d*|20\d\d|q[1-4]|"
                    r"(?:[\w&.-]+\s+)?[\w&.-]+['’]s)\b(?:\s+[\w-]+){0,3}?\s+(?:forecasts?|guidance|outlook|estimates?|"
                    r"growth|credit|gdp|economy|economic)\b)")
# nor is a credit-rating action (Moody's, Fitch, S&P Global Ratings): those rate the bonds, not the shares
CREDIT_CONTEXT = re.compile(r"\b(?:moody['’]?s|fitch|s&p global ratings|credit rating|credit outlook|bond rating|"
                            r"sovereign rating|rating agency)\b", re.I)
# outperform / underperform count only as a rating ("upgraded to outperform", "an outperform rating"), not as
# a market report ("tech stocks outperform as yields fall")
RATING_LEAD = r"\b(?:to|at|an|rated|rates|reiterat\w*|maintain\w*|keep\w*|with an?|from) "
STRICT_POS = [r"\bupgrade[sd]?\b" + NOT_A_STOCK_CALL, RATING_LEAD + r"outperform\b(?! the)", r"\boutperform rating\b",
              r"\boverweight\b", r"\bstrong buy\b", r"\bbuy rating\b",
              r"\brated? (?:it |the stock |shares )?(?:a )?buy\b", r"\bto buy\b(?= (?:from|at|rating))", r"\btop (?:stock )?picks?\b",
              r"\bundervalued\b", r"\binitiat(?:e|es|ed|ing) (?:coverage )?(?:\w+ )?(?:with|at) (?:a |an )?(?:buy|overweight|outperform)\b",
              r"\brais(?:e|es|ed|ing) (?:its |the |their )?(?:\w+ )?(?:fair value|price target)\b", r"\bprice target (?:raised|lifted|increased|hiked)\b"]
STRICT_NEG = [r"\bdowngrade[sd]?\b" + NOT_A_STOCK_CALL, RATING_LEAD + r"underperform\b(?! the)", r"\bunderperform rating\b",
              r"\bunderweight\b", r"\bsell rating\b", r"\bstrong sell\b",
              r"\brated? (?:it |the stock |shares )?(?:a )?sell\b", r"\bto sell\b(?= (?:from|at|rating))", r"\bovervalued\b",
              r"\binitiat(?:e|es|ed|ing) (?:coverage )?(?:\w+ )?(?:with|at) (?:a |an )?(?:sell|underweight|underperform)\b",
              r"\bcut[s]? (?:its |the |their )?(?:\w+ )?(?:fair value|price target)\b", r"\b(?:slash|lower)(?:s|ed|es)? (?:its |the |their )?(?:\w+ )?price target\b",
              r"\bprice target (?:cut|lowered|slashed|reduced)\b"]
STRICT_POS_RE = [re.compile(p, re.I) for p in STRICT_POS]
STRICT_NEG_RE = [re.compile(p, re.I) for p in STRICT_NEG]
UP_DOWN_RE = (STRICT_POS_RE[0], STRICT_NEG_RE[0])          # "upgrades" / "downgrades"


def _strict_skip(s: str) -> tuple:
    return UP_DOWN_RE if CREDIT_CONTEXT.search(s) else ()


def recheck_news_calls(arch: pd.DataFrame) -> pd.DataFrame:
    """Archived news mentions that are no longer in the feed keep the tone they were given. When the strict rules
    change, a call whose stored call words no longer count (and that no stated value decided) becomes
    "mentioned, no call", so the page never shows a call that tonight's rules would not make."""
    if not len(arch) or "kind" not in arch.columns or "words" not in arch.columns:
        return arch
    rx = STRICT_POS_RE + STRICT_NEG_RE
    arch = arch.copy()
    up = pd.to_numeric(arch["upside"], errors="coerce") if "upside" in arch.columns else pd.Series(np.nan, index=arch.index)
    for i in arch.index[(arch["kind"] == "news") & arch["tone"].isin(["positive", "negative", "mixed"])]:
        if np.isfinite(up[i]) and abs(up[i]) >= 0.10:
            continue                                   # decided by a stated value, not by words
        words = [w for w in str(arch.at[i, "words"] or "").split("|") if w and w != "nan"]
        ev = arch.at[i, "evidence"] if "evidence" in arch.columns and isinstance(arch.at[i, "evidence"], str) else ""
        skip = _strict_skip(norm(ev))
        keep = [w for w in words if any(r.search(w) for r in rx if r not in skip)]
        if not keep:
            arch.at[i, "tone"], arch.at[i, "words"] = "neutral", ""
        elif len(keep) < len(words):
            arch.at[i, "words"] = "|".join(keep)
    return arch


def call_words(sentence: str, strict: bool = False) -> list[str]:
    """The exact words that made a sentence sound positive or negative (shown in bold in the quote)."""
    s = norm(sentence)
    rxs = (STRICT_POS_RE + STRICT_NEG_RE) if strict else (POS_RE + NEG_RE + POS_ZH_RE + NEG_ZH_RE)
    skip = _strict_skip(s) if strict else ()
    found = []
    for rx in rxs:
        if rx in skip:
            continue
        for m in rx.finditer(s):
            w = m.group(0).strip()
            if w and w not in found:
                found.append(w)
    return found[:4]
POS_ZH_RE = [re.compile(p) for p in POS_ZH]
NEG_ZH_RE = [re.compile(p) for p in NEG_ZH]
VALUE_BEFORE = re.compile(r"(?:US)?\$\s?([\d,]+(?:\.\d+)?)\s*(trillion|billion|million|tn|bn|t|b|m)?\s+(?:per[\s-]share\s+)?"
                          r"(?:fair[\s-]value|price target|target price|valuation)\b", re.I)
VALUE_RE = re.compile(r"(?:\bworth|\bfair value(?: estimate)?(?: of| is| at| to)?|\bvalued?\b (?:it |the stock |the company |"
                      r"them |the shares )?at|\bprice target(?: of| to)?|\btarget price(?: of)?)\s*(?:is\s*|of\s*)?(?:US)?\$\s?"
                      r"([\d,]+(?:\.\d+)?)\s*(trillion|billion|million|tn|bn|t|b|m)?\b", re.I)
SCALE = {"trillion": 1e12, "tn": 1e12, "t": 1e12, "billion": 1e9, "bn": 1e9, "b": 1e9, "million": 1e6, "m": 1e6}


HEDGE = re.compile(r"\b(?:find out (?:if|whether)|whether|wonder(?:s|ing)? (?:if|whether)|should you|is it time|"
                   r"is now the time|ask(?:s|ed)? (?:if|whether))\b", re.I)
CLAUSE = re.compile(r"\s*(?:[,;:()\[\]—–|、。【】「」『』]|\s-\s|\bbut\b|\bwhile\b|\bwhereas\b|\balthough\b|\bthough\b|"
                    r"但(?:係|是)?|不過|然而|惟|與|及)\s*", re.I)


def clause_at(sentence: str, start: int, end: int) -> str:
    """The part of the sentence around a mention, between punctuation or 'but/while/although'. A question mark at
    the end of the sentence is kept, so questions stay questions."""
    cuts = [0] + [m.end() for m in CLAUSE.finditer(sentence) if m.end() <= start] 
    stops = [m.start() for m in CLAUSE.finditer(sentence) if m.start() >= end] + [len(sentence)]
    part = sentence[max(cuts):min(stops)].strip()
    return part + ("?" if sentence.rstrip().endswith("?") and not part.endswith("?") else "")


def tone(sentence: str, strict: bool = False) -> str:
    """positive / negative / mixed / question / neutral, from advice words in one sentence (or clause).
    strict: newsroom headlines, where only analyst-call language counts."""
    s = re.sub(r"#\w+", " ", norm(sentence)).strip()    # hashtags such as '#shorts' are not advice
    if "?" in s or HEDGE.search(s) or ZH_HEDGE.search(s):
        return "question"
    pos = neg = 0
    pos_re, neg_re = (STRICT_POS_RE, STRICT_NEG_RE) if strict else (POS_RE, NEG_RE)
    skip = _strict_skip(s) if strict else ()
    for rx, sign in [(r, 1) for r in pos_re] + [(r, -1) for r in neg_re]:
        if rx in skip:
            continue
        for m in rx.finditer(s):
            flip = NEGATION.search(s[:m.start()]) is not None
            if (sign > 0) != flip:
                pos += 1
            else:
                neg += 1
    for rx, sign in ([] if strict else [(r, 1) for r in POS_ZH_RE] + [(r, -1) for r in NEG_ZH_RE]):
        for m in rx.finditer(s):
            flip = ZH_NEGATION.search(s[max(0, m.start() - 2):m.start()]) is not None
            if (sign > 0) != flip:
                pos += 1
            else:
                neg += 1
    if pos and neg:
        return "mixed"
    return "positive" if pos else "negative" if neg else "neutral"


ZH_VALUE = re.compile(r"(?:目標價?|首望|上望|料可達|可達|睇|望)\s*(?:HK)?\$?\s*(\d+(?:\.\d+)?)\s*(?:港?元|蚊)")


def _upside_now(x, inf: dict) -> dict:
    """The expert's stated value against tonight's price (or market value for a whole-company figure). Rows archived
    before the stated value was kept only know the gap on the night they were read: say so instead of 'today'."""
    stated = getattr(x, "stated", None)
    if stated is not None and not pd.isna(stated):
        whole = getattr(x, "whole", False)
        ref = inf.get("market_cap") if (whole is True or str(whole).lower() == "true") else inf.get("price")
        if ref and ref > 0:
            return {"upside": float(stated) / ref - 1, "upside_basis": "today", "stated": float(stated)}
    up = getattr(x, "upside", None)
    return {"upside": None if up is None or pd.isna(up) else float(up), "upside_basis": "then"}


def stated_value_zh(sentence: str) -> float | None:
    """A target price in Hong Kong dollars: '首望40元', '料可達115元左右', '目標價450元'."""
    m = ZH_VALUE.search(norm(sentence))
    return float(m.group(1)) if m else None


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


ZH_PROMO = re.compile(r"訂閱|讚好|按Like|立即|優惠|►|追蹤我們|節目重溫|更多精彩|一按即睇|免責聲明|特約|贊助|開戶|─{3,}")
HEAD = re.compile(r"^\s*【\s*([^】]{1,8}?)\s*】")                      # etnet-style section headings: 【嘉賓】, 【內容簡介】
GUEST_HEAD = re.compile(r"嘉賓|主持|主講|講者|關鍵詞|標籤")
SPONSORED = re.compile(r"特約|贊助|sponsored by|paid (?:promotion|partnership)|#ad\b", re.I)
# a guest from a fund house: what they say about ETFs is their own products' marketing
FUND_HOUSE = re.compile(r"基金|資產管理|資管|東英|Global\s*X|iShares|安碩|ETF|Asset Management|Investments?\b|Funds?\b", re.I)
SPLIT = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9\"'“])|(?<=[。])|(?<=[!?])(?=[" + CJK + r"「『【])")


def guest_lines(description: str) -> str:
    """The guests listed under an 【嘉賓】 heading (name, firm and job title)."""
    out, on = [], False
    for line in norm(description).splitlines():
        head = HEAD.match(line)
        if head:
            on = bool(re.match(r"嘉賓|主講|講者", head.group(1)))
            line = line[head.end():]
        if on and line.strip():
            out.append(line.strip())
    return " ".join(out)


def sentences(title: str, description: str) -> list[tuple[str, bool]]:
    """(sentence, is_title). Promotional, link and guest-list lines are dropped; chapter timestamps are stripped."""
    out = [(norm(title).strip(), True)]
    skip = False
    for line in norm(description).splitlines():
        head = HEAD.match(line)
        if head:                      # guests and keywords name firms and people, not calls
            skip = bool(GUEST_HEAD.match(head.group(1)))
            line = line[head.end():]
        if skip:
            continue
        line = re.sub(r"^\s*\d{1,2}:\d{2}(?::\d{2})?\s*[-–—:]?\s*", "", line)
        line = re.sub(r"https?://\S+|www\.\S+", " ", line).strip()   # keep the words around a link
        if not line or PROMO.search(line) or ZH_PROMO.search(line):
            continue
        for s in SPLIT.split(line):
            s = s.strip()
            if len(s) >= (6 if HAS_CJK.search(s) else 12):
                out.append((s, False))
    return out


EVIDENCE_CHARS = 240      # the quote length of mentions archived before December 2026
QUOTE_CHARS = 400         # quotes now keep the whole sentence, word for word, up to this length


def _window(s: str, a: int, b: int, size: int = EVIDENCE_CHARS) -> str:
    """At most `size` characters of the sentence around the mention at [a, b), so the quote always contains it."""
    if len(s) <= size:
        return s
    lo = max(0, min(a - (size - (b - a)) // 2, len(s) - size))
    hi = lo + size
    return ("…" if lo else "") + s[lo:hi].strip() + ("…" if hi < len(s) else "")


def analyse_video(v: dict, al: dict, self_ids: set[str], prices: dict, strict: bool = False) -> dict:
    """Mentions in one video: {id: {tone, evidence, in_title, value}}. Sponsored videos are skipped, and so are ETFs
    when a guest comes from a fund house (they would be talking about their own products)."""
    if SPONSORED.search(norm(v["title"])):
        return {}
    fund_guest = bool(FUND_HOUSE.search(guest_lines(v.get("description", ""))))
    found: dict[str, dict] = {}
    for s, is_title in sentences(v["title"], v.get("description", "")):
        named = find_mentions(s, al)
        spans = [(a, b) for _, a, b in named]
        ms = [(sid, a, b) for sid, a, b in named if sid not in self_ids
              and not is_affiliation(s, a, spans, sid, b, al.get("brokers", set()))
              and not is_figure_of_speech(s, a, b)
              and not (fund_guest and (prices.get(sid) or {}).get("is_etf"))]
        if not ms:
            continue
        ids_here = {sid for sid, _, _ in ms}
        val = stated_value(s) if len(ids_here) == 1 else None
        zval = stated_value_zh(s) if len(ids_here) == 1 and val is None and HAS_CJK.search(s) else None
        tone_of, span_of = {}, {}
        for sid, a, b in ms:  # the tone around each mention, not of the whole sentence
            span_of.setdefault(sid, (a, b))
            code = re.match(r"\s*\([^()]{1,15}\)", s[b:])  # 'Palo Alto Networks(US.PANW)待430美元以下買入'
            t = "neutral" if person_of(s, a, b) else tone(clause_at(s, a, b + (code.end() if code else 0)), strict)
            if tone_of.get(sid) in (None, "neutral", "question"):
                tone_of[sid] = t
        for sid in ids_here:
            t = tone_of[sid]
            rec = found.setdefault(sid, {"tones": [], "evidence": None, "in_title": False, "value": None})
            rec["tones"].append((t, is_title))
            if is_title:
                rec["in_title"] = True
            if (val or zval) and rec["value"] is None:
                p = prices.get(sid) or {}
                if val:
                    stated, whole = val
                    ref = p.get("market_cap") if whole else (p.get("price") if p.get("market") == "US" else None)
                else:                         # a Chinese target price is Hong Kong dollars per share
                    stated, whole = zval, False
                    ref = p.get("price") if p.get("market") == "HK" and p.get("currency") in ("HKD", None) else None
                if ref and ref > 0:
                    rec["value"] = {"stated": stated, "whole_company": whole, "upside": stated / ref - 1}
                    rec["evidence"], rec["_ev_tone"] = _window(s, *span_of[sid], QUOTE_CHARS), "value"   # the sentence with the value
                    rec["words"] = call_words(s, strict)
            if rec.get("_ev_tone") != "value" and (rec["evidence"] is None or (
                    t in ("positive", "negative") and rec.get("_ev_tone") not in ("positive", "negative"))):
                rec["evidence"] = _window(s, *span_of[sid], QUOTE_CHARS)
                rec["_ev_tone"] = t
                rec["words"] = call_words(s, strict) if t in ("positive", "negative", "mixed") else []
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
        out[sid] = {"tone": final, "evidence": rec["evidence"], "in_title": rec["in_title"], "value": rec["value"],
                    "words": rec.get("words") or []}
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
        kind = getattr(r, "kind", "video")
        rec = {"channel": r.channel, "tone": r.tone, "kind": "news" if kind == "news" else "video"}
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
    groups = list(df.groupby(["channel", "tone"])) + [(("All channels", tn), g) for tn, g in df.groupby("tone")]
    for (kd, tn), g in df.groupby(["kind", "tone"]):
        groups.append(((("All YouTube channels" if kd == "video" else "All newsrooms"), tn), g))
    for (ch, tn), g in groups:
        e = {}
        for k in HORIZONS:
            if k in g and g[k].notna().any():
                x = g[k].dropna()
                hit = (x > 0).mean() if tn == "positive" else (x < 0).mean()
                e[k] = {"n": int(len(x)), "mean_excess": float(x.mean()), "median_excess": float(x.median()), "hit_rate": float(hit)}
        if e:
            out.setdefault(ch, {})[tn] = e
    return out


# ---------------------------------------------------------------------------------------------- what they talk about
# The reasons professionals give when they discuss a stock, as fixed word lists (English and Chinese). Counted on the
# exact words archived around each mention (the headline or video title and the quote), so the tally shows what the
# YouTube channels and newsrooms actually bring up, not what we think they should.
FACTORS = [
    ("results", "Results, earnings & guidance",
     [r"\bearnings\b", r"\bresults?\b", r"\beps\b", r"\bguidance\b", r"\bforecasts?\b", r"\bbeats?\b",
      r"\bmiss(?:es|ed)?\b", r"\bquarterly\b", r"\b(?:first|second|third|fourth|latest|last|this) quarter\b", r"\bq[1-4]\b",
      r"\bprofit warning\b"],
     [r"業績", r"盈利", r"財報", r"季績", r"盈警", r"指引"]),
    ("growth", "Growth & demand",
     [r"\bgrowth\b", r"\bgrow(?:s|ing|n)?\b", r"\brevenues?\b", r"\bsales\b", r"\bdemand\b", r"\bexpansion\b",
      r"\borders?\b", r"\bbacklog\b", r"\bsubscribers?\b", r"\busers\b"],
     [r"增長", r"收入", r"營收", r"需求", r"訂單", r"增速"]),
    ("valuation", "Valuation & price targets",
     [r"\bvaluations?\b", r"\bp/?e\b", r"\bprice[- ]to[- ]earnings\b", r"\bmultiples?\b", r"\bcheap\b", r"\bexpensive\b",
      r"\bovervalued\b", r"\bundervalued\b", r"\bfair value\b", r"\bprice targets?\b", r"\btarget price\b",
      r"\bworth (?:about |around |at least )?(?:us)?\$\s?\d", r"\bworth (?:buying|owning)\b", r"\bbargain\b", r"\bpriced in\b"],
     [r"估值", r"市盈率", r"目標價", r"便宜", r"抵買", r"高估", r"低估", r"值博", r"首望", r"上望"]),
    ("profitability", "Profit margins & cash flow",
     [r"\bmargins?\b", r"\bprofitab\w*\b", r"\bprofits?\b", r"\breturn on (?:equity|capital|invested capital)\b",
      r"\broe\b", r"\broic\b", r"\bfree cash flow\b", r"\bcash flows?\b", r"\bcost[- ]cutting\b"],
     [r"毛利", r"利潤", r"現金流", r"回報率"]),
    ("theme", "Big themes (AI, chips, EVs, crypto…)",
     [r"\bai\b", r"\bartificial intelligence\b", r"\bchips?\b", r"\bchipmakers?\b", r"\bsemiconductors?\b",
      r"\bdata cent(?:er|re)s?\b", r"\bcloud\b", r"\bevs?\b", r"\belectric vehicles?\b", r"\brobot\w*\b",
      r"\bquantum\b", r"\bcrypto\w*\b", r"\bbitcoin\b", r"\bnuclear\b", r"\bdrones?\b"],
     [r"人工智能", r"晶片", r"芯片", r"半導體", r"數據中心", r"電動車", r"機械人", r"機器人", r"新能源", r"加密"]),
    ("macro", "Economy, interest rates & policy",
     [r"\bfed\b", r"\bfederal reserve\b", r"\binterest rates?\b", r"\brate (?:cuts?|hikes?)\b", r"\binflation\b", r"\bcpi\b",
      r"\brecession\b", r"\beconomy\b", r"\beconomic\b", r"\bbond yields?\b", r"\btreasur(?:y|ies)\b", r"\btariffs?\b",
      r"\btrade war\b", r"\bjobs report\b", r"\bpayrolls?\b", r"\bstimulus\b", r"\bgdp\b", r"\bpolicy\b"],
     [r"減息", r"加息", r"利率", r"通脹", r"經濟", r"關稅", r"聯儲局", r"刺激", r"政策", r"人行"]),
    ("competition", "Competition & moat",
     [r"\bcompetition\b", r"\bcompetitors?\b", r"\bcompetitive\b", r"\brivals?\b", r"\bmoat\b", r"\bmarket share\b",
      r"\bpricing power\b", r"\bdominan\w+\b", r"\bdisrupt\w*\b"],
     [r"競爭", r"對手", r"護城河", r"市佔", r"龍頭"]),
    ("management", "Management & strategy",
     [r"\bceo\b", r"\bcfo\b", r"\bmanagement\b", r"\bstrategy\b", r"\bleadership\b", r"\bfounder\b", r"\bchief executive\b"],
     [r"管理層", r"策略", r"總裁", r"主席", r"創辦人"]),
    ("capital_return", "Dividends & buybacks",
     [r"\bdividends?\b", r"\bbuybacks?\b", r"\bshare repurchases?\b", r"\bpayouts?\b", r"\bdividend yield\b"],
     [r"派息", r"股息", r"回購", r"息率", r"高息"]),
    ("balance_sheet", "Debt & balance sheet",
     [r"\bdebt\b", r"\bbalance sheet\b", r"\bbankrupt\w*\b", r"\bcash pile\b", r"\bliquidity\b",
      r"\bborrowing\b", r"\bdefault(?:s|ed)?\b(?! (?:setting|option))"],
     [r"負債", r"債務", r"槓桿", r"破產", r"借貸"]),
    ("price_action", "Price moves & charts",
     [r"\brall(?:y|ies|ied)\b", r"\bsurg\w+\b", r"\bjump\w*\b", r"\bplung\w+\b", r"\btumbl\w+\b", r"\bslump\w*\b",
      r"\bsell-?off\b", r"\brecord highs?\b", r"\ball-time highs?\b", r"\bmomentum\b", r"\btechnical\w*\b", r"\bcharts?\b",
      r"\bsoar\w*\b", r"\bslid(?:e|es)?\b", r"\bshares (?:rose|fell|gained|dropped|climbed|sank)\b", r"\bstocks? (?:rose|fell|gained|dropped)\b"],
     [r"創新高", r"技術分析", r"技術走勢", r"阻力位", r"支持位", r"急升", r"急跌", r"大升", r"大跌", r"反彈", r"破頂"]),
    ("analyst_calls", "Analyst ratings & targets",
     [r"\bupgrade\w*\b", r"\bdowngrade\w*\b", r"\boverweight\b", r"\bunderweight\b", r"\boutperform\b", r"\bunderperform\b",
      r"\banalysts?\b", r"\bratings?\b", r"\bbuy rating\b", r"\bsell rating\b"],
     [r"評級", r"大行", r"增持", r"減持", r"跑贏", r"跑輸"]),
    ("risk", "Risks, regulation & lawsuits",
     [r"\brisks?\b", r"\bregulat\w+\b", r"\bantitrust\b", r"\blawsuits?\b", r"\bprobes?\b", r"\binvestigation\b", r"\bbans?\b",
      r"\bexport controls?\b", r"\bsanctions?\b", r"\bfined\b", r"\bscrutiny\b", r"\bgeopolitic\w*\b"],
     [r"風險", r"監管", r"調查", r"制裁", r"禁令", r"罰款"]),
    ("deals", "Deals, takeovers & listings",
     [r"\bacqui(?:re|res|red|ring|sition|sitions)\b", r"\bmergers?\b", r"\btakeovers?\b", r"\bdeal\b(?! with)", r"\bdeals\b",
      r"\bipos?\b", r"\blistings?\b", r"\bspin-?offs?\b", r"\bpartnerships?\b"],
     [r"收購", r"合併", r"上市", r"招股", r"入股", r"合作"]),
    ("sentiment", "Investor mood & bubbles",
     [r"\bsentiment\b", r"\bbubbles?\b", r"\bhype\b", r"\bfear\b", r"\bgreed\b", r"\bpanic\b", r"\bfomo\b", r"\beuphori\w+\b",
      r"\bpositioning\b", r"\bcrowded\b", r"\bjitters\b", r"\binvestor confidence\b"],
     [r"情緒", r"泡沫", r"恐慌", r"資金流", r"炒作", r"憧憬"]),
]
FACTOR_RES = [(k, lab, [re.compile(p, re.I) for p in en], [re.compile(p) for p in zh]) for k, lab, en, zh in FACTORS]
# the factors with the strongest research record vs the ones that mostly grab attention (see the "Think like a pro" page)
FACTOR_GROUPS = {"research": ("valuation", "profitability", "balance_sheet", "capital_return"),
                 "attention": ("theme", "management", "price_action", "sentiment", "deals")}


def factors_in(text: str) -> dict:
    """{factor key: [the words that matched, as written]} for one piece of text."""
    t = norm(text or "")
    found = {}
    for k, _, en, zh in FACTOR_RES:
        words = []
        for rx in en + zh:
            for m in rx.finditer(t):
                w = m.group(0)
                if w and w not in words:
                    words.append(w)
        if words:
            found[k] = words[:4]
    return found


def _text_of(r) -> str:
    return " ".join(x for x in (getattr(r, "title", None), getattr(r, "evidence", None)) if isinstance(x, str))


def factor_tally(arch: pd.DataFrame, since: str | None = None, examples: int = 3) -> dict:
    """How often each factor came up: in how many videos/articles (each counted once) and for how many securities,
    with the latest exact quotes as examples (one per source)."""
    if not len(arch):
        return {"n_items": 0, "factors": []}
    a = arch if since is None else arch[arch["published"] >= since]
    if not len(a):
        return {"n_items": 0, "factors": []}
    a = a.sort_values("published", ascending=False)
    items, secs, ex = {}, {}, {}
    for r in a.itertuples(index=False):
        f = factors_in(_text_of(r))
        for k, words in f.items():
            items.setdefault(k, set()).add(r.video_id)
            secs.setdefault(k, set()).add(r.id)
            lst = ex.setdefault(k, [])
            if len(lst) < examples and all(e["channel"] != r.channel for e in lst):
                kind = "news" if getattr(r, "kind", "video") == "news" else "video"
                lst.append({"channel": r.channel, "kind": kind, "video_id": r.video_id, "url": getattr(r, "url", None),
                            "title": r.title if isinstance(r.title, str) else "", "published": r.published,
                            "quote": r.evidence if isinstance(r.evidence, str) else "", "words": words, "id": r.id})
    n_items = int(a["video_id"].nunique())
    labels = {k: lab for k, lab, _, _ in FACTORS}
    # each video or article counted once per group (topics overlap, so shares can't simply be added up)
    groups = {g: len(set().union(*[items.get(k, set()) for k in ks])) / n_items for g, ks in FACTOR_GROUPS.items()}
    rows = [{"key": k, "label": labels[k], "n_items": len(v), "share": len(v) / n_items, "n_securities": len(secs[k]),
             "examples": ex.get(k, [])} for k, v in items.items()]
    rows.sort(key=lambda x: (-x["n_items"], x["key"]))
    return {"n_items": n_items, "factors": rows, "groups": groups}


def security_factors(g: pd.DataFrame, top: int = 4) -> list[str]:
    """The factors most often brought up about one security (most frequent first)."""
    cnt = {}
    for r in g.itertuples(index=False):
        for k in factors_in(_text_of(r)):
            cnt[k] = cnt.get(k, 0) + 1
    order = [k for k, _, _, _ in FACTORS]
    return [k for k, _ in sorted(cnt.items(), key=lambda kv: (-kv[1], order.index(kv[0])))][:top]


# ---------------------------------------------------------------------------------------------- weighing the experts
PRIOR_CALLS = 20          # each source starts as if it had made 20 calls, half of them right (a Beta(10, 10) prior)


def source_accuracy(record: dict, channel: str, tone: str, horizon: str = "1m") -> tuple[float, int]:
    """Bayesian estimate of how often this source's calls of this kind turned out right (beta-binomial posterior mean
    with PRIOR_CALLS pseudo-calls at 50%), and how many of its calls have been checked."""
    e = (((record or {}).get(channel) or {}).get(tone) or {}).get(horizon) or {}
    n = int(e.get("n") or 0)
    hits = float(e.get("hit_rate") or 0.0) * n
    return (hits + PRIOR_CALLS / 2) / (n + PRIOR_CALLS), n


def consensus(calls: list[tuple[str, str]], record: dict, horizon: str = "1m") -> dict:
    """Combine sources' latest calls on one security into the chance it beats the market over the next month.
    Each call is evidence with likelihood ratio p / (1 - p), p = that source's measured accuracy on such calls
    (naive Bayes: sources independent, a 50% starting chance). Unproven sources (p = 50%) do not move it."""
    logit, used, proven = 0.0, [], 0
    for channel, tone in calls:
        if tone not in ("positive", "negative"):
            continue
        p, n = source_accuracy(record, channel, tone, horizon)
        w = math.log(p / (1 - p))
        logit += w if tone == "positive" else -w
        proven += n >= 10
        used.append({"channel": channel, "tone": tone, "accuracy": p, "checked": n, "weight": w})
    if not used:
        return {"n_calls": 0}
    return {"n_calls": len(used), "proven_sources": proven, "p_beat_market": 1 / (1 + math.exp(-logit)),
            "log_odds": logit, "calls": used, "horizon": horizon}


def add_consensus(out: dict) -> dict:
    """Attach each security's record-weighted consensus (after the track record is known)."""
    rec = out.get("track_record") or {}
    for v in (out.get("securities") or {}).values():
        latest = {}
        for x in v.get("videos", []):              # newest first within calls; one call per source
            if x.get("tone") in ("positive", "negative") and x["channel"] not in latest:
                latest[x["channel"]] = x["tone"]
        v["consensus"] = consensus(list(latest.items()), rec)
    return out


# ---------------------------------------------------------------------------------------------- nightly step
def still_named(row, al: dict, self_ids: set[str], known: set[str], seen: dict) -> bool:
    """Does an archived mention still pass tonight's rules? It is checked against its own stored quote and the video
    title, so improvements to the rules also clean up the record of videos that have left the feed."""
    if row.id in self_ids or (isinstance(row.title, str) and SPONSORED.search(norm(row.title))):
        return False
    if row.id not in known:
        return True                  # not in tonight's universe: keep its history untouched
    texts = [norm(t) for t in (row.evidence, row.title) if isinstance(t, str) and t]
    named_anywhere = False
    for text in texts:
        if text not in seen:
            named = find_mentions(text, al)
            spans = [(x, y) for _, x, y in named]
            seen[text] = ({sid for sid, _, _ in named},
                          {sid for sid, x, y in named
                           if not is_affiliation(text, x, spans, sid, y, al.get("brokers", set()))
                           and not is_figure_of_speech(text, x, y)})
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
    zh = HKX.chinese_names(http) if any(r["market"] == "HK" for r in results) else {}
    secs = [{"id": r["id"], "symbol": r["symbol"], "name": r["name"], "market": r["market"], "is_etf": r.get("is_etf"),
             "name_zh": zh.get(int(r["symbol"])) if r["market"] == "HK" and str(r["symbol"]).isdigit() else None}
            for r in results]
    al = build_aliases(secs)
    info = {r["id"]: {"symbol": r["symbol"], "name": r["name"], "market": r["market"], "price": r["price"],
                      "currency": r.get("currency"), "market_cap": r.get("market_cap"),
                      "rating": (r.get("scorecard") or {}).get("rating"), "score": (r.get("scorecard") or {}).get("score"),
                      "rating_growth": (r.get("scorecard_growth") or r.get("scorecard") or {}).get("rating"),
                      "score_growth": (r.get("scorecard_growth") or r.get("scorecard") or {}).get("score"),
                      "is_etf": bool(r.get("is_etf"))} for r in results}
    sym_to_id = {}
    for r in results:
        sym_to_id.setdefault(f"{r['market']}:{r['symbol']}", r["id"])
    channels, new_rows, fetched, self_by_channel = [], [], set(), {}

    def read(src: dict, vids: list[dict], kind: str, strict: bool) -> list[dict]:
        self_ids = {sym_to_id.get(t if ":" in t else f"US:{t}") for t in src.get("self", [])} - {None}
        self_by_channel[src["name"]] = self_ids
        items = []
        for v in vids:
            fetched.add(v["video_id"])
            ments = analyse_video(v, al, self_ids, info, strict)
            items.append({"video_id": v["video_id"], "title": v["title"], "url": v["url"], "published": v["published"][:10],
                          "views": v.get("views"),
                          "mentions": [{"id": sid, "s": info[sid]["symbol"], "tone": m["tone"]} for sid, m in ments.items()]})
            for sid, m in ments.items():
                new_rows.append({"video_id": v["video_id"], "channel": src["name"], "published": v["published"][:10],
                                 "id": sid, "tone": m["tone"], "in_title": m["in_title"],
                                 "upside": (m["value"] or {}).get("upside"), "stated": (m["value"] or {}).get("stated"),
                                 "whole": (m["value"] or {}).get("whole_company"), "title": v["title"][:200],
                                 "url": v["url"], "evidence": m["evidence"] or "", "kind": kind,
                                 "words": "|".join(m.get("words") or [])})
        return items

    fails = 0
    for ch in cfg.get("channels", []):
        vids = YT.fetch_channel(http, ch["id"]) if fails < 3 else []   # YouTube unreachable: don't keep trying
        fails = 0 if vids else fails + 1
        items = read(ch, vids, "video", strict=False)
        channels.append({k: ch.get(k) for k in ("name", "id", "kind", "focus", "who", "why")} |
                        {"url": f"https://www.youtube.com/channel/{ch['id']}", "ok": bool(vids), "source": "youtube",
                         "domains": ["youtube.com"],
                         "videos": [{k: x[k] for k in ("video_id", "title", "url", "published", "views", "mentions")} for x in items[:8]]})
    # newsrooms: headlines and their own summaries from public feeds, read with the stricter analyst-call rules
    try:
        ncfg = NEWS.load_feeds()
    except (OSError, ValueError):
        ncfg = {"feeds": []}
    news_cutoff = (today - timedelta(days=RECENT_DAYS)).isoformat()
    for fd in ncfg.get("feeds", []):
        vids = [v for v in NEWS.fetch_feed(http, fd) if v["published"] >= news_cutoff]
        items = read(fd, vids, "news", strict=True)
        channels.append({k: fd.get(k) for k in ("name", "kind", "focus", "who", "why", "domains")} |
                        {"id": None, "url": fd["home"], "ok": bool(vids), "source": "news",
                         "videos": [{k: x[k] for k in ("video_id", "title", "url", "published", "views", "mentions")}
                                    for x in [i for i in items if i["mentions"]][:8]]})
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
        old = recheck_news_calls(old)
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
                       "rating_growth": info[sid].get("rating_growth"), "score_growth": info[sid].get("score_growth"),
                       "n_videos": int(len(g)), "n_channels": int(g["channel"].nunique()),
                       "positive": int(tones.get("positive", 0)), "negative": int(tones.get("negative", 0)),
                       "other": int(sum(v for k, v in tones.items() if k not in ("positive", "negative"))),
                       "videos": [{"channel": x.channel, "title": x.title, "url": x.url, "published": x.published,
                                   "tone": x.tone, "evidence": x.evidence if isinstance(x.evidence, str) else "",
                                   "kind": "news" if getattr(x, "kind", "video") == "news" else "video",
                                   "words": [w for w in str(getattr(x, "words", "") or "").split("|") if w and w != "nan"],
                                   **_upside_now(x, info[sid])}
                                  for x in g.head(8).itertuples(index=False)],
                       "factors": security_factors(g)}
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
    out = {"generated": datetime.now(timezone.utc).isoformat(timespec="minutes"), "criteria": cfg.get("criteria", []),
           "news_criteria": ncfg.get("criteria", []),
           "recent_days": RECENT_DAYS, "channels": channels, "securities": by_sec, "lists": lists,
           "track_record": record, "archive_since": first, "n_archived_mentions": int(len(arch)),
           "rechecked_out": int(rechecked_out),
           "factors": {"recent": factor_tally(arch, cutoff), "all": factor_tally(arch, None, examples=0)}}
    return add_consensus(out)
