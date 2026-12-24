"""Company news by fixed rules, without any AI: what analysts did (rating and price-target changes) and dangers for a company (a recall,
an investigation, a break-in ...), read from public feeds that programs may read. scripts/live_keeper.py keeps the list
(events.json on the branch "live"); scripts/news_rules.js turns it into points of the quick-trade score.

  Defense World (part of MarketBeat), https://www.defenseworld.net/feed: about 2,500 articles a day on US stocks, made from fixed
      phrases. Each one repeats the latest analyst actions on its company, with firm, old and new target, rating and day ("KeyCorp dropped
      their price target on shares of X from $321.00 to $308.00 and set an "overweight" rating ... on Wednesday, December 9th"), and lists
      its latest news in one or two sentences each.
  Investing.com, https://www.investing.com/rss/news_1061.rss: the ten newest headlines on analyst actions, also for Hong Kong.

Only facts are kept (who, what, when, from, to) with a link to the article. Computer-made ratings (Weiss Ratings, Wall Street Zen, Zacks)
are left out: they are no analysts' opinions. Standard library only: the live job installs nothing but "requests"."""
from __future__ import annotations

import html
import re
from datetime import date, datetime, timedelta, timezone
from email.utils import parsedate_to_datetime

FEED = "https://www.defenseworld.net/feed"
ANALYST_FEED = "https://www.investing.com/rss/news_1061.rss"
DAYS = 21                                        # how long an event stays in the list (the score uses the last 10 trading days)
MONTHS = {m: i + 1 for i, m in enumerate("January February March April May June July August September October November December".split())}
WEEKDAY = r"(?:Mon|Tues|Wednes|Thurs|Fri|Satur|Sun)day"
WHEN = re.compile(rf"\bon {WEEKDAY}, ({'|'.join(MONTHS)}) (\d{{1,2}})(?:st|nd|rd|th)\b")
COMPUTERS = re.compile(r"^(?:Weiss Ratings|Wall Street Zen|Zacks|StockNews|TheStreet|ValuEngine|Jefferies Financial Group \(model\))", re.I)
UP, DOWN = r"raised|lifted|boosted|upped|increased|hiked|raises|lifts|boosts|ups|increases|hikes", r"lowered|cut|decreased|reduced|dropped|trimmed|slashed|lowers|cuts|decreases|reduces|drops|trims|slashes"
TARGET, NUM = r"(?:price target|price objective|target price|stock price target|PT)", r"(?:HK|US|C|A|R)?[$€£¥]\s?([\d,]+(?:\.\d+)?)"
MOVE = re.compile(rf"\b({UP}|{DOWN})\b (?:their|its|his|her|the)?\s*{TARGET}[^$€£¥]{{0,140}}? from {NUM} to {NUM}", re.I)
ISSUED = re.compile(rf"{NUM} {TARGET} \((down|up) from {NUM}\)", re.I)
RATED_TO = re.compile(r"\b(downgraded|upgraded|lowered|cut|raised|moved|reduced|lifted)\b[^.“”\"]{0,140}? to (?:an? )?[“\"]([^”\"]{2,40})[”\"](?: rating)?", re.I)
RATED = re.compile(r"\b(downgraded|upgraded|lowered|cut|raised|moved|reduced|lifted)\b[^.“”\"]{0,140}? from (?:an? )?[“\"]([^”\"]{2,40})[”\"](?: rating)? to (?:an? )?[“\"]([^”\"]{2,40})[”\"]", re.I)
STARTED = re.compile(r"\b(?:initiated|began|started|assumed|commenced|launched|resumed)\b[^.“”\"]{0,60}\bcoverage\b", re.I)
QUOTED = re.compile(r"[“\"]([^”\"]{2,40})[”\"] rating", re.I)
SELL = re.compile(r"\b(?:strong[- ]sell|sell|underweight|underperform(?:er)?|sector underperform|market underperform|reduce|negative|trim)\b", re.I)
HOLD = re.compile(r"\b(?:hold|neutral|equal[- ]?weight|market perform(?:er)?|sector perform(?:er)?|peer perform(?:er)?|in[- ]?line|sector weight|perform|mixed|fair value)\b", re.I)
BUY = re.compile(r"\b(?:strong[- ]buy|moderate buy|speculative buy|conviction[- ]buy|buy|overweight|outperform(?:er)?|sector outperform(?:er)?|market outperform(?:er)?|positive|accumulate|add|top pick)\b", re.I)


def rank(text: str | None) -> int | None:
    """1 a sell rating, 2 neutral, 3 a buy rating; "strong buy" counts as 4 and "strong sell" as 0, so that a step between them shows."""
    t = text or ""
    if SELL.search(t) and not re.search(r"\b(?:out|over)", t, re.I):
        return 0 if re.search(r"strong", t, re.I) else 1
    if HOLD.search(t) and not re.search(r"outperform|underperform", t, re.I):
        return 2
    if BUY.search(t):
        return 4 if re.search(r"strong|conviction|top pick", t, re.I) else 3
    return None


def text_of(x: str) -> str:
    x = html.unescape(re.sub(r"<[^>]+>", " ", html.unescape(re.sub(r"(?is)<(script|style).*?</\1>", " ", x or ""))))
    return re.sub(r"\s+", " ", x).strip()


def _tag(item: str, name: str) -> str:
    m = re.search(rf"(?s)<{name}(?:\s[^>]*)?>(.*?)</{name}>", item)
    return re.sub(r"(?s)<!\[CDATA\[(.*?)\]\]>", r"\1", m[1]).strip() if m else ""


