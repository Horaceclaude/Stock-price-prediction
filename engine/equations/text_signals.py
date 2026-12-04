"""Information beyond the numbers.

Eq 49 Report tone = (Positive - Negative)/(Positive + Negative)   (Loughran & McDonald 2011)
Eq 50 "Lazy Prices" year-on-year report similarity (Cohen, Malloy & Nguyen 2020)
Eq 51 Insider net purchase ratio NPR = (Buys - Sells)/(Buys + Sells)   (Lakonishok & Lee 2001)
Eq 52 Short-selling pressure: days to cover (Hong et al. 2015) / short-volume ratio (Diether, Lee & Werner 2009)

Tone uses the official Loughran-McDonald master dictionary if `LM_DICTIONARY_CSV` points at a
local copy (it is free for academic use but is not redistributed here). Otherwise it uses the
compact finance lexicon below, written for this project in the same spirit (finance-specific
words, so "liability", "tax" or "cost" are NOT counted as negative). The output labels which one was used.
"""
from __future__ import annotations

import csv
import os
import re
from collections import Counter

import numpy as np

_NEG = """
abandon abandoned adverse adversely against allegation allegations bankrupt bankruptcy breach breached
burden challenging claim claims closure closures collapse concern concerns conflict contraction
crisis critical curtail curtailed damage damages decline declined declines declining decrease decreased
default defaulted deficit deficiency deficiencies delay delayed delays delinquent deteriorate deteriorated
deterioration difficult difficulties difficulty diminished disappointing disclaimer dispute disputes
disruption disruptions doubt doubtful downgrade downgraded downturn drop dropped erosion error errors
fail failed failure failures fall fallen falling fine fined fines fraud fraudulent halt halted harm
headwind headwinds impair impaired impairment impairments inability inadequate investigation
investigations lawsuit lawsuits layoff layoffs litigation lose loses losing loss losses misconduct
misstatement negative negatively obsolete onerous penalties penalty plunge poor poorly problem problems
recall recession restate restated restatement restructuring risk risks risky sanction sanctions
setback severe shortfall shortage shutdown slowdown slump subpoena suspend suspended suspension
termination terminated threat threats turmoil uncertain uncertainties uncertainty underperform
unfavorable unfavourable unable unprofitable unsuccessful violation violations volatile volatility
weak weaken weakened weakening weakness worse worsen worsened worsening writedown writedowns write-off
"""

_POS = """
achieve achieved achievement achievements advance advanced advantage advantages attractive benefit
benefited benefits best better breakthrough confident delighted efficiency efficient enhance enhanced
excellent exceptional expand expanded expansion favorable favourable gain gained gains good great grew
growing growth highest improve improved improvement improvements improving increase increased innovative
leadership leading momentum opportunities opportunity optimistic outperform outperformed positive
positively profitable profitability progress record resilient resilience robust solid stable strength
strengthen strengthened strong stronger strongest succeed success successful successfully superior
surpass surpassed upturn
"""


def load_lexicon() -> tuple[set, set, str]:
    path = os.environ.get("LM_DICTIONARY_CSV", "")
    if path and os.path.exists(path):
        pos, neg = set(), set()
        with open(path, newline="", encoding="utf-8", errors="ignore") as fh:
            for row in csv.DictReader(fh):
                w = (row.get("Word") or "").lower()
                if not w:
                    continue
                if (row.get("Positive") or "0") not in ("0", ""):
                    pos.add(w)
                if (row.get("Negative") or "0") not in ("0", ""):
                    neg.add(w)
        if pos and neg:
            return pos, neg, "Loughran-McDonald master dictionary"
    return set(_POS.split()), set(_NEG.split()), "compact finance lexicon (LM-style, built-in)"


_WORD = re.compile(r"[a-z][a-z\-']+")


def tokenize(text: str) -> list[str]:
    return _WORD.findall((text or "").lower())


def word_counts(text: str, top: int = 6000) -> Counter:
    """Compact representation of a report (enough for Eq 49 and Eq 50)."""
    c = Counter(tokenize(text))
    total = sum(c.values())
    out = Counter(dict(c.most_common(top)))
    out["__total__"] = total
    return out


def tone(text, lexicon=None) -> dict:
    """Eq 49. Accepts raw text or a Counter from word_counts()."""
    pos, neg, name = lexicon or load_lexicon()
    c = text if isinstance(text, Counter) else Counter(tokenize(text))
    n_words = c.get("__total__", sum(v for k, v in c.items() if k != "__total__"))
    if n_words < 200:
        return {"tone": np.nan, "n_words": n_words, "lexicon": name}
    p = sum(c[w] for w in pos if w in c)
    n = sum(c[w] for w in neg if w in c)
    t = (p - n) / (p + n) if p + n > 0 else 0.0
    return {"tone": float(t), "positive": int(p), "negative": int(n), "n_words": int(n_words), "lexicon": name}


def cosine_similarity(text_a, text_b) -> float:
    """Eq 50: Sim = (v_t . v_{t-1}) / (|v_t| |v_{t-1}|) on term-frequency vectors (text or Counter)."""
    a = text_a if isinstance(text_a, Counter) else Counter(tokenize(text_a))
    b = text_b if isinstance(text_b, Counter) else Counter(tokenize(text_b))
    a = Counter({k: v for k, v in a.items() if k != "__total__"})
    b = Counter({k: v for k, v in b.items() if k != "__total__"})
    if sum(a.values()) < 200 or sum(b.values()) < 200:
        return np.nan
    dot = sum(a[w] * b[w] for w in a.keys() & b.keys())
    na = np.sqrt(sum(v * v for v in a.values()))
    nb = np.sqrt(sum(v * v for v in b.values()))
    return float(dot / (na * nb)) if na > 0 and nb > 0 else np.nan


def net_purchase_ratio(buy_shares: float, sell_shares: float) -> float:
    """Eq 51."""
    tot = buy_shares + sell_shares
    if not np.isfinite(tot) or tot <= 0:
        return np.nan
    return float((buy_shares - sell_shares) / tot)


def days_to_cover(short_shares: float, avg_daily_volume: float) -> float:
    """Eq 52 (HK, from SFC aggregated short positions)."""
    if not (np.isfinite(short_shares) and np.isfinite(avg_daily_volume)) or avg_daily_volume <= 0:
        return np.nan
    return float(short_shares / avg_daily_volume)


def short_volume_ratio(short_volume, total_volume) -> float:
    """Eq 52 (US, FINRA Reg SHO daily short volume / total volume, averaged)."""
    sv = np.nansum(np.asarray(short_volume, float))
    tv = np.nansum(np.asarray(total_volume, float))
    return float(sv / tv) if tv > 0 else np.nan
