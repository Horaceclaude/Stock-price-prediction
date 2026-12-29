"""Expert videos: which stocks and ETFs well-known professional YouTube channels talked about, in what tone, and
what happened to those prices afterward.

Rule-based, no AI: it reads only each video's title and description (from YouTube's public feeds). A security is
recognized by its everyday or legal name, or by an explicit ticker ($NVDA, NYSE: XOM, (MSFT), 0700.HK). The tone is
read from the sentence that mentions it: advice words (buy, undervalued, top pick / sell, overvalued, avoid), with
negations ("not a buy") flipped and questions kept as questions. A stated value ("worth $650") is compared with
today's price. Chinese titles and descriptions (Hong Kong channels) are read the same way: HKEX's official Chinese
names and the usual press nicknames, Cantonese/Chinese advice words (推介, 增持 / 看淡, 減持), negation (唔好買) and
question words (點睇, 邊隻). Every mention is archived, so each channel's record (how the stocks it sounded positive or negative
about did against the market afterward) builds up night after night."""
from __future__ import annotations

import logging
import math
import re
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from .. import config
from ..data import hkex as HKX
from ..data import news as NEWS
from ..data import youtube as YT
from ..headlines import FIRM, KEYS
from ..names import (  # noqa: F401  (some only for the tests)
    CJK, HAS_CJK, build_aliases, find_mentions, is_affiliation, is_figure_of_speech, norm, person_of,
)

log = logging.getLogger(__name__)
RECENT_DAYS = 30           # "recent mentions" window for the lists
HORIZONS = {"1m": 21, "3m": 63}  # trading days after a mention used for the record
WAIT_DAYS = 21             # trading days a call with a condition ("buy below $430") is given to reach its price
MIN_CASES = 20             # with fewer finished cases only their number is published: no hit rate, no average (as MIN_N in site/metrics.js)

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
POS_ZH_RE = [re.compile(p) for p in POS_ZH]
NEG_ZH_RE = [re.compile(p) for p in NEG_ZH]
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


def tone(sentence: str) -> str:
    """positive / negative / mixed / question / neutral, from advice words in one sentence (or clause). Whether it is a
    recommendation of one share is decided by call_on."""
    s = re.sub(r"#\w+", " ", norm(sentence)).strip()    # hashtags such as '#shorts' are not advice
    if "?" in s or HEDGE.search(s) or ZH_HEDGE.search(s):
        return "question"
    pos = neg = 0
    for rx, sign in [(r, 1) for r in POS_RE] + [(r, -1) for r in NEG_RE]:
        for m in rx.finditer(s):
            flip = NEGATION.search(s[:m.start()]) is not None
            if (sign > 0) != flip:
                pos += 1
            else:
                neg += 1
    for rx, sign in [(r, 1) for r in POS_ZH_RE] + [(r, -1) for r in NEG_ZH_RE]:
        for m in rx.finditer(s):
            flip = ZH_NEGATION.search(s[max(0, m.start() - 2):m.start()]) is not None
            if (sign > 0) != flip:
                pos += 1
            else:
                neg += 1
    if pos and neg:
        return "mixed"
    return "positive" if pos else "negative" if neg else "neutral"


# ---------------------------------------------------------------------------------------------- is it a call?
# Only two things count as "buy" or "sell": a rating or plain advice for that very share, and a price target (or fair value) for one
# share of it. The words must stand in the right place around the name: "Vietnam will buy 20 Boeing jets", "Amazon's chip buying",
# "Google outperforms OpenAI", "fees fall short", "a deal valued at $6.8 billion" and a credit rating say nothing about the share. For
# that, the company's name is replaced by § and the names of others by ¤ (see marked). In doubt it is only a mention.
_X = r"§(?:['’]s?)?(?:\s+(?:stock|shares?|adrs?|common stock))?"
_BUY = r"(?:strong[- ]|conviction[- ])?buy|outperform|overweight|accumulate"
_SELL = r"(?:strong[- ])?sell|underperform|underweight|reduce"
_HOLD = r"hold|neutral|equal[- ]?weight|(?:market|sector|peer)[- ]perform|in[- ]line|sector[- ]weight"
_R = rf"[\"'“]?(?P<r>{_BUY}|{_SELL}|{_HOLD})\b[\"'”]?"
_STOP = (r"(?=\s*(?:$|[.,;:!?|)\]—–\-…]|(?:from|at|on|by|as|after|with|for|and|or|citing|saying|says|amid|ahead|because|but|rating|recommendation|"
         r"call|even|despite|while|before|over|this|now|today|here|again|under|below|until|into|instead|when|if|in)\b))")