def when(x: str) -> datetime | None:
    try:
        t = parsedate_to_datetime(x) if re.match(r"[A-Z][a-z]{2},", x or "") else datetime.fromisoformat((x or "").replace("Z", "+00:00"))
        return t if t.tzinfo else t.replace(tzinfo=timezone.utc)
    except (TypeError, ValueError, IndexError):
        return None


def items(xml: str) -> list[dict]:
    """The entries of an RSS feed: title, link, time, and the text without its markup."""
    out = []
    for it in re.findall(r"(?s)<item\b[^>]*>(.*?)</item>", xml or ""):
        t = when(html.unescape(_tag(it, "pubDate")))
        if t:
            out.append({"title": text_of(_tag(it, "title")), "url": html.unescape(_tag(it, "link")).strip(), "at": t,
                        "text": text_of(_tag(it, "content:encoded") or _tag(it, "description"))})
    return out


def day_of(month: str, day: str, published: date) -> date | None:
    """The articles give no year: it is the latest such day that is not after the article (a day of room for the time zone)."""
    for y in (published.year, published.year - 1):
        try:
            d = date(y, MONTHS[month], int(day))
        except ValueError:
            continue
        if d <= published + timedelta(days=1):
            return min(d, published)
    return None


# The banks and brokers the news names, one key for all ways of writing each (to see that two reports tell of the same action)
FIRMS = {"Goldman": r"(?:The )?Goldman Sachs(?: Group)?|Goldman", "JPMorgan": r"J\.?\s?P\.? ?Morgan(?: Chase)?(?: & Co\.?)?", "Morgan Stanley": "Morgan Stanley", "Citi": r"Citigroup|Citi(?:bank)?(?!zens)",
         "BofA": r"Bank of America|BofA(?: Securities)?", "Wells Fargo": r"Wells Fargo(?: & Company| & Co\.?)?", "RBC": r"Royal Bank [Oo]f Canada|RBC(?: Capital(?: Markets)?| Dominion Securities)?",
         "KeyBanc": r"KeyBanc(?: Capital Markets)?|KeyCorp", "UBS": r"UBS(?: Group| AG)?", "Barclays": "Barclays", "Deutsche Bank": r"Deutsche Bank", "Jefferies": r"Jefferies(?: Financial(?: Group)?)?",
         "BMO": r"BMO(?: Capital(?: Markets)?)?|Bank of Montreal", "TD Cowen": r"TD Cowen|Cowen|TD Securities", "Truist": r"Truist(?: Financial| Securities)?", "Mizuho": r"Mizuho(?: Securities)?",
         "Piper": r"Piper Sandler(?: Companies)?|Piper", "Stifel": r"Stifel(?: Nicolaus)?", "Bernstein": r"(?:Sanford C\. )?Bernstein(?: SocGen)?", "Raymond James": r"Raymond James(?: Financial)?",
         "Baird": r"(?:Robert W\. )?Baird", "BTIG": r"BTIG(?: Research)?", "KBW": r"Keefe,? Bruyette (?:&|and) Woods|KBW", "Evercore": r"Evercore(?: ISI)?", "HSBC": "HSBC", "BNP": r"BNP Paribas(?: Exane)?|Exane BNP Paribas",
         "Oppenheimer": "Oppenheimer", "Needham": r"Needham(?: & Company(?: LLC)?)?", "Wolfe": r"Wolfe(?: Research)?", "Redburn": r"Rothschild & Co Redburn|Redburn(?: Atlantic)?", "Scotiabank": r"Scotiabank|Scotia",
         "Susquehanna": "Susquehanna", "Cantor": r"Cantor(?: Fitzgerald)?", "Wedbush": "Wedbush", "Loop": r"Loop Capital", "Guggenheim": "Guggenheim", "DA Davidson": r"D\.?A\.? Davidson", "Canaccord": r"Canaccord(?: Genuity)?(?: Group)?",
         "Argus": r"Argus(?: Research)?", "Benchmark": "Benchmark", "Rosenblatt": r"Rosenblatt(?: Securities)?", "Roth": r"Roth(?: Capital| MKM)?", "HC Wainwright": r"H\.?C\.? Wainwright", "Leerink": r"Leerink(?: Partners)?",
         "William Blair": "William Blair", "Stephens": "Stephens", "Northland": r"Northland(?: Securities)?", "MoffettNathanson": "MoffettNathanson", "Melius": r"Melius(?: Research)?", "Macquarie": "Macquarie", "CLSA": "CLSA",
         "Nomura": "Nomura", "Daiwa": r"Daiwa(?: Securities(?: Group)?| Capital Markets)?", "CICC": r"CICC(?: Research)?|China Intl Cap", "Huatai": r"Huatai(?: Financial| Securities)?", "DZ Bank": r"D[Zz] Bank", "Berenberg": r"Berenberg(?: Bank)?",
         "Societe Generale": r"Soci[eé]t[eé] G[eé]n[eé]rale", "Santander": "Santander", "Williams Trading": "Williams Trading", "Telsey": r"Telsey(?: Advisory(?: Group)?)?", "Ladenburg": r"Ladenburg(?: Thalmann)?", "StoneX": r"Stone[Xx](?: Financial)?",
         "Seaport": r"Seaport(?: Research(?: Partners)?| Global)?", "Citizens": r"Citizens(?: J[Mm][Pp])?", "Compass Point": "Compass Point", "Monness": r"Monness,? Crespi,? Hardt", "Craig-Hallum": r"Craig[- ]Hallum", "Arete": r"Arete(?: Research)?",
         "Erste": r"Erste(?: Group(?: Bank)?)?", "Phillip": r"Phillip Securities", "DBS": r"D[Bb][Ss](?: Bank)?", "CIBC": r"CIBC|Canadian Imperial Bank of Commerce", "National Bank": r"National Bank Financial", "Tigress": r"Tigress(?: Financial)?",
         "Zelman": r"Zelman(?: & Associates)?", "Freedom": r"Freedom (?:Broker|Capital)", "Capital One": r"Capital One(?: Financial)?", "New Street": r"New Street(?: Research)?", "Gordon Haskett": "Gordon Haskett", "KGI": r"KGI(?: Securities)?"}
