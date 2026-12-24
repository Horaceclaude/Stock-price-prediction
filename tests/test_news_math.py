"""News in the score by fixed formulas (site/newsmath.js, site/news_words.json): the counting is written a second time here, in Python and
from the rules on the page, and both must agree; the same input always gives the same points; the word lists stay readable."""
import json
import re
from pathlib import Path

import pytest

from tests.test_site_js import NODE, js

pytestmark = pytest.mark.skipif(NODE is None, reason="Node.js not installed")
SITE = Path(__file__).resolve().parents[1] / "site"
WORDS = json.loads((SITE / "news_words.json").read_text(encoding="utf-8"))
T2S = json.loads((SITE / "t2s.json").read_text(encoding="utf-8"))
SIMPLE = str.maketrans(T2S["t"], T2S["s"])

HEADLINES = [  # (headline, words that name the company, good phrases, bad phrases)
    ("Acme falls as Beta jumps", ["Acme"], 0, 1), ("Acme falls as Beta jumps", ["Beta"], 1, 0), ("Best Buy beats estimates", ["Best Buy"], 1, 0), ("Acme raises full-year guidance; shares climb", ["Acme"], 2, 0),
    ("Acme cuts its full-year outlook", ["Acme"], 0, 1), ("Citi cuts Acme price target to $30", ["Acme"], 0, 1), ("Citi raises Acme price target to $30", ["Acme"], 1, 0), ("Acme is not strong", ["Acme"], 0, 0),
    ("Fed rate cut lifts Acme", ["Acme"], 0, 0), ("Acme sued over data breach", ["Acme"], 0, 2), ("Acme voluntarily dismisses lawsuit against Beta", ["Acme"], 0, 0), ("Acme faces sluggish growth", ["Acme"], 0, 1),
    ("Acme reports quarterly results", ["Acme"], 0, 0), ("Surge in demand: Acme surges, surges again", ["Acme"], 1, 0), ("Acme wins, Beta loses", ["Beta"], 0, 1), ("Acme plunges on layoff report; Acme denies it", ["Acme"], 0, 0), ("Acme layoffs hoax debunked", ["Acme"], 0, 0), ("Acme’s profit jumps", ["Acme"], 1, 0),
    ("小鵬汽車盈喜 股價急升", ["小鹏汽车"], 2, 0), ("小鹏汽车盈喜 股价急升", ["小鹏汽车"], 2, 0), ("甲公司遭調查，股價重挫", ["甲公司"], 0, 2), ("理想汽車發布新車", ["理想汽车"], 0, 0), ("大行下調甲公司目標價至30元", ["甲公司"], 0, 1),
    ("甲公司收入不斷增長", ["甲公司"], 1, 0), ("甲公司否認裁員", ["甲公司"], 0, 0), ("甲公司裁員40%？知情人士：網傳消息為謠言", ["甲公司"], 0, 0), ("Can Acme recover from its latest setback?", ["Acme"], 0, 0), ("Acme fell 4.6% and Beta dropped 5.8%. Should investors buy the sell-off?", ["Acme"], 0, 2), ("This fund is outperforming Acme this year", ["Acme"], 0, 0),
    ("Acme equips brands to win shoppers", ["Acme"], 0, 0), ("Acme accelerates effort to ward off AI hacking", ["Acme"], 1, 0), ("Acme declined to comment on the deal", ["Acme"], 0, 0), ("甲公司跌破100美元？分析師回答了", ["甲公司"], 0, 0), ("大空頭高調唱多？甲公司拉升6%", ["甲公司"], 1, 0),
    ("甲公司2倍做多ETF收漲0.53%，成交額2102.8萬美元", ["甲公司"], 0, 0), ("甲公司1倍做空ETF開盤下跌0.18%，報10.99美元", ["甲公司"], 0, 0), ("汽車ETF南方（516840）開盤漲0.00%，重倉股甲公司跌0.07%", ["甲公司"], 0, 0),
    ("荷蘭法院駁回乙公司起訴甲公司", ["甲公司"], 0, 0), ("甲公司裁員40%系誤讀", ["甲公司"], 0, 0), ("甲公司股價大漲4%", ["甲公司"], 1, 0), ("甲公司裁員40%", ["甲公司"], 0, 1), ("甲公司看跌期權成交", ["甲公司"], 0, 0), ("美聯儲減息 甲公司造好", ["甲公司"], 1, 0),
]