_BE = r"(?:(?:was|were|is|are|got|gets|has|have|been|just|also|being)\s+){0,3}"
_OLD_NEW = r"(?:upgrad|downgrad|rais|cut|lower|mov|lift|bump|boost|slash|switch|chang)\w*"
CALLS = [re.compile(p, re.I) for p in (
    # "upgrades § to overweight", "raised his recommendation on § to overweight"
    rf"\b(?P<w>{_OLD_NEW})\s+(?:(?:his|her|its|the|their)\s+)?(?:(?:rating|recommendation|view|stance|call|opinion|shares|stock)\s+(?:on|for|of)\s+)?{_X}[^.;¤§]{{0,50}}?\bto\s+(?:an?\s+)?{_R}{_STOP}",
    # "§ shares downgraded to underperform", "§ initiated at buy", "§ rated a buy"
    rf"{_X}\s+{_BE}(?P<w>upgraded?|downgraded?|raised|cut|lowered|lifted|moved|initiated|started|resumed|reiterated|maintained|kept|assumed)\b[^.;¤§]{{0,40}}?\b(?:to|at|with|as)\s+(?:an?\s+)?{_R}{_STOP}",
    rf"{_X}[^.;¤§]{{0,40}}?\b(?P<w>(?:up|down)grade)\s+to\s+(?:an?\s+)?{_R}{_STOP}",
    rf"{_X}\s+{_BE}(?P<w>rated)\s+(?:an?\s+)?{_R}{_STOP}",
    # "rates § a buy", "starts coverage of § with overweight"
    rf"\b(?P<w>(?:initiat|start|begin|began|launch|resum|assum|reiterat|maintain|keep|kept|rate|rating|reaffirm|repeat)\w*)\s+(?:coverage\s+(?:of|on)\s+)?{_X}[^.;¤§]{{0,40}}?\s(?:(?:at|with|as)\s+)?(?:an?\s+|its\s+|their\s+)?{_R}{_STOP}",
    # "reiterates outperform on §", "a buy rating for §", "§ gets a buy rating"
    rf"\b(?P<w>(?:initiat|start|reiterat|maintain|keep|kept|repeat|reaffirm|assign|issu)\w*)\s+(?:coverage\s+with\s+)?(?:an?\s+|its\s+|their\s+|the\s+)?{_R}(?:\s+(?:rating|recommendation|call))?\s+(?:on|for)\s+(?:shares\s+of\s+)?{_X}",
    rf"{_R}\s+(?:rating|recommendation|call)\s+(?:on|for)\s+(?:shares\s+of\s+)?{_X}",
    rf"{_X}\s+(?:\w+\s+){{0,4}}{_R}\s+(?:rating|recommendation)\b",
    # "why § is still a buy", "§ is not a buy"
    rf"{_X}\s*(?:\s(?:is|are|remains?|stays?|looks\s+like|still)|['’]s)(?:n['’]t|\s+not|\s+no\s+longer)?\s+(?:(?:still|now|also|clearly|definitely|currently|again|really|yet)\s+)*(?:an?\s+|our\s+|his\s+|their\s+|its\s+)?{_R}{_STOP}",
    rf"{_X}\s*[:–-]\s*(?:an?\s+)?(?P<r>(?:strong\s+)?(?:buy|sell))(?=\s*(?:$|[.,;!|]))",
    # "upgrades §, citing …", "§ downgraded by …": the new rating isn't said
    rf"\b(?P<up>(?:up|down)grad(?:e|es|ed|ing))\s+(?:shares\s+of\s+)?{_X}(?=\s*(?:$|[.,;:!|])|\s+(?:on|after|as|from|by|citing|saying|amid|ahead|because|again|for|and)\b)",
    rf"{_X}\s+{_BE}(?P<up>(?:up|down)graded)(?=\s*(?:$|[.,;:!|])|\s+(?:by|on|after|as|at|amid)\b)",
    # "he would rather buy §", "we are selling §", "Buy § now", "§ is worth buying"
    rf"\b(?:we|i|you|he|she|they|investors)(?:['’]d|\s+would|\s+should)(?:n['’]t|\s+not|\s+never)?\s+(?:(?:still|rather|also|be|now|really|definitely|probably)\s+)*(?P<v>buy|buying|own|sell|selling|avoid|avoiding|short|add\s+to|trim)\s+(?:more\s+|some\s+)?(?:shares\s+of\s+)?{_X}{_STOP}",
    rf"\b(?:we|i)(?:['’]re|\s+are|['’]m|\s+am)(?:\s+not)?\s+(?:(?:still|also|now)\s+)*(?P<v>buying|selling|avoiding|shorting|adding\s+to|trimming)\s+(?:more\s+|some\s+)?(?:shares\s+of\s+)?{_X}{_STOP}",
    rf"(?:^|[:|!]\s*)(?P<v>buy|sell|avoid)\s+{_X}{_STOP}",
    rf"{_X}\s+(?:is|are|looks?)(?:n['’]t|\s+not)?\s+(?P<v>worth\s+(?:buying|owning))\b",
    # "stocks to buy: §, ¤", "names § its top pick", "top picks include §"
    rf"\b(?:stocks?|shares|names|etfs?)\s+to\s+(?P<v>buy|sell|avoid)\b[^.?!]{{0,40}}?:[^.?!]{{0,160}}?§",
    rf"\b(?P<v>top\s+(?:stock\s+)?picks?)\b[^.?!]{{0,30}}?(?::|\b(?:is|are|includes?)\b)[^.?!]{{0,120}}?§",
    rf"{_X}\s+(?:\w+['’]?s?\s+){{0,5}}[\"'“‘]?(?P<v>top\s+(?:stock\s+)?pick)\b",
    # "§ looks overvalued"
    rf"{_X}\s+(?:(?:is|are|looks?|appears?|seems?|remains?|still|now|also|very|deeply|significantly|slightly|modestly|really|\d+%)\s+){{1,4}}(?P<v>undervalued|overvalued)\b",
)]
_NO = re.compile(r"n['’]t\b|\b(?:not|no longer|never)\b", re.I)
_LOST = re.compile(r"\b(?:drop(?:s|ped)?|remov\w+|los(?:es|t)|replac\w+|former|pull(?:s|ed)?)\b", re.I)      # "drops § as top pick"
# a credit rating is about the bonds, not the shares
CREDIT = re.compile(r"\b(?:moody['’]?s|fitch|s&p(?:['’]s)?(?!\s*500)|credit|debt|bonds?|junk|sovereign|rating agency|investment[- ]grade)\b", re.I)
_BAD = re.compile(r"(?:strong[- ])?sell(?:ing)?|underperform|underweight|reduce|avoid(?:ing)?|short(?:ing)?|trim(?:ming)?|overvalued|downgrad\w+", re.I)
# Chinese, in the part of the sentence that names the share. Left out: views and watch lists (看好, 看淡, 可留意, 小心), "keep it" (續持), a stop-loss price
# (止蝕), and 首望 / 上望 ("first target"): they announce a price target, which counts like every other one only 10% or more away (see verdict)
CALL_ZH = re.compile("(?P<buy>推介|首選|心水|買入|吸納|低吸|增持|跑贏|值博|撈底|加倉|上車|可追|可吸|可買|可博)|(?P<sell>沽出|減持|跑輸|避開|減磅|沽貨|走貨|不宜(?:沾|追|買|吸|入|博|持))")
OWNER_ZH = re.compile("股東|主席|董事|高管|行政總裁|創辦人|北水|南下|機構|基金|公司")                                      # "大股東增持": somebody's trade, not advice