FIRM = "|".join(f"(?P<f{i}>{p})" for i, p in enumerate(FIRMS.values()))
KEYS = list(FIRMS)


def firm_key(name: str) -> str:
    """One name per firm, however an article writes it, so that nothing is counted twice."""
    name = name.strip()
    if name == "TD":                                               # how TD Securities was kept until December 23, 2026
        return "TD Cowen"
    short = re.sub(r"(?:,? (?:& Co\.?|Co\.?|Inc\.?|LLC|L\.?P\.?|Ltd\.?|plc|Group|Securities|Research|Partners))+$", "", name)
    if name in FIRMS or short in FIRMS:
        return name if name in FIRMS else short
    for k, p in FIRMS.items():
        if re.fullmatch(p, name) or re.fullmatch(p, short):
            return k
    return re.sub(r"\W|&|company|group|corporation|corp|inc|securities|capital|markets|research|financial|partners", "", name.lower())[:8]


RATING = r"[“\"']?(?:Strong[- ]?|Moderate |Speculative |Sector |Market |Peer |Equal[- ]?|Conviction )?(?:Buy|Sell|Hold|Neutral|Overweight|Underweight|Outperform(?:er)?|Underperform(?:er)?|Perform(?:er)?|Weight|In[- ]Line|Reduce|Add|Accumulate|Positive|Negative)[”\"']?"
SAID = re.compile(rf"\b(?:{FIRM})(?:['’]s)?(?: analysts?)?(?: [A-Z][\w.]+ [A-Z][\w.]+)?(?:,)?(?: (?:also|recently|separately|has|have|now|since|even|then|both|each))*(?: (?:downgraded|upgraded|cut|cuts|lowered|lowers|reduced|reduces|trimmed|trims|slashed|dropped|decreased|raised|raises|lifted|lifts|boosted|boosts|increased|increases|moved|hiked|upped|reiterated|reiterates|maintained|maintains|kept|keeps|retained|reaffirmed))\b")
PARTNER = re.compile(rf"\b(?:{FIRM}) and $")
KEPT = re.compile(r"^(?:reiterat|maintain|kept|keeps|retain|reaffirm)")
THEN = re.compile(rf"\b({UP}|{DOWN}|raising|lifting|boosting|increasing|lowering|cutting|trimming|reducing|slashing) (?:its|their|the)(?: price)? (?:target|objective)", re.I)
PASSIVE = re.compile(rf"\b(?:target|objective)s? (?:was |were )?({UP}|{DOWN}) (?:by|at) (?:analysts at |equities research analysts at |research analysts at )?(?:{FIRM})")
R_BOTH = re.compile(rf"(?:from (?:an? )?({RATING})(?: rating)? to (?:an? )?({RATING}))|(?:to (?:an? )?({RATING})(?: rating)? from (?:an? )?({RATING}))", re.I)
R_ONE = re.compile(rf"\b(downgraded|upgraded|cut|lowered|raised|moved)\b(?! (?:its|their|the) (?:price )?target)[^.$]{{0,60}}? to (?:an? )?({RATING})", re.I)
T_BOTH = re.compile(rf"(?:target|objective)[^.$€£¥]{{0,60}}?(?: from {NUM} to {NUM}| to {NUM} from {NUM})", re.I)
T_ONE = re.compile(rf"(?:target|objective)[^.$€£¥]{{0,50}}? to {NUM}", re.I)
T_NOW = re.compile(rf"\b(?:has|have)(?: an?)? {NUM} {TARGET}[^$€£¥]{{0,60}}?(?:down|up) from (?:their|its|the) (?:previous|prior) {TARGET} of {NUM}", re.I)