# ------------------------------------------------------------------ the counting once more, in Python
def alternatives(p):
    out, depth = [""], 0
    for c in p:
        depth += (c == "(") - (c == ")")
        if c == "|" and depth == 0:
            out.append("")
        else:
            out[-1] += c
    return out


def english(p):
    parts = []
    for q in alternatives(p):
        q = re.sub(r"\s*\.\.\s*", "\x01", re.sub(r"\bNAME\b", "\x02", q.strip()))
        q = "".join({"*": r"\w*", "(": "(?:", ")": ")", "|": "|", " ": r"\s+", "\x02": "\x02+", "\x01": r"(?:\s+[\w$&.%'’\x02-]+){0,3}?\s+"}.get(c, re.escape(c)) for c in q)
        parts.append(r"(?<![\w-])" + q + r"(?![\w-])")
    return re.compile("|".join(parts), re.I | re.A)


def length(p):
    return max(len(re.sub(r"[()*.]", "", q)) + 6 * q.count("..") + 6 * q.count(".{0") for q in alternatives(p))


def count(title, names, w=WORDS):
    good, bad = phrases(title, names, w)
    return len(good), len(bad)


def phrases(title, names, w=WORDS):
    """the phrases of the lists that a headline contains, good and bad"""
    zh = len(re.findall("[\u4e00-\u9fff]", title)) >= 4
    lang, make = (w["zh"], lambda p: re.compile(p.translate(SIMPLE))) if zh else (w["en"], english)
    t = title.translate(SIMPLE) if zh else title
    t = t.replace("’", "'")
    if any(make(p).search(t) for p in lang.get("cancels_headline", []) + lang.get("only_a_price", [])):
        return [], []
    t = " ".join(x for x in re.split(r"""(?<=[.!?])\s+|(?<=[.!?]["')\]])\s+|(?<=[。！？])""", t) if not re.search(r"""[?？]["'”」』)\]]*\s*$""", x))
    names = [n.translate(SIMPLE) for n in names] if zh else names
    parts = re.split("[;；|｜，　 ]+", t) if zh else re.split(r"\s*(?:[;|:,]|\s[-–—]\s|\b(?:as|amid|despite|after|while|but|though)\b)\s*", t, flags=re.I)
    same = re.compile(r"^(?:its|the|their)?\s*(?:shares?|stock|its)\b|^(?:股价|股票|股份|盘前|盘后|市值)", re.I)
    mine = [bool(p) and any(n.lower() in p.lower() for n in names) for p in parts]
    keep = [p for i, p in enumerate(parts) if mine[i] or (i and mine[i - 1] and same.match(p))]
    t = " ; ".join(keep) if keep else t
    for n in sorted(names, key=len, reverse=True):
        t = re.sub(re.escape(n), lambda m: "\x02" * len(m[0]), t, flags=re.I)
    rows = [(0, p) for p in sorted(lang["neutral"], key=lambda p: (-length(p), p))]
    rows += sorted([(1, p) for p in lang["positive"]] + [(-1, p) for p in lang["negative"]], key=lambda q: (-length(q[1]), -q[0], q[1]))
    off = sorted(lang["turned_off_by"], key=len, reverse=True)
    never = re.compile("(?:" + "|".join(x.translate(SIMPLE) for x in off) + ").{0,1}$") if zh else re.compile(r"(?<!\w)(?:" + "|".join(map(re.escape, off)) + r")(?:\W+[\w'’-]+){0,2}\W*$", re.I | re.A)
    good, bad = [], []
    for side, p in rows:
        once = False
        for m in list(make(p).finditer(t)):
            if not m[0].strip() or "\x00" in t[m.start():m.end()]:
                continue
            quiet = side and never.search(t[:m.start()].split("\x00")[-1])
            t = t[:m.start()] + "\x00" * len(m[0]) + t[m.end():]
            if side and not quiet and not once:
                (good if side > 0 else bad).append(p)
                once = True
    return good, bad


def test_the_words_are_counted_as_described(tmp_path):
    got = js("newsmath", {"count": [[t, n] for t, n, *_ in HEADLINES]}, tmp_path)["count"]
    for (t, names, p, n), x in zip(HEADLINES, got):
        assert (x["p"], x["n"]) == (p, n) == count(t, names), (t, names, x["hits"])