def marked(s: str, mine: list[tuple[int, int]], others: list[tuple[int, int]] = ()) -> str:
    """The sentence with § for the company and ¤ for the others: '§ (NVDA)' is one name."""
    out, at = "", 0
    for a, b, c in sorted([(a, b, "§") for a, b in mine] + [(a, b, "¤") for a, b in others]):
        if a >= at:
            out, at = out + s[at:a] + c, b
    t = out + s[at:]
    t = re.sub(r"([§¤])(\s*(?:,\s*)?\(?\s*(?:(?:NYSE|NASDAQ|HKEX|US|HK)\s*[:.]\s*)?\1\s*\)?)+", r"\1", t, flags=re.I)
    return re.sub(r"([§¤])\s*\((?:(?:NYSE|NASDAQ|HKEX|US|HK)\s*[:.]\s*)?[A-Z0-9.]{1,6}\)", r"\1", t, flags=re.I)


def call_on(sentence: str, clause: str = "") -> tuple[str, list[str]]:
    """(positive / negative / mixed / hold / neutral, the words that say so) for the company marked § in the sentence (see marked). clause: the
    part of the sentence around it, for Chinese."""
    if "?" in sentence or HEDGE.search(sentence) or ZH_HEDGE.search(clause) or _LATER.search(sentence):
        return "neutral", []
    good = bad = hold = 0
    said: list[str] = []
    credit = CREDIT.search(sentence)
    for rx in CALLS:
        for m in rx.finditer(sentence):
            g = m.groupdict()
            if g.get("up") and credit or (g.get("v") or "").lower().startswith("top") and _LOST.search(sentence):
                continue
            word = g.get("r") or g.get("up") or g.get("v")
            no = _NO.search(m.group(0)) or NEGATION.search(sentence[:m.start()])
            if re.fullmatch(_HOLD, word, re.I):
                hold += 1
            elif _BAD.fullmatch(word):
                bad += not no
                if no:
                    continue
            elif no:
                bad += 1
            else:
                good += 1
            said += [w for w in (g.get("w"), word) if w and w not in said]
    for m in CALL_ZH.finditer(clause) if clause and not OWNER_ZH.search(clause) else ():
        no = ZH_NEGATION.search(clause[max(0, m.start() - 2):m.start()])
        if m.group("buy"):
            good, bad = good + (not no), bad + bool(no)
        elif not no:
            bad += 1
        said.append(m.group(0))
    if hold:                                                                     # "downgraded to hold" is no advice to sell
        return "hold", []
    if not good and not bad:
        return "neutral", []
    return "mixed" if good and bad else "positive" if good else "negative", said[:4]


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


_USD = r"(?:US)?\$\s?(?P<n>\d[\d,]*(?:\.\d+)?)\s*(?P<u>trillion|billion|million|tn|bn|t|b|m)?\b"
_TARGET = r"(?:price[\s-]targets?|target[\s-]prices?|price[\s-]objective|fair[\s-]value(?:\s+estimate)?)"
_LATER = re.compile(r"\bby (?:the end of )?20[3-9]\d|\bin (?:\d+|five|ten|three) years|\b(?:years|decades?) ago\b", re.I)             # a dream for 2035 or a view from long ago
VALUE_FAR = 4.0                                                                                              # more than 4 times today's price, or less than a quarter: read wrongly


def stated_value(sentence: str, name: str = r"[\w&.]+(?:['’]s)?(?:\s+(?:stock|shares?))?", tied: bool = False) -> tuple[float, bool] | None:
    """What one share is worth, or the whole company (True), as the expert says it: ('worth $650' -> (650, False)). name: how the company is written; with
    the mark § only a value of the company itself counts, not of a part of it, an order or a stake. tied: other companies are named too, so
    the value must stand right beside this one."""
    if _LATER.search(sentence):
        return None
    near = rf"(?:{name}|\b(?:the|its|his|her|their|our|a|new|median|average|consensus|street-high|12-month|rais\w+|lift\w*|hik\w+|boost\w*|cut\w*|lower\w*|trim\w*|slash\w*|set\w*|and|with|keep\w*|maintain\w*))\s+(?:12-month\s+)?"
    for p in (rf"(?:^|{near}){_TARGET}(?:\s+(?:on|for|of)\s+{name})?(?:\s+(?:by|from)\s+\$[\d,.]+)?(?:\s+(?:is|was|to|of|at|raised|lifted|cut|lowered|increased|hiked|set|now|up|down|about|around)){{0,4}}\s*{_USD}",
              rf"{_USD}\s+(?:per[\s-]share\s+)?(?:12-month\s+)?{_TARGET}\b(?!\s+(?:on|for|of)\s+(?!{name}|(?:the\s+)?(?:stock|shares)|it\b))",
              rf"(?<!\bhis )(?<!\bher )(?<!\btheir )(?<!\bof ){name}\s+(?:(?:is|are|could|may|might|should|be|really|only|actually|probably|just)\s+){{0,4}}worth\s+(?:(?:about|around|at\s+least|only|just|nearly|over)\s+)?{_USD}",
              rf"\b(?:i|we|he|she)\s+valued?\s+(?:{name}|it|the\s+(?:company|stock|shares))\s+at\s+{_USD}"):
        m = re.search(p, sentence, re.I)
        if m and (not tied or "§" in m.group(0)):
            sc = (m.group("u") or "").lower()
            v = float(m.group("n").replace(",", ""))
            return (v * SCALE[sc], True) if sc in SCALE else (v, False)
    return None


