"""Which of the site's securities does a text name? Names, tickers, stock codes and Chinese names, by fixed rules (no AI).
Used for the YouTube & news page (engine/pipeline/experts.py) and the news list of every stock and fund (engine/newsfeed.py).
Standard library only: the live job installs nothing but "requests"."""
from __future__ import annotations

import re
import unicodedata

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
           "fortive", "keysight", "elevance"}  # distinctive enough on their own when capitalized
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
ZH_SUFFIX = re.compile(r"(?:-[A-Z]{1,3}|[A-Z])$")                 # 小米集團-W, 太古股份公司A (after normalizing)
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


# names whose capitalization matters (short names that are everyday words in lower case)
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