def said(text: str, d: date) -> list[dict]:
    """Analysts' actions in free wording: "Citi lowered its price target to $650 from $680 but kept a Buy rating", "Cantor Fitzgerald
    downgraded the stock from an overweight rating to a neutral rating". Only the banks and brokers of FIRMS are looked for."""
    out, ms = [], list(SAID.finditer(text))
    for n, m in enumerate(ms):
        firm = next(k for k, v in zip(KEYS, m.groups()) if v)
        part = text[m.start():ms[n + 1].start() if n + 1 < len(ms) else m.end() + 260]
        verb = part[:m.end() - m.start()].split()[-1].lower()
        if KEPT.match(verb):                                      # "maintained its Buy rating but cut its target to ..."
            then = THEN.search(part[:200])
            if not then:
                continue
            verb = re.sub(r"ing$", "ed", then[1].lower()).replace("cutted", "cut").replace("cutt", "cut")
            part = part[then.start():]
        down = bool(re.fullmatch(rf"{DOWN}|downgraded", verb))
        after = part.find(" ", part.lower().find(verb)) if verb in part.lower() else 0
        if re.search(r"credit rating|\b(?:stake|position|holdings?|profit|earnings|EPS|estimates?|forecasts?|revenue|dividend|guidance|outlook)\b", part[after:after + 45], re.I) and not re.match(r"\s*(?:its|their|the)?\s*(?:price )?(?:target|rating)", part[after:], re.I):
            continue                                              # it cut its stake or a forecast, not the rating or the target
        e = {"d": d.isoformat(), "firm": firm}
        t = T_BOTH.search(part)
        if t:
            g = t.groups()
            e["from"], e["to"] = (_num(g[0]), _num(g[1])) if g[0] else (_num(g[3]), _num(g[2]))
        elif T_NOW.search(part):
            g = T_NOW.search(part)
            e["from"], e["to"] = _num(g[2]), _num(g[1])
        elif T_ONE.search(part):
            e["to"] = _num(T_ONE.search(part)[1])
        r, k = R_BOTH.search(part[:200]), None
        if r:
            was, now = (r[1], r[2]) if r[1] else (r[4], r[3])
            a, b = rank(was), rank(now)
            if a is not None and b is not None and a != b:
                e["was"], e["now"], k = was.strip("“”\"'").lower(), now.strip("“”\"'").lower(), "down" if b < a else "up"
        elif verb in ("downgraded", "upgraded") or (R_ONE.search(part[:120]) and "target" not in part[:R_ONE.search(part[:120]).end()]):
            q = R_ONE.search(part[:120])
            if q and rank(q[2]) is not None:
                e["now"] = q[2].strip("“”\"'").lower()
            k = "down" if down else "up"
        if not k and re.search(r"\b(?:target|objective)\b", part[:90], re.I) and e.get("to") != e.get("from", -1):
            k = ("cut" if e["to"] < e["from"] else "raise") if "from" in e else "cut" if down else "raise"
        if k:
            out.append({**e, "k": k})
            other = PARTNER.search(text[:m.start()])              # "TD Cowen and TD Securities both cut ..."
            if other:
                out.append({**e, "k": k, "firm": next(a for a, v in zip(KEYS, other.groups()) if v)})
    for m in PASSIVE.finditer(text):
        firm, part = next(k for k, v in zip(KEYS, m.groups()[1:]) if v), text[m.start():m.end() + 60]
        e, b = {"d": d.isoformat(), "firm": firm}, re.search(rf"from {NUM} to {NUM}", part)
        if b:
            e["from"], e["to"] = _num(b[1]), _num(b[2])
        out.append({**e, "k": ("cut" if e["to"] < e["from"] else "raise") if b else "cut" if re.fullmatch(DOWN, m[1].lower()) else "raise"})
    return out


def _num(x: str) -> float:
    return float(x.replace(",", ""))


def _firm(sentence: str) -> str:
    """The words before the first verb: "Finally, Wells Fargo & Company cut ..." -> "Wells Fargo & Company"."""
    s = re.split(r"\b(?:Finally|Separately|Also|In addition|Additionally|Lastly|Moreover|In other news|In related news),?\s+", sentence)[-1]
    s = re.sub(r"^(?:research )?(?:analysts?|equities research analysts?) at\s+", "", s, flags=re.I)
    m = re.match(r"((?:[A-Z0-9][\w&.,'’()\-]*|&)(?:\s+(?:[A-Z0-9][\w&.,'’()\-]*|of|and|de|&))*)\s+(?=[a-z])", s)
    return re.sub(r"\s+(?:analysts?|of|and)$", "", m[1]).strip(" ,") if m else ""


def action(sentence: str, d: date) -> dict | None:
    """One analyst's action from one sentence of the article, or None."""
    firm = _firm(sentence)
    if len(firm) < 2 or len(firm) > 60 or COMPUTERS.search(firm):
        return None
    r, m, i = RATED.search(sentence), MOVE.search(sentence), ISSUED.search(sentence)
    e = {"d": d.isoformat(), "firm": firm}
    if m:
        e["from"], e["to"] = _num(m[2]), _num(m[3])
    elif i:
        e["from"], e["to"] = _num(i[3]), _num(i[1])
    if r:
        a, b = rank(r[2]), rank(r[3])
        e["was"], e["now"] = r[2].lower(), r[3].lower()
        if a is None or b is None or a == b:
            return None
        return {**e, "k": "down" if b < a else "up"}
    r = None if m or i else RATED_TO.search(sentence)              # "upgraded shares of X to a "hold" rating": from what isn't said
    if r and rank(r[2]) is not None:
        return {**e, "now": r[2].lower(), "k": "down" if r[1].lower() in ("downgraded", "lowered", "cut", "reduced") else "up"}
    q = QUOTED.search(sentence)
    if q:
        e["now"] = q[1].lower()
    if STARTED.search(sentence):
        return {**e, "k": "start"}
    if "to" in e and e["to"] != e["from"]:
        return {**e, "k": "cut" if e["to"] < e["from"] else "raise"}
    return None


SENTENCE = re.compile(r"(?<=[a-z0-9)”\"%A-Z])(?<!\b[A-Z])(?<!\bInc)(?<!\bCo)(?<!\bCorp)(?<!\bLtd)(?<!\bSt)(?<!\bCos)(?<!\bBros)(?<!\bMr)(?<!\bDr)(?<!\bJr)\. (?=[A-Z])")
SUBJECT = re.compile(r"\(\s*(NYSE|NASDAQ|NYSEARCA|BATS|NYSEAMERICAN)\s*:\s*([A-Z]{1,5}(?:[.\-][A-Z])?)\b")
NEWS_ITEM = re.compile(r"(?:Negative|Positive|Neutral) Sentiment: ")