_CHANGED = {1: re.compile(rf"\b(?:cut|lower|slash|trim|reduc)\w*\b[^.;]{{0,40}}?{_TARGET}|{_TARGET}\s+(?:\w+\s+){{0,2}}(?:cut|lowered|slashed|trimmed|reduced)\b", re.I),
            -1: re.compile(rf"\b(?:rais|lift|hik|boost|increas)\w*\b[^.;]{{0,40}}?{_TARGET}|{_TARGET}\s+(?:\w+\s+){{0,2}}(?:raised|lifted|hiked|boosted|increased)\b", re.I)}


def expert_value(s: str, t: str, p: dict, alone: bool = True) -> dict | None:
    """The price target or value in one sentence (s as written, t marked, alone: no other company it could be about) against tonight's price p; None: nothing usable."""
    if "?" in s or HEDGE.search(s):
        return None
    val, zval = stated_value(t, _X, not alone), stated_value_zh(s) if alone and HAS_CJK.search(s) else None
    if val:
        stated, whole = val
        ref = p.get("market_cap") if whole else (p.get("price") if p.get("market") == "US" else None)
    elif zval:                                    # a Chinese target price is Hong Kong dollars per share
        stated, whole = zval, False
        ref = p.get("price") if p.get("market") == "HK" and p.get("currency") in ("HKD", None) else None
    else:
        return None
    if not ref or ref <= 0 or not 1 / VALUE_FAR <= stated / ref <= VALUE_FAR:
        return None
    return {"stated": stated, "whole_company": whole, "upside": stated / ref - 1}


def verdict(call: str, value: dict | None) -> str:
    """The advice in words and the price target together: a target at least 10% away counts; when they contradict each other it is mixed."""
    far = "" if value is None or value["upside"] is None or abs(value["upside"]) < 0.10 else "positive" if value["upside"] > 0 else "negative"
    if call == "hold":
        return "neutral"
    if call == "neutral" or not far:
        return far or call
    return call if call == far else "mixed"


# ---------------------------------------------------------------------------------------------- "buy, but only at this price"
# "待430美元以下買入" (wait, buy below $430) is advice to buy at 430, not at today's 500. Read only in a sentence that already is a call to buy:
# the price must stand in the same phrase as a word for buying and a word for the condition; targets, stops and support levels are no entry prices.
_ZNUM = r"(\d+(?:\.\d+)?)(?:\s*[-–—~至到]\s*(\d+(?:\.\d+)?))?\s*(美元|美金|港?元|港幣|蚊)"
_ZNOT = re.compile(r"(?:目標價?|首望|上望|下望|望|睇|料可達|可達|止蝕|支持|阻力|跌穿|失守|見)\D{0,3}$")
_ZBUY = re.compile(r"買|吸|博|撈|追|入貨|入場|入市|部署|上車")
_ZUP = re.compile(r"(?:突破|升穿|升破|企穩|站穩|高於)\D{0,3}$")
_ZWAIT = re.compile(r"(?:待|候|等(?:到|回|跌|突|升)?|宜|買入價?|回至|回落|跌至|低於|吸納價?)\D{0,3}$")
_ZNEAR = re.compile(r"^\s*(?:以下|之下|樓下|邊|邉|附近|左右|或以下)")
_ENTRY = re.compile(r"\b(?:buy|buying|add(?:ing)?|own|accumulate|get\s+in|enter|interested|wait(?:ing)?)\b[^.;¤$]{0,60}?\b(?:(?P<up>(?:breaks?|closes?|moves?|clears?)\s+(?:out\s+)?(?:above|over|through))|"
                    r"(?P<down>below|under|at\s+or\s+below|at(?=\s+(?:(?:about|around)\s+)?(?:US)?\$\s?\d[\d,.]*\s+or\s+(?:below|lower|less|under|cheaper|better)\b)|less\s+than|(?:falls?|drops?|dips?|declines?|retreats?|pulls?\s+back|pullbacks?|gets?|goes|down|back|closer)\s+to(?:ward)?|only\s+at|wait(?:ing)?\s+for))\s+"
                    r"(?:(?:about|around|near|the)\s+)?(?:US)?\$\s?(?P<n>\d[\d,]*(?:\.\d+)?)(?:\s*(?:-|–|to)\s*\$?(?P<n2>\d[\d,]*(?:\.\d+)?))?(?!\s*(?:trillion|billion|million|tn|bn|[tbm]\b))", re.I)

# Between "buy" and the price these words say that it is no condition: a stop, advice to sell, a forecast, "even if", something that has happened already
# ("after its fall to $175", but not "after it falls to $150"), or the price of something else ("if oil drops to $60")
_ITSELF = r"(?:the\s+)?(?:it|they|§|stock|shares?|price|name)"
_ENOT = re.compile(r"\b(?:stop(?:s|-?\s?loss)?|sell|selling|sold|exit|(?:get|getting)\s+out|bail|trim|cut|even|since|(?<!wait\s)before|worst|support\s+(?:is|sits|lies|at)|despite|although|though|because|following|which|now\s+that|target(?:s|ing)?|"
                   r"will|could|might|may|can|going|expect(?:s|ed|ing)?|(?:it|they|stock|shares?|price|and)\s+should|oil|crude|brent|wti|gold|silver|copper|gas|bitcoin|btc|"
                   r"(?<!soon\s)as(?!\s+soon)|after(?!\s+(?:" + _ITSELF + r"\s*$|an?\s+(?!\S*%)))|"
                   r"(?:if|when|once|until|unless|with)\s+(?!(?:the\s+)?(?:it|its|they|§|stock|shares?|price|name|we|you|i)\b|§|(?:falls?|drops?|dips?|breaks?|closes?|below|under|above|at|down)\b))", re.I)