def test_every_phrase_of_the_lists_works_and_stands_once():
    for lang, make in (("en", english), ("zh", lambda p: re.compile(p.translate(SIMPLE)))):
        q = WORDS[lang]
        assert set(q) == {"positive", "negative", "neutral", "turned_off_by", "cancels_headline", "only_a_price"}
        both = [p for k in ("positive", "negative", "neutral") for p in q[k]]
        assert len(both) == len(set(both)) and all(isinstance(p, str) and p.strip() == p and p for p in both + q["turned_off_by"]), lang
        for p in both + q["cancels_headline"] + q["only_a_price"]:
            assert not make(p).search(""), p                                       # a phrase that fits everywhere would count in every headline


def test_a_readers_own_lists_are_used(tmp_path):
    own = {"version": "x", "en": {"positive": ["purple*"], "negative": ["falls"], "neutral": ["purple rain"], "turned_off_by": ["not"]}, "zh": {"positive": ["紫"], "negative": ["綠"], "neutral": [], "turned_off_by": ["不"]}}
    T = [["Acme turns purple", ["Acme"]], ["Acme sells purple rain", ["Acme"]], ["Acme is not purple", ["Acme"]], ["甲公司變紫不綠", ["甲公司"]], ["Acme jumps", ["Acme"]]]
    got = js("newsmath", {"count": T, "lists": own}, tmp_path)["count"]
    assert [(x["p"], x["n"]) for x in got] == [(1, 0), (0, 0), (0, 0), (1, 0), (0, 0)] == [count(t, n, own) for t, n in T]


def reference(x):
    """the formula of the page, written once more"""
    q = {k: 0 for k in ("p", "n", "up", "down", "raised", "cut", "k", "e", "b", "r", "m")} | {k: v or 0 for k, v in x.items() if k != "v"}
    loud = .75 if x.get("v") is None else min(1, max(.5, .5 + x["v"] / 4))
    bal = lambda a, b: (a - b) / (a + b + 1)                                       # noqa: E731
    terms = [4 * (q["p"] - q["n"]) / (q["p"] + q["n"] + 2) * loud, 2 * bal(q["up"], q["down"]), bal(q["raised"], q["cut"]), q["k"], -q["e"], -4 * q["b"], -2 * q["r"], q["m"]]
    return terms, min(10, max(0, 5 + sum(terms)))


def test_points_follow_the_formula_and_stay_between_0_and_10(tmp_path):
    cases = [{}, {"p": 5, "n": 1, "v": 2.4, "up": 2, "down": 1, "k": 1}, {"p": 40, "n": 0, "v": 9, "up": 9, "raised": 9, "k": 1, "m": 1}, {"p": 0, "n": 40, "v": 9, "down": 9, "cut": 9, "k": -1, "e": 1, "b": 1, "r": 1}, {"p": 1, "v": 0}, {"p": 1, "v": None}, {"n": 1}, {"e": 1}, {"b": 1, "r": 1}]
    a, b = (js("newsmath", {"points": cases}, tmp_path) for _ in range(2))
    assert a == b                                                                 # the same input always gives the same points
    for x, q in zip(cases, a["points"]):
        terms, score = reference(x)
        assert list(q["terms"].values()) == pytest.approx(terms, abs=.00501) and q["score"] == pytest.approx(score, abs=.02) and 0 <= q["score"] <= 10, x
    assert [q["score"] for q in a["points"][:4]] == [5, 8.5, 10, 0] and a["W"]["neutral"] == 5 and a["W"]["most"] == 10


def test_more_good_words_never_lower_the_points(tmp_path):
    grid = [{"p": p, "n": n, "v": v} for v in (None, 0, 1, 5) for n in range(6) for p in range(12)]
    got = [q["score"] for q in js("newsmath", {"points": grid}, tmp_path)["points"]]
    for i, x in enumerate(grid):
        if x["p"]:
            assert got[i] >= got[i - 1], x
    ups = [q["score"] for q in js("newsmath", {"points": [{"up": k, "down": 2} for k in range(9)]}, tmp_path)["points"]]
    assert ups == sorted(ups)


def test_volume_is_the_last_day_against_the_usual_day(tmp_path):
    now, h = 1_800_000_000, 1_800_000_000 // 3600
    hr = [[h - 30 * 24, 50], [h - 30 * 24 + 1, 24], [h - 24, 3], [h - 23, 1], [h, 2], [h + 1, 9]]             # the first and the last are outside
    full, half, none = js("newsmath", {"volume": [[hr, now, 1], [hr, now, .89], [[], now, 1]]}, tmp_path)["volume"]
    assert full == {"last": 3, "month": 30, "v": 3} and half["v"] is None and none == {"last": 0, "month": 0, "v": None}