# Dangers for a company, found by words. Each one: kind, what must be in the text (in any order when there are two patterns)
WHO = (r"\b(?:SEC|DOJ|FTC|FCC|FAA|FDA|NHTSA|CFPB|EPA|EU|European Commission|Justice Department|Department of Justice|Trade Commission|Securities and Exchange|"
       r"antitrust|regulators?|prosecutors?|attorneys? general|watchdog|authorities|Payment Systems Regulator|CMA|SAMR|jury|judge|court|grand jury|Congress(?:ional)?|Senate)\b")
DANGERS = [
    ("probe", WHO, r"\b(?:investigat(?:es?|ed|ing|ion into)|prob(?:es?|ed|ing)|charg(?:es against|ed with|ed)|su(?:es|ed|ing)|fin(?:es|ed)|fine of|penalt(?:y|ies)|subpoena\w*|raid(?:s|ed)?|indict\w*|blocks?|blocked|"
              r"order(?:s|ed) (?:it|the company|\w+) to (?:pay|stop|halt|recall|suspend)|found (?:liable|guilty)|pleads? guilty|must pay|statement of objections)\b"),
    ("recall", r"\brecall(?:s|ed|ing)?\b(?! (?:that|how|when|the (?:days|time)))(?!.*\bsold (?:at|by|in|through)\b)", None),
    ("credit", r"\b(?:S&P|Moody['’]?s|Fitch)\b[^.]{0,40}\b(?:cut|cuts|lower(?:s|ed)|downgrad(?:es|ed)|reduc(?:es|ed))\b[^.]{0,60}\b(?:credit|debt|issuer|bond|to junk)\b", None),
    ("breach", r"\b(?:data breach|unauthori[sz]ed (?:activity|access)|cyber[- ]?attack|cyber[- ]?incident|ransomware|hackers?|hacked|security breach)\b", r"\b(?:its|the company|company['’]s|disclosed|confirmed|suffered|hit|stolen|exposed|affected|victim|accessed)\b"),
    ("refused", r"\b(?:FDA|EMA|regulators?)\b", r"\b(?:reject(?:s|ed)|declin(?:es|ed) to approve|refus(?:es|ed)|complete response letter|clinical hold|extend(?:s|ed) (?:the|its) review|delay(?:s|ed)|pushed back)\b"),
    ("trial", r"\b(?:trial|study|drug|phase (?:[123]|I{1,3}))\b", r"\b(?:failed|fails|did not meet|didn['’]t meet|missed (?:its|the) (?:primary|main)|halt(?:s|ed)|stopp(?:ed|ing) (?:the|its)|discontinu\w+|patient deaths?|died)\b"),
    ("outlook", r"\b(?:cut|cuts|lower(?:s|ed)|slash(?:es|ed)|trim(?:s|med)|reduc(?:es|ed)|withdr(?:aws|ew)|suspend(?:s|ed)) (?:its|the company['’]s|full[- ]year) (?:[\w'’,/\-]+ ){0,6}?(?:guidance|outlook|forecasts?|(?:revenue|sales|profit|earnings|margin|production|delivery|growth) targets?)\b|\bprofit warning\b|"
                r"\b(?:guidance|outlook|forecasts?) (?:\w+ ){0,3}(?:disappointed|disappoints|fell short|missed|(?:was|were|came in) below)\b", None),
    ("books", r"\b(?:restat(?:es?|ed|ement of)|accounting (?:irregularit\w+|errors?|probe|issues)|auditor (?:resign\w*|quits?)|material weakness|should no longer be relied)\b", None),
    ("insolvent", r"\b(?:bankruptcy|chapter 11|going concern|insolven\w+|default(?:s|ed) on|delist(?:s|ed|ing) (?:notice|warning|risk))\b", None),
    ("boss", r"\b(?:CEO|CFO|chief executive|chief financial officer)\b", r"\b(?:resign(?:s|ed|ation)|steps? down|stepping down|ousted|fired|abrupt\w*|unexpected(?:ly)? (?:depart\w*|leav\w*))\b"),
    ("short", r"\bshort[- ]?sellers?\b", r"\b(?:report|alleg\w+|accus\w+|claims?)\b"),
]
DANGERS = [(k, re.compile(a, re.I if k != "probe" else 0), re.compile(b, re.I) if b else None) for k, a, b in DANGERS]
# Not a danger: law firms looking for clients, analysts' own forecasts, news on other companies or whole industries, and things that ended well
ADVERT = re.compile(r"\b(?:law firms?|class[- ]action|lead[- ]plaintiff|shareholder (?:alert|rights|investigation)|investors? (?:alert|who (?:lost|purchased|bought))|on behalf of (?:investors|shareholders)|securities (?:class|fraud) (?:action|lawsuit|class)|"
                    r"shareholders? (?:lawsuit|suit)|Pomerantz|Rosen|Levi & Korsinsky|Bronstein|Hagens Berman|Robbins|Kessler Topaz|Johnson Fistel|Glancy|Faruqi|Schall|Bragar|Kirby McInerney|Portnoy|Kahn Swick|Halper Sadeh|Berger Montague|DJS Law|Gross Law|LLP)\b", re.I)