def only_if(t: str, clause: str, p: dict) -> str:
    """The condition of a call to buy: "<=430" (at 430 or less), ">=82.5" (once it is at 82.5 or more), "" without one. t: the marked sentence;
    clause: the part of a Chinese sentence about this share. A range counts with its upper end. A price more than 4 times away is misread."""
    price, hk = p.get("price"), p.get("market") == "HK"
    fits = lambda x: not price or 1 / VALUE_FAR <= x / price <= VALUE_FAR  # noqa: E731
    for phrase in re.split(r"[\s;；]+(?![-–—\d])", clause):
        for m in re.finditer(_ZNUM, phrase):
            before, after = phrase[:m.start()], phrase[m.end():]
            if hk != (m.group(3) not in ("美元", "美金")) or _ZNOT.search(before) or not _ZBUY.search(phrase):
                continue
            lo, hi = float(m.group(1)), float(m.group(2) or m.group(1))
            if _ZUP.search(before) or after.startswith("以上"):
                op, x = ">=", min(lo, hi)
            elif _ZWAIT.search(before) or _ZNEAR.search(after):
                op, x = "<=", max(lo, hi)
            else:
                continue
            if fits(x):
                return f"{op}{x:g}"
    for m in _ENTRY.finditer(t) if "§" in t and not hk else ():
        gap = t[m.start():m.start("up") if m.group("up") else m.start("down")]
        if _ENOT.search(gap) or (re.search(r"\b(?:to|for\s+an?)\s*$", gap) and not re.search(r"\bwait", gap, re.I)) or (t[m.end() - 1] != "," and re.match(r"\s*(?:as\s+(?:a|the|your|my)\s+)?stop\b", t[m.end():], re.I)):
            continue
        ns = [float(x.replace(",", "")) for x in (m.group("n"), m.group("n2")) if x]
        x = min(ns) if m.group("up") else max(ns)
        if fits(x):
            return f"{'>=' if m.group('up') else '<='}{x:g}"
    return ""


def condition_met(cond, price) -> bool:
    """Is the price where the expert would buy? True without a condition."""
    if not isinstance(cond, str) or cond[:2] not in ("<=", ">="):
        return True
    x = float(cond[2:])
    return bool(price) and (price <= x if cond[0] == "<" else price >= x)


def tone_now(t: str, cond, price) -> str:
    """A buy with a condition that isn't met tonight is no advice to buy tonight."""
    return "conditional" if t == "positive" and not condition_met(cond, price) else t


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


def read_mention(s: str, sid: str, named: list[tuple[str, int, int]], p: dict, alone: bool = True, then: float | None = None) -> dict:
    """What one sentence says about one of the companies it names: {tone, words, value, only_if}. alone: no other company it could be about, so a
    price target is this one's. then: how far the value was from the price on the night it was read (from the archive)."""
    mine = [(a, b) for i, a, b in named if i == sid]
    if not mine:
        return {"tone": "neutral", "words": [], "value": None, "only_if": ""}
    t = marked(s, mine, [(x, y) for i, x, y in named if i != sid])
    value = expert_value(s, t, p, alone)
    if then is not None:
        value = {**value, "upside": then if then == then else None} if value else None              # None: that night's distance isn't known
    if person_of(s, *mine[0]):
        return {"tone": verdict("neutral", value), "words": [], "value": value, "only_if": ""}
    parts = []
    for a, b in mine:
        code = re.match(r"[A-Z]?\s*\([^()]{1,15}\)", s[b:])              # 'Palo Alto Networks(US.PANW)待430美元以下買入', '太古A(00019)可續持'
        parts.append(clause_at(s, a, b + (code.end() if code else 0)))
    if value and value["upside"] and _CHANGED[1 if value["upside"] > 0 else -1].search(s):                  # a target that was cut but is still above the price: only a rating beside it says which way
        call, words = call_on(t)
        return {"tone": "neutral" if call == "hold" else call, "words": words, "value": value, "only_if": only_if(t, "", p) if call == "positive" else ""}
    zh = " ; ".join(dict.fromkeys(x for x in parts if HAS_CJK.search(x)))
    call, words = call_on(t, zh)
    final = verdict(call, value)
    return {"tone": "question" if final == "neutral" and any(tone(x) == "question" for x in parts) else final, "words": words, "value": value,
            "only_if": only_if(t, zh, p) if final == "positive" and call == "positive" else ""}


