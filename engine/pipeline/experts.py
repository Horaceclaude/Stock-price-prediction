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
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from .. import config
from ..data import hkex as HKX
from ..data import news as NEWS
from ..data import youtube as YT
from ..names import (  # noqa: F401  (some only for the tests)
    CJK, HAS_CJK, build_aliases, find_mentions, is_affiliation, is_figure_of_speech, norm, person_of,
)

log = logging.getLogger(__name__)
RECENT_DAYS = 30           # "recent mentions" window for the lists
HORIZONS = {"1m": 21, "3m": 63}  # trading days after a mention used for the record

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
           "zh": {s["id"]: s["name_zh"] for s in secs if s["name_zh"]},        # the exchange's Chinese names, for engine/newsfeed.py
           "factors": {"recent": factor_tally(arch, cutoff), "all": factor_tally(arch, None, examples=0)}}
    return add_consensus(out)
