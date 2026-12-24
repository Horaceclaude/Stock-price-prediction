"""How many ordinary shares one US-traded receipt stands for.

Many foreign companies trade in the US as American Depositary Shares ("ADS", "receipts"): one receipt stands for 2, 20 or even
2,000 ordinary shares, sometimes for half a share. The price is the price of one receipt, but the company files the number of
its ORDINARY shares, so price x shares and every "per share" value would be wrong by that ratio.

The ratio is on the cover page of the annual report ("American Depositary Shares, each representing 20 Series L Shares").
It is read from there by fixed rules. A cover that names receipts without the ratio (Shell, ING, Diageo ...) sends the reader to
the text of the same report, where three of four sentences that say it must agree. When the ratio still can't be
read, the answer is None: the company's value is then unknown, never guessed. Limit: a ratio changed after the annual report is seen a year later."""
from __future__ import annotations

import json
import math
import re
from bisect import bisect_right
from collections import Counter
from html import unescape
from pathlib import Path

from .. import config

RULES = 2                      # the version of the reading rules below
ONES = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10, "eleven": 11,
        "twelve": 12, "thirteen": 13, "fourteen": 14, "fifteen": 15, "sixteen": 16, "eighteen": 18, "twenty": 20, "twenty-five": 25,
        "thirty": 30, "forty": 40, "fifty": 50, "one hundred": 100, "two hundred": 200, "four hundred": 400, "two thousand": 2000}
PARTS = {"half": 2, "third": 3, "quarter": 4, "fourth": 4, "fifth": 5, "sixth": 6, "eighth": 8, "tenth": 10, "twentieth": 20, "hundredth": 100}
_ONES = "|".join(sorted(ONES, key=len, reverse=True))
_PARTS = "|".join(PARTS)
NUM = (rf"(?:(?P<n1>{_ONES})[\s-](?P<d1>{_PARTS})s?|(?P<n2>\d+)\s*/\s*(?P<d2>\d+)(?:th|rd|nd)?|(?P<dec>\d[\d,]*(?:\.\d+)?)|(?P<word>{_ONES}))"
       r"(?:\s*\(\s*[\d,./]+\s*\))?")
_RECEIPT = r"american deposit[ao]ry (?:shares?|receipts?)|\badss?\b|\badrs?\b"
_EACH = re.compile(rf"(?:\beach|\bevery|\bone)\s+(?:(?P<per>{_ONES}|\d+)\s+)?(?:(?:of (?:which|them)|such|{_RECEIPT}|\([^)]{{0,40}}\))[\s,]*){{0,3}}"
                   r"(?:currently |now )?represent(?:s|ing)?\s+(?:the (?:right|rights) to receive\s+|(?:an )?(?:ownership )?interests? in\s+|ownership of\s+|a\s+)?" + NUM +
                   r"(?=(?P<what>(?:\W+[\w./$€£¥-]+){1,14}))", re.I)

_LAST = re.compile(rf"(?:{_RECEIPT})(?:\s*\([^)]{{0,40}}\))?,?\s+representing\s+(?:(?P<equal>an equal number of)\s+(?:\w+ ){{0,2}}shares|{NUM}(?:\s+\w+){{0,3}}\s+shares(?:\s+[\w./]+){{0,7}}?\s+each\b)", re.I)


def _number(m) -> float | None:
    g = m.groupdict()
    if g["d1"]:
        return ONES[g["n1"].lower()] / PARTS[g["d1"].lower()]
    if g["d2"]:
        return float(g["n2"]) / float(g["d2"]) if float(g["d2"]) else None
    if g["dec"]:
        return float(g["dec"].replace(",", ""))
    return float(ONES[g["word"].lower()])


def plain(html: str, limit: int | None = 60000) -> str:
    """The first pages (limit None: all of it) as plain text; the hidden machine-readable header of the file is left out."""
    html = re.sub(r"(?is)<ix:header.*?</ix:header>|<(script|style|head)\b.*?</\1>", " ", html)
    return re.sub(r"\s+", " ", unescape(re.sub(r"<[^>]+>", " ", html[: limit * 12] if limit else html)).replace("\xa0", " "))[:limit]


def no_receipt_listed(cover: str) -> bool:
    """The cover's list of the securities that trade in the US, "registered pursuant to Section 12(b)" up to "Section 12(g)", names shares and
    no receipt. Robinhood's report explains American depositary receipts on its first pages, because it sells them, and AngloGold's names the
    ones it used to have: neither says anything about the paper that trades."""
    m = re.search(r"12\s*\(b\)(?P<list>.{20,4000}?)12\s*\(g\)", cover, re.I)
    return bool(m and re.search(r"\b(?:ordinary|common|class [a-c])\b.{0,40}\b(?:shares?|stock)\b", m["list"], re.I)
                and not re.search(r"deposit[ao]ry|\bad[rs]s?\b|receipt", m["list"], re.I)
                and not re.search(r"not for trading|only in connection with", cover, re.I))


def ratio(text: str, limit: int = 12000) -> float | None:
    """Ordinary shares per receipt, from the cover page's text. 1 when the cover names no receipts, None when it can't be read."""
    cover = text[:limit]
    if no_receipt_listed(cover):
        return 1.0
    at = [m.start() for m in re.finditer(r"american deposit[ao]ry (?:shares?|receipts?)", cover, re.I)
          if not re.search(r"\bD[.)]?\s*$", cover[max(0, m.start() - 6): m.start()])]           # "12.D. American Depositary Shares": a line of the contents
    if not at:
        return 1.0
    found = _said(cover, at)
    return found[0] if found and len(set(found)) == 1 else None          # a None among them: bundles, not plain shares