def analyze_video(v: dict, al: dict, self_ids: set[str], prices: dict) -> dict:
    """Mentions in one video or article: {id: {tone, evidence, in_title, value, words, only_if}}. Sponsored videos are skipped, and so are ETFs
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
        first = {}
        for sid, a, b in ms:
            first.setdefault(sid, (a, b))
        for sid, span in first.items():
            r = read_mention(s, sid, [(i, a, b) for i, a, b in named if i != sid or (i, a, b) in ms], prices.get(sid) or {}, len(first) == 1)
            t = r["tone"]
            rec = found.setdefault(sid, {"only_if": "", "tones": [], "evidence": None, "in_title": False, "value": None})
            rec["tones"].append((t, is_title))
            rec["in_title"] = rec["in_title"] or is_title
            rec["only_if"] = rec["only_if"] or r["only_if"]
            if r["value"] and rec["value"] is None:
                rec.update(value=r["value"], evidence=_window(s, *span, QUOTE_CHARS), words=r["words"], _ev_tone="value")        # the sentence with the value
            if rec.get("_ev_tone") != "value" and (rec["evidence"] is None or (
                    t in ("positive", "negative") and rec.get("_ev_tone") not in ("positive", "negative"))):
                rec.update(evidence=_window(s, *span, QUOTE_CHARS), words=r["words"], _ev_tone=t)
    out = {}
    for sid, rec in found.items():
        tt = [t for t, _ in rec["tones"]]
        title_t = [t for t, it in rec["tones"] if it]
        if rec["value"] is not None and abs(rec["value"]["upside"]) >= 0.10:
            final = next(t for t in tt if t in ("positive", "negative", "mixed", "neutral") and t != "neutral") if any(t in ("positive", "negative", "mixed") for t in tt) else "neutral"
        elif title_t and title_t[0] != "neutral":
            final = title_t[0]
        else:
            p, n = tt.count("positive"), tt.count("negative")
            final = "mixed" if p and n else "positive" if p else "negative" if n else (
                "question" if "question" in tt else "mixed" if "mixed" in tt else "neutral")
        out[sid] = {"tone": final, "evidence": rec["evidence"], "in_title": rec["in_title"], "value": rec["value"],
                    "words": rec.get("words") or [], "only_if": rec["only_if"] if final == "positive" else ""}
    return out


def recheck_calls(arch: pd.DataFrame, al: dict, prices: dict, tonight: bool = False) -> pd.DataFrame:
    """Archived calls of videos and articles that have left the feed are read again in their own stored words (quote and title), so the
    page never keeps a call that tonight's rules would not make (the record keeps the first reading, see first_reading). A stated value stays only
    when it is the share's. A condition is read once and then kept. The record judges a value by the price of the night it was read; tonight: by tonight's price, for the lists of the page, whose rule is
    "at least 10% from the current price"."""
    if not len(arch):
        return arch
    arch = arch.copy()
    for c in ("upside", "stated", "whole", "words", "only_if"):
        if c not in arch.columns:
            arch[c] = None
        arch[c] = arch[c].astype(object)
    up = pd.to_numeric(arch["upside"], errors="coerce")
    for i in arch.index[arch["tone"].isin(["positive", "negative", "mixed"]) | up.notna()]:
        sid = arch.at[i, "id"]
        if sid not in prices:
            continue                                   # not in tonight's universe: its history stays untouched
        best = None
        for text in (arch.at[i, "evidence"], arch.at[i, "title"]):
            if not isinstance(text, str) or not text:
                continue
            s = norm(text)
            named = find_mentions(s, al)
            r = read_mention(s, sid, named, prices[sid], then=None if tonight else float(up[i]))
            if best is None or (r["value"] or r["tone"] not in ("neutral", "question")) and not (best["value"] or best["tone"] not in ("neutral", "question")):
                best = r
        best = best or {"tone": "neutral", "words": [], "value": None, "only_if": ""}
        if not isinstance(arch.at[i, "only_if"], str):
            arch.at[i, "only_if"] = best["only_if"] or NO_CONDITION
        if best["value"] and best["value"]["upside"] is None and best["tone"] == "neutral":
            continue                                   # decided that night by a value it really states, before the distance was archived
        if best["value"] is None:
            arch.at[i, "upside"] = arch.at[i, "stated"] = arch.at[i, "whole"] = None
        elif tonight:
            arch.at[i, "upside"], arch.at[i, "stated"], arch.at[i, "whole"] = best["value"]["upside"], best["value"]["stated"], best["value"]["whole_company"]
        arch.at[i, "tone"], arch.at[i, "words"] = best["tone"], "|".join(best["words"])
    return arch


NO_CONDITION = "-"         # read, and there is none (an empty cell of the archive would mean: never read)
FIRST = ["tone0", "only_if", "ref", "ref_day"]


def first_reading(new: pd.DataFrame, old: pd.DataFrame, prices: dict) -> pd.DataFrame:
    """The record of a source must not change when the reading rules do: tone0 keeps how a call was read on its first night, and only_if its
    condition. ref and ref_day: a closing price and its day, so that a condition stays comparable after splits and dividends (see track_record).
    A video still in the feed is read again every night; its first reading comes from the archive (old). Rows from before December 29, 2026
    start with the reading they have now."""
    if not len(new):
        return new
    new = new.copy()
    before = {}
    if len(old) and "tone0" in old.columns:
        before = {(r.video_id, r.id): r for r in old[old["tone0"].notna()].itertuples(index=False)}
    for c in FIRST:
        new[c] = new[c].astype(object) if c in new.columns else None
    for i in new.index:
        was, p = before.get((new.at[i, "video_id"], new.at[i, "id"])), prices.get(new.at[i, "id"]) or {}
        for c in FIRST:
            if was is not None and pd.notna(getattr(was, c, None)):
                new.at[i, c] = getattr(was, c)
        if pd.isna(new.at[i, "tone0"]):
            new.at[i, "tone0"] = new.at[i, "tone"]
        if not new.at[i, "only_if"] or pd.isna(new.at[i, "only_if"]):
            new.at[i, "only_if"] = NO_CONDITION
        if pd.isna(new.at[i, "ref"]) and p.get("price") and p.get("price_date"):
            new.at[i, "ref"], new.at[i, "ref_day"] = float(p["price"]), str(p["price_date"])
    return new


def value_changed(t: str) -> bool:
    """Does the sentence (marked, see marked) say that the price target or fair value of § was raised or cut? In "why § is still a buy after we
    lowered its fair value, why we didn't change ours on ¤" it is that of the company named last before the words, or right after them."""
    if "?" in t or HEDGE.search(t):
        return False
    for rx in _CHANGED.values():
        for m in rx.finditer(t):
            after = re.match(r"(?:\s+estimates?)?\s+(?:on|for|of)\s+(?:shares\s+of\s+)?([§¤])", t[m.end():])
            inside = re.findall(r"[§¤]", m.group(0))
            whose = after.group(1) if after else inside[-1] if inside else next(iter(re.findall(r"[§¤]", t[:m.start()])[::-1]), "")
            if whose == "§":
                return True
    return False