ANALYST = re.compile(rf"\b(?:Securities|Bloomberg|Intelligence|Agency|S&P|Moody['’]?s|Fitch|Trading|analysts?|price targets?|price objectives?|target prices?|EPS (?:estimates?|forecasts?)|consensus|Zacks|Weiss|brokerages?|Research (?:cut|lowered|reduced|raised)|Trefis|valuation)\b", re.I)
OTHERS = re.compile(r"\b(?:sector[- ]wide|industry[- ]wide|broad(?:er|ly)?|peers?|rivals?|competitors?|tech stocks|(?:chip|bank|energy|retail) stocks|stocks? (?:fell|slid|dropped) (?:alongside|along with|with))\b", re.I)
BANK_SAYS = re.compile(rf"\b(?:{'|'.join(FIRMS.values())})\b[^.]{{0,90}}\b(?:lowered|cuts?|trimmed|reduced)\b[^.]{{0,60}}\b(?:forecasts?|outlook|estimates?)\b")     # an analyst's forecast
FINE = re.compile(r"\b(?:whether (?:a|an|it was a|there was a) (?:cyber\S*|data breach|hack)|(?:was |were )?not (?:caused|the result|due|related|affected)|no evidence|denie[sd]|dismiss(?:es|ed)|drop(?:s|ped) (?:the|its) (?:case|probe|investigation|lawsuit)|clear(?:s|ed) (?:of|the)|ends? (?:the|its) (?:probe|investigation)|closed (?:the|its) (?:probe|investigation)|won (?:the|its|a) (?:case|appeal|lawsuit)|"
                  r"approv(?:es|ed|al)|lift(?:s|ed) (?:the|its) (?:hold|ban)|rais(?:es|ed) (?:its|the|full[- ]year)|settle(?:s|d|ment))\b", re.I)


# the page's own text that follows the last item: "About NetApp ( Get Free Report )", "Wall Street Analysts Weigh In", "Atlassian Price Performance"
PAGE = re.compile(r"\s+(?:(?:Article|About|Get)\b[^.]{0,60}?(?:Company Profile|\( ?Get )|(?:[A-Z][\w&.’'-]*,? ){1,5}(?:Price Performance|Stock Performance|Trading (?:Up|Down)|Stock (?:Up|Down) )"
                  r"|(?:Wall Street )?Analysts? (?:Weigh In|Ratings Changes|Forecast Growth)|Insider (?:Activity|Buying and Selling)|Institutional (?:Investors Weigh|Trading of))")
TOLD_AGAIN = re.compile(rf"[^.,;]*\b(?:in|since|last|during) (?:early |mid-|late )?({'|'.join(MONTHS)}|20\d\d)\b(?! \d{{1,2}}\b)", re.I)
BEFORE = re.compile(r"\b(?:previously|earlier|already) (?:fined|sued|recalled|investigated|charged|lowered|cut)\b", re.I)


def new_part(text: str, d: date) -> str:
    """The text without what it only tells again: "previously fined ...", or a part of a sentence about an earlier month or year."""
    def old(m):
        w = m[1].capitalize()
        ago = (d.month - MONTHS[w]) % 12 if w in MONTHS else (12 if int(w) < d.year else 0)
        return "" if ago == 12 or (2 <= ago <= 8) or (ago == 1 and d.day > 10) else m[0]        # up to three months ahead is the future
    return BEFORE.sub("", TOLD_AGAIN.sub(old, text))


def danger(text: str, d: date | None = None) -> str | None:
    """The kind of danger one or two sentences of news tell of, or None. d: the day they were published."""
    text = new_part(text, d) if d else text
    if ADVERT.search(text) or FINE.search(text):
        return None
    for k, a, b in DANGERS:
        if a.search(text) and (b is None or b.search(text)) and not (k in ("outlook", "short", "boss") and ANALYST.search(text)) and not (k in ("outlook", "probe") and OTHERS.search(text)) \
                and not (k == "outlook" and BANK_SAYS.search(text)):
            return k
    return None


# "Waste Management will report ... results ... on February 3, 2027", "is expected to be issuing its quarterly earnings ... on Thursday, January 22nd"
RESULTS = re.compile(rf"\b(?:will|is (?:expected|scheduled|set|projected|slated|due|estimated) to|plans to)\b[^.]{{0,60}}?\b(?:report|announce|release|issue|post|be (?:releasing|announcing|issuing|posting|reporting))\w*\b[^.]{{0,90}}?\b(?:earnings|results)\b[^.]{{0,90}}?"
                     rf"\bon (?:{WEEKDAY},? )?({'|'.join(MONTHS)}) (\d{{1,2}})(?:st|nd|rd|th)?(?:, (20\d\d))?", re.I)


def results_day(text: str, published: date) -> date | None:
    for m in RESULTS.finditer(text):
        for y in ([int(m[3])] if m[3] else [published.year, published.year + 1]):
            try:
                d = date(y, MONTHS[m[1].capitalize()], int(m[2]))
            except (ValueError, KeyError):
                continue
            if 0 <= (d - published).days <= 120:
                return d
    return None


def subject(x: dict, ours: dict[str, str]) -> str | None:
    m = SUBJECT.search(x["title"]) or SUBJECT.search(x["text"][:700])
    return ours.get(m[2].replace(".", "-")) if m else None


def article(x: dict, ours: dict[str, str]) -> tuple[str | None, list[dict], list[str], date | None]:
    """(id on the site, events, its news in the article's words, day of the next results) of one article of the first feed.
    ours: {ticker: id}."""
    sid = subject(x, ours)
    if not sid:
        return None, [], [], None
    pub, out = x["at"].date(), []
    for s in SENTENCE.split(x["text"]):
        w = list(WHEN.finditer(s))
        if not w or not re.search(r"rating|target|objective|coverage", s, re.I):
            continue
        d = day_of(w[-1][1], w[-1][2], pub)
        a = action(s.strip(), d) if d else None
        if a:
            out.append({**a, "u": x["url"]})
    lead = x["text"][:700]                                         # an article on a new rating starts with it, without the date
    lead = SENTENCE.split(lead[:WHEN.search(lead).start()] if WHEN.search(lead) else lead)
    for n, p in enumerate(lead[:3]):
        out += [{**e, "u": x["url"]} for e in said(" ".join(lead[n:n + 2]) if "now has" in " ".join(lead[n + 1:n + 2]) else p, pub)]
    news = []
    for p in NEWS_ITEM.split(x["text"])[1:]:
        p = PAGE.split(p)[0]
        p = " ".join(re.split(r"(?<=[a-z0-9)”\"%])\. (?=[A-Z])", p)[:2]).strip()[:400]
        news.append(p)
        out += [{**e, "u": x["url"]} for e in said(p, pub)]
        k = danger(p, pub)
        if k:
            out.append({"d": pub.isoformat(), "k": k, "t": p if len(p) <= 220 else p[:220].rsplit(" ", 1)[0] + " …", "u": x["url"]})
    return sid, out, news, results_day(x["text"], pub)