def _said(text: str, at: list[int]) -> list:
    """Every "each representing N shares" near one of the places `at`. None: one receipt for a bundle ("units") of several kinds of
    shares, or for a slice of a preferred share, which is not a plain ratio."""
    found = []
    for m in _EACH.finditer(text):
        k = bisect_right(at, m.end()) - 1
        if k < 0 or at[k] < m.start() - 400:
            continue
        what = m.group("what").lower()
        noun = re.search(r"\b(shares?|stock|units?|cpos?|certificates?|adss?)\b", what)
        n, per = _number(m), m.group("per")
        if not noun or not re.match(r"shares?|stock", noun.group(1)) or re.search(r"\binterest in\b", what):
            found.append(None)
            continue
        if n and per:
            n /= float(per) if per.isdigit() else ONES[per.lower()]
        if n and 0.001 <= n <= 10000:
            found.append(round(n, 6))
    return found


def ratio_in_text(text: str) -> float | None:
    """The ratio from the whole report, for a cover that doesn't give it: the same in at least three of four places that say it."""
    found = _said(text, [m.start() for m in re.finditer(_RECEIPT, text, re.I)])
    # "ADSs, representing four Diageo ordinary shares each" and "ADSs, representing an equal number of Ordinary Shares"
    for m in _LAST.finditer(text):
        found.append(1.0 if m.group("equal") else round(_number(m), 6))
    top = Counter(found).most_common(1)
    return top[0][0] if top and top[0][0] and top[0][1] >= 0.75 * len(found) else None


def of_company(http, cik: int, filings: dict, words=None) -> float | None:
    """The ratio on the newest annual report. words: that report's word counts, when known: a report that hardly uses the word
    "depositary" isn't downloaded for it. The answer is kept with the report, so each report is read once."""
    for form, acc, doc in zip(filings.get("form", []), filings.get("accessionNumber", []), filings.get("primaryDocument", [])):
        if form not in ("10-K", "20-F", "40-F") or not doc:
            continue
        path = Path(config.CACHE) / "sec_receipts" / f"{acc}.json"
        if path.exists():
            kept = json.loads(path.read_text())
            if kept["shares_per_receipt"] is not None or kept.get("rules") == RULES:       # an unknown one is read again by newer rules
                return kept["shares_per_receipt"]
        if words is not None and words.get("depositary", 0) + words.get("depository", 0) < 3:
            return 1.0
        raw = http.get(f"https://www.sec.gov/Archives/edgar/data/{cik}/{acc.replace('-', '')}/{doc}", cache=False, timeout=120)
        if not raw:
            raise LookupError("the annual report could not be read")
        html = raw.decode("utf-8", errors="replace")
        value = ratio(plain(html)) or ratio_in_text(plain(html, None))
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"shares_per_receipt": value, "rules": RULES}))
        return value
    return 1.0


def _far(x: float) -> float:
    """How far a ratio is from 1, the same for 2 and 1/2."""
    return abs(math.log(x)) if x == x else math.inf


def per_receipt(fund, value: float | None):
    """The statements with the share count in receipts, so that price x count and value / count are right: 20 shares per receipt
    make the count 20 times smaller and the profit per share 20 times larger. Unknown ratio: no share count at all. A profit per
    share that already is one per receipt (total profit / it = the number of receipts) stays."""
    if fund is None or not len(fund) or value == 1.0:
        return fund
    fund = fund.copy()
    if value is None:
        fund["shares_outstanding"] = float("nan")
        return fund
    ordinary = fund["shares_outstanding"]
    fund["shares_outstanding"] = ordinary / value
    for c in ("eps_diluted", "eps_basic"):
        if c in fund:
            count = (fund["net_income"] / fund[c]).where(fund[c] != 0) if "net_income" in fund else ordinary * float("nan")
            off = (count / ordinary).where(lambda x: x > 0)
            done = (off * value).apply(_far) < off.apply(_far)       # nearer to the number of receipts than to the ordinary shares
            fund[c] = fund[c].where(done, fund[c] * value)
    return fund


def fix_counts(fund):
    """A few companies file their share count 1,000 (or a million) times too high or too low. The profit and the profit per share
    of the same report give the count too: where the two differ by about 1,000 or a million, the filed count is put right. The same
    for a count that is 10 or 100 times off, but only when the count of the report before agrees with the profit per share."""
    if fund is None or not len(fund):
        return fund
    fund = fund.copy()
    eps = fund["eps_diluted"].fillna(fund["eps_basic"])
    implied = (fund["net_income"] / eps).where((eps != 0) & (fund["net_income"] / eps > 0))
    known = None
    for i in fund.sort_values("period_end").index:
        n, k = fund.at[i, "shares_outstanding"], implied.at[i]
        if not n > 0:
            continue
        base = k if k == k else known          # no profit per share in this report: the last count that was checked
        if base and base == base:
            tens = (10, 100, 0.1, 0.01) if k == k and known and 0.6 < known / k < 1.6 else ()
            for f in (1e3, 1e6, 1e-3, 1e-6) + tens:
                if (0.8 < n / base / f < 1.25) if f in tens else (0.4 < n / base / f < 2.5):
                    n = n / f
                    fund.at[i, "shares_outstanding"] = n
                    break
            else:
                if not 0.02 < n / base < 50:
                    continue
            known = n
    return fund