def drop_outdated_values(rec: pd.DataFrame, al: dict) -> pd.DataFrame:
    """A source's older value of a share no longer counts when a newer quote of the same source says that it was changed, without the new
    number (Dec 14, 2026: "even after Morningstar lowered its fair value estimate"; its $650 of Dec 7 was still shown as +63%). A newsroom
    reports many analysts: there the newer quote must name the same firm."""
    if not len(rec) or "stated" not in rec.columns:
        return rec
    rec = rec.copy()
    text = {i: norm(e) if isinstance(e, str) else "" for i, e in rec["evidence"].items()}
    firms = lambda s: {k for m in re.finditer(FIRM, s) for k, v in zip(KEYS, m.groups()) if v}  # noqa: E731
    for (sid, _), g in rec.groupby(["id", "channel"]):
        if len(g) < 2 or not g["stated"].notna().any():
            continue
        named = {i: find_mentions(text[i], al) for i in g.index}
        mark = {i: marked(text[i], [(a, b) for k, a, b in named[i] if k == sid], [(a, b) for k, a, b in named[i] if k != sid]) for i in g.index}
        changes = [i for i in g.index if pd.isna(g.at[i, "stated"]) and value_changed(mark[i])]
        for i in g.index[g["stated"].notna()]:
            if any(g.at[j, "published"] > g.at[i, "published"] and (g.at[j, "kind"] != "news" or firms(text[i]) & firms(text[j])) for j in changes):
                words = read_mention(text[i], sid, named[i], {})                  # without a price: what its words alone say
                for c in ("upside", "stated", "whole"):
                    rec[c] = rec[c].astype(object)
                    rec.at[i, c] = None
                rec.at[i, "tone"], rec.at[i, "words"] = words["tone"], "|".join(words["words"])
    return rec