def same(a: dict, b: dict) -> bool:
    """Two reports of one action: same firm, same kind and same new target within a week (articles differ by a day now and then)."""
    near = abs((date.fromisoformat(a["d"]) - date.fromisoformat(b["d"])).days) <= 7
    if "firm" not in a or "firm" not in b:
        return a["k"] == b["k"]                                    # the same danger is told for days: the first day counts
    return near and firm_key(a["firm"]) == firm_key(b["firm"]) and (a["k"] == b["k"] or {a["k"], b["k"]} in ({"cut", "down"}, {"raise", "up"})) \
        and (a.get("to") is None or b.get("to") is None or a["to"] == b["to"])


def merge(known: dict[str, list[dict]], sid: str, new: list[dict], today: date) -> int:
    """Adds what is new to the list and drops what is older than DAYS days; how many were added."""
    rows, n, first = known.setdefault(sid, []), 0, (today - timedelta(days=DAYS)).isoformat()
    for e in new:
        if e["d"] < first:
            continue
        old = next((o for o in rows if same(e, o)), None)
        if old is None:
            rows.append(e)
            n += 1
        elif e["d"] < old["d"] or (e["k"] in ("down", "up") and old["k"] not in ("down", "up")) or ("from" in e and "from" not in old):
            keep = {**old, **{k: v for k, v in e.items() if k not in ("d", "u", "firm")}} if "firm" in e else {**old, **e}        # one report completes the other
            if old["k"] in ("down", "up") and e["k"] not in ("down", "up"):                       # a changed rating stays one, whatever is said later
                keep.update({k: old[k] for k in ("k", "was", "now") if k in old})
            keep["d"] = min(e["d"], old["d"])
            old.clear()
            old.update(keep)
    rows[:] = sorted((e for e in rows if e["d"] >= first), key=lambda e: e["d"], reverse=True)
    if not rows:
        known.pop(sid, None)
    return n


# -------------------------------------------------------------------- the second feed: one headline, one action
TAIL = {"inc", "incorporated", "corp", "corporation", "co", "company", "companies", "ltd", "limited", "plc", "holdings", "holding", "group", "sa", "nv", "ag", "se", "lp", "llc",
        "trust", "class", "adr", "ads", "the", "a", "b", "c", "reit", "hk", "&", "and"}
# everyday names that differ from the official ones (used when the stock is on the site)
EVERYDAY = {"google": "US:GOOGL", "alphabet": "US:GOOGL", "meta": "US:META", "facebook": "US:META", "amazon": "US:AMZN", "disney": "US:DIS", "amd": "US:AMD", "jpmorgan": "US:JPM",
            "jpmorgan chase": "US:JPM", "goldman sachs": "US:GS", "goldman": "US:GS", "bank of america": "US:BAC", "bofa": "US:BAC", "citi": "US:C", "citigroup": "US:C", "wells fargo": "US:WFC",
            "coca cola": "US:KO", "pepsi": "US:PEP", "mcdonald": "US:MCD", "mcdonalds": "US:MCD", "p&g": "US:PG", "procter & gamble": "US:PG", "j&j": "US:JNJ", "johnson & johnson": "US:JNJ",
            "at&t": "US:T", "ups": "US:UPS", "ibm": "US:IBM", "exxon": "US:XOM", "exxon mobil": "US:XOM", "eli lilly": "US:LLY", "lilly": "US:LLY", 
            "salesforce": "US:CRM", "hsbc": "HK:0005", "hkex": "HK:0388", "tencent": "HK:0700", "alibaba": "US:BABA", "meituan": "HK:3690", "xiaomi": "HK:1810", "aia": "HK:1299", "byd": "HK:1211", "smic": "HK:0981",
            "lenovo": "HK:0992", "techtronic": "HK:0669", "techtronic industries": "HK:0669", "prada": "HK:1913", "clp": "HK:0002"}
H_RATED = re.compile(r"^(?:(?P<f1>.+?) (?P<v1>downgrades|upgrades|cuts|raises) (?P<n1>.+?)(?: stock)?(?: rating)? (?:to|from) (?P<r1>[A-Za-z\- ]+?)|(?P<n2>.+?) (?:stock|shares)? ?(?:rating )?(?P<v2>downgraded|upgraded|cut|raised) (?:to (?P<r2>[A-Za-z\- ]+?) )?(?:at|by) (?P<f2>.+?))(?: (?:on|over|as|after|amid|citing|due|ahead|following)\b.*)?$", re.I)
H_TARGET = re.compile(rf"^(?:(?P<f1>.+?) (?P<v1>{UP}|{DOWN}) (?P<n1>.+?)(?: stock)? (?:price )?target(?: to {NUM})?|(?P<n2>.+?)(?: stock)? (?:price )?target (?P<v2>{UP}|{DOWN})(?: to {NUM})? (?:by|at) (?P<f2>.+?))(?: (?:on|over|as|after|amid|citing|due|ahead|following|from)\b.*)?$", re.I)