COMMON = set("after amid also and are because been before being but could does down during first following from have here heres into just know last like make many more most much need next only other over said says share shares should since some still stock stocks than that their them then there these they this those today under week were what when where which while will with would year years your".split())


def gist(title, names):
    zh = len(re.findall("[\u4e00-\u9fff]", title)) >= 4
    t = (title.translate(SIMPLE) if zh else title).lower().replace("’", "'")
    for n in sorted((n.translate(SIMPLE) if zh else n for n in names), key=len, reverse=True):
        t = t.replace(n.lower(), " ")
    if zh:
        return zh, {r[i:i + 2] for r in re.findall("[\u4e00-\u9fff]+", t) for i in range(len(r) - 1)}
    return zh, {re.sub("'s$", "", w) for w in re.findall(r"[a-z][a-z'-]{3,}", t) if w not in COMMON}


def same_story(a, b):
    k = len(a[1] & b[1])
    return a[0] == b[0] and k >= (4 if a[0] else 3) and k >= .4 * min(len(a[1]), len(b[1]))


def tally(titles, names):
    """P and N of a list of headlines: one story once, one phrase three times at most"""
    told, times, out = [], {}, [0, 0]
    for t in titles:
        hits, g = phrases(t, names), gist(t, names)
        if not hits[0] + hits[1] or any(same_story(q, g) for q in told):
            continue
        told.append(g)
        for side in (0, 1):
            for p in hits[side]:
                times[p] = times.get(p, 0) + 1
                out[side] += times[p] <= 3
    return tuple(out)


STORIES = ["Major Acme Live outage disrupts access to games and apps", "Acme confirms Live outage as players face sign-in problems, games and online features affected", "Major Acme outage leaves users locked out, online games for hours",
           "Acme sued over data breach", "Judge lets lawsuit over Acme data breach go ahead", "Acme faces lawsuit by former workers", "Acme hit with lawsuit in Delaware", "Another lawsuit for Acme from landlords",
           "甲公司獲南向資金淨買入", "美國醫生駕車遇難 家屬起訴甲公司", "美國醫生車禍身亡 家屬起訴甲公司", "Acme jumps 5%", "Acme jumps on takeover talk", "Acme jumps again on record volume", "Acme jumps to its best close since May"]


def test_one_story_counts_once_and_one_phrase_three_times(tmp_path):
    items = [{"t": t, "s": "X", "d": f"2026-12-20T{23 - i:02d}:00Z", "u": f"https://x/{i}", "k": "a", "l": "en", "w": 1} for i, t in enumerate(STORIES)]
    got = js("newsmath", {"heads": [[items, ["Acme", "甲公司"], 20_000, 1_797_811_200]]}, tmp_path)["heads"][0]
    assert (got["p"], got["n"]) == tally(STORIES, ["Acme", "甲公司"]), got["list"]
    said = {x["t"]: [h[2] for h in x["hits"]] for x in got["list"]}
    assert said[STORIES[0]] == [1] and said[STORIES[2]] == [0]                                     # the same outage once more
    assert said[STORIES[9]] == [1] and said[STORIES[10]] == [0]                                    # the same lawsuit in other words
    assert [said[t] for t in STORIES[11:]] == [[1], [1], [1], [0]]                                 # "jump*" for the fourth time
    assert got["p"] == sum(h[1] > 0 and h[2] for x in got["list"] for h in x["hits"]) and got["n"] == sum(h[1] < 0 and h[2] for x in got["list"] for h in x["hits"])


def test_only_the_newest_hundred_headlines_about_it_count(tmp_path):
    item = lambda i, **q: {"t": f"Acme {i} jumps", "s": "X", "d": f"2026-12-{20 - i // 10:02d}T10:00Z", "u": f"https://x/{i}", "k": "a", "l": "en", "w": 1, **q}      # noqa: E731
    items = [item(i) for i in range(130)]
    now, since = 1_797_811_200, 20_000
    a, b, c = js("newsmath", {"heads": [[items, ["Acme"], since, now], [[item(0), item(0), item(1, w=0), item(2, k="v"), item(3, k="m"), item(4, k="r"), item(5, d="2027-06-01T00:00Z")], ["Acme"], since, now], [items, ["Acme"], 20_804, now]]}, tmp_path)["heads"]
    assert (a["of"], a["p"], len(a["list"])) == (100, 3, 100) and (b["of"], b["p"], b["n"]) == (2, 2, 0) and [x["d"][:10] for x in c["list"]] == ["2026-12-20"] * 10 + ["2026-12-19"] * 10 + ["2026-12-18"] * 10
