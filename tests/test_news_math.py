"""News in the score by fixed formulas (site/newsmath.js, site/news_words.json): the counting is written a second time here, in Python and
from the rules on the page, and both must agree; the same input always gives the same points; the word lists stay readable."""
import datetime as dt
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
    called = [re.compile((r"(?<![A-Za-z0-9])" if re.match(r"\w", n, re.A) else "") + re.escape(n) + (r"(?![A-Za-z0-9])" if re.search(r"\w$", n, re.A) else ""), 0 if re.fullmatch("[A-Za-z]{1,3}", n) else re.I) for n in sorted(names, key=len, reverse=True)]
    mine = [bool(p) and any(n.search(p) for n in called) for p in parts]
    keep = [p for i, p in enumerate(parts) if mine[i] or (i and mine[i - 1] and same.match(p))]
    t = " ; ".join(keep) if keep else t
    for n in called:
        t = n.sub(lambda m: "\x02" * len(m[0]), t)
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


def test_headlines_about_a_new_rating(tmp_path):
    """who was rated up or down, and the target only as the headline states it"""
    N = {"T": ["Tesla", "特斯拉"], "J": ["JPMorgan", "摩根大通"], "H": ["宁德时代", "CATL"], "V": ["Nvidia", "英伟达"], "C": ["中国银行"], "M": ["Micron", "美光"]}
    yes = [("Tesla stock upgraded to outperform as CLSA raises price target to $520 on possible merger", "T", "US", "up", "US$520"), ("KBW downgrades Tesla, sees demand under pressure", "T", "US", "down", ""),
           ("Micron downgraded by Bernstein on expected DRAM chip pricing peak", "M", "US", "down", ""), ("巴黎银行下调特斯拉评级至跑输大市 目标价从420美元降至268美元", "T", "US", "down", "US$268"),
           ("大行評級｜高盛：上調美光評級至“買入”，目標價則降至1100美元", "M", "US", "up", "US$1100"), ("美银证券：宁德时代下调至“中性”评级 目标价330港元", "H", "HK", "down", "HK$330"),
           ("大行评级｜美银：降宁德时代评级至\"中性\"，A股目标价砍半至240元", "H", "HK", "down", "RMB 240 (A share)"), ("升宇树目标价至1060元人民币 宁德时代升至“增持”", "H", "HK", "up", "")]
    no = [("Tesla's AI4.5 downgrade exposes the memory bottleneck", "T"), ("JPMorgan upgrades this lawn stock on cheap valuation", "J"), ("S&P downgrades Nvidia credit rating over governance", "V"), ("标普下调英伟达评级至AA- 展望负面", "V"),
          ("高盛：维持特斯拉\"买入\"评级 上调目标价至500美元", "T"), ("高盛预计中国银行股明年提供约5%股息率 工商银行评级上调至“买入”", "C"), ("摩根大通将惠普评级从买入下调至持有", "J"), ("Nvidia stock falls as Micron is downgraded to Neutral", "V"),
          ("大和：给予特斯拉\"买入\"评级 有望提升准确度降低成本", "T")]
    got = js("newsmath", {"graded": [[t, N[n], m] for t, n, m, _, _ in yes] + [[t, N[n], "US"] for t, n in no]}, tmp_path)["graded"]
    assert [(g["k"], g["aim"]) if g else None for g in got[:len(yes)]] == [(k, a) for *_, k, a in yes]
    assert got[len(yes):] == [None] * len(no)
    # the line under a headline: the day is the exchange's own; without prices the return is not known, and before they are loaded nothing is said
    t = [20790 + i for i in range(30)]
    P, at = {"t": t, "c": [100 + i for i in range(30)]}, "2026-12-30T01:00Z"                  # 9:00 in Hong Kong on Dec 30, still Dec 29 in New York
    head = lambda q: {"t": q, "d": at, "k": "a", "w": 1}      # noqa: E731
    a, b, c, e = js("newsmath", {"notes": [[head(yes[1][0]), N["T"], "US", P], [head(yes[5][0]), N["H"], "HK", P], [head(yes[1][0]), N["T"], "US", None], [head(yes[1][0]), N["T"], "US"]]}, tmp_path)["notes"]
    day = lambda n: (dt.date(1970, 1, 1) + dt.timedelta(n))      # noqa: E731
    i, k = (dt.date(2026, 12, 29) - dt.date(1970, 1, 1)).days - t[0] - 1, (dt.date(2026, 12, 30) - dt.date(1970, 1, 1)).days - t[0] - 1
    assert "gives no target;" in a[0] and "gives no target price;" in a[1] and all(f"+{(100 + i) / (80 + i) * 100 - 100:.1f}%" in q and f"close of {day(t[i]):%b %-d, %Y})" in q for q in a)
    assert all("HK$330" in q and f"close of {day(t[k]):%b %-d, %Y})" in q for q in b) and all("not known" in q for q in c) and not any("20 trading" in q for q in e)


