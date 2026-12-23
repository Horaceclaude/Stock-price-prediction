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
    ("recall", r"\brecall(?:s|ed|ing)?\b(?! (?:that|how|when|the (?:days|time)))", None),
    ("breach", r"\b(?:data breach|cyber[- ]?attack|cyber[- ]?incident|ransomware|hackers?|hacked|security breach)\b", r"\b(?:its|the company|company['’]s|disclosed|confirmed|suffered|hit|stolen|exposed|affected|victim)\b"),
    ("refused", r"\b(?:FDA|EMA|regulators?)\b", r"\b(?:reject(?:s|ed)|declin(?:es|ed) to approve|refus(?:es|ed)|complete response letter|clinical hold|extend(?:s|ed) (?:the|its) review|delay(?:s|ed)|pushed back)\b"),
    ("trial", r"\b(?:trial|study|drug|phase (?:[123]|I{1,3}))\b", r"\b(?:failed|fails|did not meet|didn['’]t meet|missed (?:its|the) (?:primary|main)|halt(?:s|ed)|stopp(?:ed|ing) (?:the|its)|discontinu\w+|patient deaths?|died)\b"),
    ("outlook", r"\b(?:guidance|outlook|forecasts?|targets? for (?:20\d\d|the year)|profit warning)\b",
                r"(?:\b(?:cut|cuts|lower(?:s|ed)|slash(?:es|ed)|trim(?:s|med)|reduc(?:es|ed)|withdr(?:aws|ew)|suspend(?:s|ed)|warn(?:s|ed)|disappoint\w*|weak|soft)\b|\bprofit warning\b)"),
    ("books", r"\b(?:restat(?:es?|ed|ement of)|accounting (?:irregularit\w+|errors?|probe|issues)|auditor (?:resign\w*|quits?)|material weakness|should no longer be relied)\b", None),
    ("insolvent", r"\b(?:bankruptcy|chapter 11|going concern|insolven\w+|default(?:s|ed) on|delist(?:s|ed|ing) (?:notice|warning|risk))\b", None),
    ("boss", r"\b(?:CEO|CFO|chief executive|chief financial officer)\b", r"\b(?:resign(?:s|ed|ation)|steps? down|stepping down|ousted|fired|abrupt\w*|unexpected(?:ly)? (?:depart\w*|leav\w*))\b"),
    ("short", r"\bshort[- ]?sellers?\b", r"\b(?:report|alleg\w+|accus\w+|claims?)\b"),
]
DANGERS = [(k, re.compile(a, re.I if k != "probe" else 0), re.compile(b, re.I) if b else None) for k, a, b in DANGERS]
# Not a danger: law firms looking for clients, analysts' own forecasts, news on other companies or whole industries, and things that ended well
ADVERT = re.compile(r"\b(?:law firms?|class[- ]action|lead[- ]plaintiff|shareholder (?:alert|rights|investigation)|investors? (?:alert|who (?:lost|purchased|bought))|on behalf of (?:investors|shareholders)|securities (?:class|fraud) (?:action|lawsuit|class)|"
                    r"Pomerantz|Rosen|Levi & Korsinsky|Bronstein|Hagens Berman|Robbins|Kessler Topaz|Johnson Fistel|Glancy|Faruqi|Schall|Bragar|Kirby McInerney|Portnoy|Kahn Swick|Halper Sadeh|Berger Montague|DJS Law|Gross Law|LLP)\b", re.I)
ANALYST = re.compile(r"\b(?:analysts?|price targets?|price objectives?|target prices?|EPS (?:estimates?|forecasts?)|consensus|Zacks|Weiss|brokerages?|Research (?:cut|lowered|reduced|raised)|Trefis|valuation)\b", re.I)
OTHERS = re.compile(r"\b(?:sector[- ]wide|industry[- ]wide|broad(?:er|ly)?|peers?|rivals?|competitors?|tech stocks|(?:chip|bank|energy|retail) stocks|stocks? (?:fell|slid|dropped) (?:alongside|along with|with))\b", re.I)
FINE = re.compile(r"\b(?:dismiss(?:es|ed)|drop(?:s|ped) (?:the|its) (?:case|probe|investigation|lawsuit)|clear(?:s|ed) (?:of|the)|ends? (?:the|its) (?:probe|investigation)|closed (?:the|its) (?:probe|investigation)|won (?:the|its|a) (?:case|appeal|lawsuit)|"
                  r"approv(?:es|ed|al)|lift(?:s|ed) (?:the|its) (?:hold|ban)|rais(?:es|ed) (?:its|the|full[- ]year)|settle(?:s|d|ment))\b", re.I)


def danger(text: str) -> str | None:
    """The kind of danger one or two sentences of news tell of, or None."""
    if ADVERT.search(text) or FINE.search(text):
        return None
    for k, a, b in DANGERS:
        if a.search(text) and (b is None or b.search(text)) and not (k in ("outlook", "short", "boss") and ANALYST.search(text)) and not (k in ("outlook", "probe") and OTHERS.search(text)):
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
    news = []
    for p in NEWS_ITEM.split(x["text"])[1:]:
        p = " ".join(re.split(r"(?<=[a-z0-9)”\"%])\. (?=[A-Z])", p)[:2]).strip()[:400]
        news.append(p)
        k = danger(p)
        if k:
            out.append({"d": pub.isoformat(), "k": k, "t": p if len(p) <= 220 else p[:220].rsplit(" ", 1)[0] + " …", "u": x["url"]})
    return sid, out, news, results_day(x["text"], pub)


def same(a: dict, b: dict) -> bool:
    """Two reports of one action: same firm, same kind and same new target within a week (articles differ by a day now and then)."""
    f = lambda e: re.sub(r"\W|&|company|group|corporation|corp|inc|securities|capital markets", "", e["firm"].lower())[:8]      # noqa: E731
    near = abs((date.fromisoformat(a["d"]) - date.fromisoformat(b["d"])).days) <= 7
    if "firm" not in a or "firm" not in b:
        return a["k"] == b["k"]                                    # the same danger is told for days: the first day counts
    return near and f(a) == f(b) and a["k"] == b["k"] and a.get("to") == b.get("to")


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
        elif "firm" not in e and e["d"] < old["d"]:
            old.update(e)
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