def plain_name(x: str) -> str:
    w = re.sub(r"[^a-z0-9& ]+", " ", re.sub(r"['’]s\b", "", x.lower()).replace("-", " ")).split()
    while len(w) > 1 and w[-1] in TAIL:
        w.pop()
    return " ".join(w[1:] if len(w) > 1 and w[0] == "the" else w)


def names(index_rows: list[dict]) -> dict[str, str]:
    """{everyday name: id} of the stocks (no funds); a name two stocks share is left out."""
    out, twice = {}, set()
    for r in index_rows:
        if r.get("t") == "ETF":
            continue
        n = plain_name(r.get("n") or "")
        if len(n) > 2:
            twice |= {n} if n in out else set()
            out[n] = r["id"]
    ids = {r["id"] for r in index_rows}
    return {**{n: i for n, i in out.items() if n not in twice}, **{n: i for n, i in EVERYDAY.items() if i in ids}}


def headline(x: dict, by_name: dict[str, str]) -> tuple[str | None, dict | None]:
    t = re.sub(r"\s+", " ", x["title"]).strip()
    m = H_TARGET.match(t) or H_RATED.match(t)
    if not m:
        return None, None
    g = m.groupdict()
    firm, verb, name = (g["f1"], g["v1"], g["n1"]) if g["f1"] else (g["f2"], g["v2"], g["n2"])
    sid = by_name.get(plain_name(re.sub(r"\b(?:stock|shares|rating)\b", " ", name)))
    if not sid or not firm or len(firm) > 60:
        return None, None
    down, e = bool(re.match(rf"(?:{DOWN}|downgrade[sd])$", verb, re.I)), {"d": x["at"].date().isoformat(), "firm": firm.strip()}
    if "r1" in g:
        now = (g["r1"] or g["r2"] or "").strip().lower()
        return sid, {**e, **({"now": now} if rank(now) is not None and " from " not in t else {}), "k": "down" if down else "up", "u": x["url"]}
    to = next((v for v in m.groups()[::-1] if v and re.fullmatch(r"[\d,]+(?:\.\d+)?", v)), None)
    return sid, {**e, **({"to": _num(to)} if to else {}), "k": "cut" if down else "raise", "u": x["url"]}


# -------------------------------------------------------------------- keeping the list
PAGES, BACK_DAYS = 12, 15                         # pages of the first feed read at one visit at most; how far back a new list starts


def refresh(state: dict | None, http, index_rows: list[dict], now: datetime, pages: int = PAGES, each=None) -> dict:
    """Reads what both feeds have published since the last visit and returns the new list:
      names {id: [events, newest first]}, results {id: [day, link, day it was said]}, read {us|world: time of the last good reading},
      top: everything up to this time has been read, gap: [read up to, next page] when a long pause has not been caught up with yet.
    A feed that can't be read changes nothing but "failed". each(item, id, events, news): called for every article (for tests)."""
    s = {"version": 1, "names": {}, "results": {}, "read": {}, "failed": {}, **(state or {})}
    ours = {r["s"].replace(".", "-").upper(): r["id"] for r in index_rows if r["m"] == "US"}
    today, iso = now.date(), lambda t: t.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")      # noqa: E731
    top = when(s.get("top") or "") or now - timedelta(days=BACK_DAYS)

    def page(n: int):
        raw = http.get(FEED if n == 1 else f"{FEED}?paged={n}", cache=False, timeout=60, retries=1)
        rows = items(raw.decode("utf-8", "replace")) if raw else []
        for x in rows:
            sid, ev, news, res = article(x, ours)
            if each:
                each(x, sid, ev, news)
            if sid and ev:
                merge(s["names"], sid, ev, today)
            if sid and res and (s["results"].get(sid) or ["", "", ""])[2] <= x["at"].date().isoformat():
                s["results"][sid] = [res.isoformat(), x["url"], x["at"].date().isoformat()]
        return rows

    def back(n: int, until: datetime, left: int) -> tuple[int | None, int]:
        """From page n back to a time already read: (page to go on with next time or None when done, pages still allowed)."""
        while left > 0:
            rows, left = page(n), left - 1
            if not rows or min(x["at"] for x in rows) <= until:
                return (None if rows else n), left
            n += 1
        return n, left

    first = page(1)
    if first:
        newest, oldest = max(x["at"] for x in first), min(x["at"] for x in first)
        gap, left = s.get("gap"), pages - 1
        if oldest > top:
            n, left = back(2, top, left)
            if n:
                gap = [iso(top) if not gap else min(gap[0], iso(top)), n]
        if gap and left > 0:
            n, left = back(gap[1], when(gap[0]), left)
            gap = [gap[0], n] if n else None
        s["gap"], s["top"] = gap, iso(max(newest, top))
        s["read"]["us"] = iso(now)
        s["failed"].pop("us", None)
    else:
        s["failed"]["us"] = iso(now)
    raw = http.get(ANALYST_FEED, cache=False, timeout=30, retries=1)
    rows = items(raw.decode("utf-8", "replace")) if raw else []
    if rows:
        by = names(index_rows)
        for x in rows:
            sid, e = headline(x, by)
            if sid:
                merge(s["names"], sid, [e], today)
        s["read"]["world"] = iso(now)
        s["failed"].pop("world", None)
    else:
        s["failed"]["world"] = iso(now)
    for sid in list(s["names"]):                                  # drops what has become old
        merge(s["names"], sid, [], today)
    s["results"] = {k: v for k, v in s["results"].items() if v[0] >= today.isoformat()}
    return s