# ---------------------------------------------------------------------------------------------- record
def track_record(arch: pd.DataFrame, adj: dict, idx_level: dict, market_of: dict) -> dict:
    """For archived positive/negative mentions old enough: the stock's return minus the market's over 1 and 3 months,
    entering at the first close after the video was published. A call counts as it was read on its first night. "Buy below $430" enters at the
    first close that meets the condition within WAIT_DAYS trading days, and is no case when none does. Below MIN_CASES finished cases only their number is
    given: "100% right" out of 1 is luck, not a record."""
    rows = []
    for r in arch.itertuples(index=False):
        said = r.tone if pd.isna(getattr(r, "tone0", None)) else r.tone0
        if said not in ("positive", "negative"):
            continue
        s, m = adj.get(r.id), market_of.get(r.id)
        L = idx_level.get(m)
        if s is None or L is None or len(s) < 5:
            continue
        d0 = pd.Timestamp(r.published)
        pos = s.index.searchsorted(d0, side="right")
        if pos >= len(s):
            continue
        cond = getattr(r, "only_if", None)
        if said == "positive" and isinstance(cond, str) and cond != NO_CONDITION:
            ref, day = getattr(r, "ref", None), getattr(r, "ref_day", None)
            base = s.asof(pd.Timestamp(day)) if isinstance(day, str) and pd.notna(ref) else np.nan
            wait = [k for k in range(pos, min(pos + WAIT_DAYS, len(s))) if np.isfinite(base) and condition_met(cond, float(s.iloc[k] / base * float(ref)))]
            if not wait:
                continue
            pos = wait[0]
        kind = getattr(r, "kind", "video")
        rec = {"channel": r.channel, "tone": said, "kind": "news" if kind == "news" else "video"}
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
                e[k] = {"n": int(len(x))}
                if len(x) >= MIN_CASES:
                    hit = (x > 0).mean() if tn == "positive" else (x < 0).mean()
                    e[k].update(mean_excess=float(x.mean()), median_excess=float(x.median()), hit_rate=float(hit))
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
    with PRIOR_CALLS pseudo-calls at 50%), and how many of its calls have been checked. Below MIN_CASES: 50%, unproven."""
    e = (((record or {}).get(channel) or {}).get(tone) or {}).get(horizon) or {}
    n = int(e.get("n") or 0)
    if n < MIN_CASES:
        return 0.5, n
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
        proven += n >= MIN_CASES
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
    info = {r["id"]: {"symbol": r["symbol"], "name": r["name"], "market": r["market"], "price": r["price"], "price_date": r.get("price_date"),
                      "currency": r.get("currency"), "market_cap": r.get("market_cap"),
                      "rating": (r.get("scorecard") or {}).get("rating"), "score": (r.get("scorecard") or {}).get("score"),
                      "rating_growth": (r.get("scorecard_growth") or r.get("scorecard") or {}).get("rating"),
                      "score_growth": (r.get("scorecard_growth") or r.get("scorecard") or {}).get("score"),
                      "is_etf": bool(r.get("is_etf"))} for r in results}
    sym_to_id = {}
    for r in results:
        sym_to_id.setdefault(f"{r['market']}:{r['symbol']}", r["id"])
    channels, new_rows, fetched, self_by_channel = [], [], set(), {}

    def read(src: dict, vids: list[dict], kind: str) -> list[dict]:
        self_ids = {sym_to_id.get(t if ":" in t else f"US:{t}") for t in src.get("self", [])} - {None}
        self_by_channel[src["name"]] = self_ids
        items = []
        for v in vids:
            fetched.add(v["video_id"])
            ments = analyze_video(v, al, self_ids, info)
            items.append({"video_id": v["video_id"], "title": v["title"], "url": v["url"], "published": v["published"][:10],
                          "views": v.get("views"),
                          "mentions": [{"id": sid, "s": info[sid]["symbol"], "tone": tone_now(m["tone"], m["only_if"], info[sid]["price"])} for sid, m in ments.items()]})
            for sid, m in ments.items():
                new_rows.append({"video_id": v["video_id"], "channel": src["name"], "published": v["published"][:10],
                                 "id": sid, "tone": m["tone"], "in_title": m["in_title"],
                                 "upside": (m["value"] or {}).get("upside"), "stated": (m["value"] or {}).get("stated"),
                                 "whole": (m["value"] or {}).get("whole_company"), "title": v["title"][:200],
                                 "url": v["url"], "evidence": m["evidence"] or "", "kind": kind,
                                 "words": "|".join(m.get("words") or []), "only_if": m["only_if"]})
        return items

    fails = 0
    for ch in cfg.get("channels", []):
        vids = YT.fetch_channel(http, ch["id"]) if fails < 3 else []   # YouTube unreachable: don't keep trying
        fails = 0 if vids else fails + 1
        items = read(ch, vids, "video")
        channels.append({k: ch.get(k) for k in ("name", "id", "kind", "focus", "who", "why")} |
                        {"url": f"https://www.youtube.com/channel/{ch['id']}", "ok": bool(vids), "source": "youtube",
                         "domains": ["youtube.com"],
                         "videos": [{k: x[k] for k in ("video_id", "title", "url", "published", "views", "mentions")} for x in items[:8]]})
    # newsrooms: headlines and their own summaries from public feeds, read by the same rules
    try:
        ncfg = NEWS.load_feeds()
    except (OSError, ValueError):
        ncfg = {"feeds": []}
    news_cutoff = (today - timedelta(days=RECENT_DAYS)).isoformat()
    for fd in ncfg.get("feeds", []):
        vids = [v for v in NEWS.fetch_feed(http, fd) if v["published"] >= news_cutoff]
        items = read(fd, vids, "news")
        channels.append({k: fd.get(k) for k in ("name", "kind", "focus", "who", "why", "domains")} |
                        {"id": None, "url": fd["home"], "ok": bool(vids), "source": "news",
                         "videos": [{k: x[k] for k in ("video_id", "title", "url", "published", "views", "mentions")}
                                    for x in [i for i in items if i["mentions"]][:8]]})
    # archive (YouTube's feeds only hold the latest ~15 videos per channel, so history must be kept)
    folder = Path(store) / "experts"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / "mentions.csv.gz"
    old = everything = pd.read_csv(path) if path.exists() else pd.DataFrame()
    rechecked_out = 0
    if len(old):
        old = old[~old["video_id"].isin(fetched)]   # videos still in the feed were re-analyzed tonight
        known, seen, n0 = set(info), {}, len(old)
        if n0:
            old = old[[still_named(r, al, self_by_channel.get(r.channel, set()), known, seen)
                       for r in old.itertuples(index=False)]]
        rechecked_out = n0 - len(old)
        old = recheck_calls(old, al, info)
    arch = pd.concat([old, pd.DataFrame(new_rows)], ignore_index=True) if new_rows else old
    arch = first_reading(arch, everything, info)
    if len(arch):
        arch = arch.drop_duplicates(subset=["video_id", "id"], keep="last").sort_values("published")
        arch.to_csv(path, index=False, compression="gzip")
    # recent mentions per security
    cutoff = (today - timedelta(days=RECENT_DAYS)).isoformat()
    rec = arch[arch["published"] >= cutoff] if len(arch) else arch
    if len(rec):                                    # the lists compare every value with tonight's price, and use none that its own source has changed since
        left = ~rec["video_id"].isin(fetched)
        rec = drop_outdated_values(pd.concat([recheck_calls(rec[left], al, info, tonight=True), rec[~left]]) if left.any() else rec, al)
        rec["tone"] = [tone_now(x.tone, x.only_if, (info.get(x.id) or {}).get("price")) for x in rec.itertuples(index=False)]
    by_sec = {}
    for sid, g in (rec.groupby("id") if len(rec) else []):
        if sid not in info:
            continue
        g = g.sort_values("published", ascending=False)
        latest_per_channel = g.drop_duplicates("channel")
        # videos with a call (a positive/negative tone or a stated value) first, then the news, newest first
        g = g.assign(_call=g["tone"].isin(["positive", "negative", "conditional"]) | g["upside"].notna()) \
             .sort_values(["_call", "published"], ascending=[False, False])
        tones = latest_per_channel["tone"].value_counts().to_dict()
        by_sec[sid] = {"symbol": info[sid]["symbol"], "name": info[sid]["name"], "market": info[sid]["market"],
                       "rating": info[sid]["rating"], "score": info[sid]["score"], "is_etf": info[sid]["is_etf"],
                       "rating_growth": info[sid].get("rating_growth"), "score_growth": info[sid].get("score_growth"),
                       "n_videos": int(len(g)), "n_channels": int(g["channel"].nunique()),
                       "positive": int(tones.get("positive", 0)), "negative": int(tones.get("negative", 0)),
                       "conditional": int(tones.get("conditional", 0)),
                       "other": int(sum(v for k, v in tones.items() if k not in ("positive", "negative", "conditional"))),
                       "videos": [{"channel": x.channel, "title": x.title, "url": x.url, "published": x.published,
                                   "tone": x.tone, "evidence": x.evidence if isinstance(x.evidence, str) else "",
                                   "kind": "news" if getattr(x, "kind", "video") == "news" else "video",
                                   "words": [w for w in str(getattr(x, "words", "") or "").split("|") if w and w != "nan"],
                                   **({"only_if": {"op": x.only_if[:2], "price": float(x.only_if[2:]), "met": condition_met(x.only_if, info[sid]["price"]), "now": info[sid]["price"]}}
                                      if x.tone in ("positive", "conditional") and str(x.only_if)[:2] in ("<=", ">=") else {}),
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
           "read_differently": int((arch["tone0"] != arch["tone"]).sum()) if len(arch) else 0,      # the lists show today's reading, the record keeps the first one
           "zh": {s["id"]: s["name_zh"] for s in secs if s["name_zh"]},        # the exchange's Chinese names, for engine/newsfeed.py
           "factors": {"recent": factor_tally(arch, cutoff), "all": factor_tally(arch, None, examples=0)}}
    return add_consensus(out)