def test_words_that_are_not_about_the_company(tmp_path):
    """general patterns found by reading 480 counted words by hand (Dec 24, 2026): the company speaks about others, acts on others, or only its name is hidden in a word"""
    H, C, F, J, V, X = ["HSBC", "汇丰", "匯豐"], ["Citi", "花旗", "C"], ["Ford", "福特", "F"], ["华泰证券"], ["Nvidia", "英伟达"], ["Li Auto", "理想汽车", "蔚来"]
    rows = [  # headline, names, good, bad
        ("美国银行调查：12月全球基金经理情绪仍偏乐观", ["美国银行"], 0, 0), ("汇丰调查：逾九成内地企业看好未来两年贸易", H, 0, 0), ("Why HSBC is overweight on India", H, 0, 0), ("Kalyan jumps 2% on HSBC's 'Buy' call", H, 0, 0),
        ("GAIL shares plunge as Citi downgrades stock to Neutral", C, 0, 0), ("华泰证券：看好全球海工需求增长", J, 0, 0), ("HSBC shares jump after profit beats forecasts", H, 1, 0), ("Citi downgraded by HSBC as profit falls", C, 0, 1),
        ("HSBC investigated over fees", H, 0, 1), ("汇丰遭调查", H, 0, 1), ("华泰证券净利润增长", J, 1, 0),                      # a bank's own news still counts
        ("旭辉遭汇丰提出清盘呈请", H, 0, 0), ("旭辉控股收到汇丰提出的清盘呈请", H, 0, 0), ("旭辉控股集团遭香港上海汇丰银行有限公司提出清盘呈请", H, 0, 0), ("旭輝:已收匯豐清盤呈請副本", H, 0, 0), ("加仓腾讯及汇丰控股抛售中芯国际", H, 0, 0),
        ("汇丰控股遭大股东减持", H, 0, 1), ("汇丰减持5%股份", H, 0, 1), ("汇丰抛售压力加大", H, 0, 1), ("汇丰收到法院清盘呈请", H, 0, 2), ("Start-up sued by Ford over patents", F, 0, 0), ("Ford sued by families over leak", F, 0, 1),
        ("Cerebras Stock Surges on Nvidia Deal", V, 0, 0), ("Nvidia Stock Surges on Meta Deal", V, 1, 0), ("Nvidia rejects claims of a slowdown", V, 0, 1), ("Court rejects Nvidia appeal", V, 0, 1),
        ("Ford falls to a new low", F, 0, 1), ("国内首个智驾险落地，首批覆盖小米、理想、蔚来等车企", X, 0, 0), ("蔚来销售表现理想", X, 1, 0), ("蔚来第三季亏损大幅收窄", X, 1, 0), ("蔚来原材料成本持续上涨", X, 0, 0),
        ("华泰证券某高管获批出任总裁", J, 0, 0), ("Nvidia CEO warns AI could change work", V, 0, 0), ("Nvidia warns of lower sales", V, 0, 1), ("Approval for solid tumor drug of Nvidia", V, 1, 0)]
    got = js("newsmath", {"count": [[t, n] for t, n, *_ in rows]}, tmp_path)["count"]
    assert [(t, x["p"], x["n"]) for (t, *_), x in zip(rows, got)] == [(t, p, n) for t, _, p, n in rows]
