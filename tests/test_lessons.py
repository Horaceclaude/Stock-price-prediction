"""The lessons of the math page ("Learn the math"), the one rule for percentages, and that a number which several lessons show carries what it covers
and is the same everywhere. They run in Node.js (skipped where it is missing)."""
import json
import math
import re
from html.parser import HTMLParser
from pathlib import Path

import pytest

from tests.test_cards import SITE, call
from tests.test_site_js import NODE, js

pytestmark = pytest.mark.skipif(NODE is None, reason="Node.js not installed")


# ------------------------------------------------------------------ percentages
def test_what_is_not_zero_never_looks_like_zero(tmp_path):
    want = [([4.98e-5, 2], "0.005%"), ([-1e-5, 2], "-0.001%"), ([0.0004, 1], "0.04%"), ([-0.0004, 1, True], "-0.04%"), ([0.0004, 1, True], "+0.04%"), ([0.004, 0], "0.4%"),
            ([4.8e-7, 2], "less than 0.0001%"), ([0, 2], "0.00%"), ([0, 2, True], "0.00%"), ([1.4e-8, 2, True], "0.00%"), ([0.0123, 1, True], "+1.2%"), ([-0.0123], "-1.2%"), ([0.5, 0], "50%"), ([None], "–")]
    assert call(tmp_path, *[["METRICS", "pct", a] for a, _ in want]) == [w for _, w in want]


def test_the_rule_changes_only_what_looked_like_zero(tmp_path):
    xs = [s * m * 10.0**-e for s in (1, -1) for e in range(1, 7) for m in (1, 1.26, 4.9, 5.1, 9.7)] + [0.0]
    ask = [(x, d, sign) for x in xs for d in (0, 1, 2) for sign in (False, True)]
    for (x, d, sign), t in zip(ask, call(tmp_path, *[["METRICS", "pct", list(a)] for a in ask])):
        plain = f"{'+' if sign and x > 0 else ''}{x * 100:.{d}f}%"
        looks_zero = float(plain[:-1]) == 0
        assert not re.match(r"[+-]0(\.0*)?%", t)                              # no "-0.00%", no "+0.0%"
        if x and looks_zero:
            assert t.startswith("less than") or float(t[:-1]) != 0, (x, d, t)
        elif x and not re.search(r"5$", f"{abs(x) * 100:.{d + 1}f}"):          # a tie may go either way in the two languages
            assert t == plain


def test_no_file_writes_its_own_percentages():
    for f in SITE.glob("*.js"):
        if f.name != "metrics.js":
            assert not re.search(r"toFixed\(d\)(\.replace\(.*?\))* \+ \"%\"", f.read_text()), f.name
    assert len(re.findall(r"window\.METRICS\.pct\(x, d, sign\)", "".join(f.read_text() for f in SITE.glob("*.js")))) == 8      # app, experts, invest, pro, school, sell, sim, simple; quick.js and quickgrade.js call it in their own way


# ------------------------------------------------------------------ the lessons, written for real records
VOID = {"input", "br", "hr", "img", "wbr"}
BLOCK = {"li", "p", "tr", "h2", "h3", "div", "summary", "table", "ul", "ol", "label"}


class Blocks(HTMLParser):
    """The text a reader of one wording sees, in blocks (a step, a paragraph, a table row); each block is a list of (text, shared number or None)."""
    def __init__(self, hide):
        super().__init__()
        self.hide, self.stack, self.blocks = hide, [], [("", [])]

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag in BLOCK:
            where = "table" if tag == "tr" else "formula" if "formula" in (a.get("class") or "") else "calc" if tag == "label" else ""
            self.blocks.append((where, []))
        if tag not in VOID:
            self.stack.append((tag, self.hide in (a.get("class") or "").split(), a.get("data-q")))

    def handle_endtag(self, tag):
        while self.stack and self.stack.pop()[0] != tag:
            pass
        if tag in BLOCK:
            self.blocks.append(("", []))

    def handle_data(self, data):
        if not any(h for _, h, _ in self.stack):
            self.blocks[-1][1].append((data, next((q for _, _, q in reversed(self.stack) if q), None)))


def read(html, wording):
    b = Blocks(("ln", "lp")[wording])
    b.feed(html)
    b.close()
    return [(w, x) for w, x in b.blocks if "".join(t for t, _ in x).strip()]


ABOUT = {"roe": r"ROE|return on equity", "beta": r"[Bb]eta|β", "vol": r"volatilit|swing|σ", "cost": r"cost", "growth": r"grow", "return": r"return|gain|earn", "rate": r"return|WACC|CAPM"}


def problems(rec):
    """What is wrong with the lessons of one record: bad words, a shared number without its words, two values for one of them, one that is not marked."""
    bad, seen, S = [], {}, rec["scope"]
    for les in rec["lessons"]:
        for w in (0, 1):
            for where, block in read(les["html"], w):
                text = re.sub(r"\s+", " ", "".join(t for t, _ in block))
                loose = " ".join(t for t, q in block if not q)
                at = (rec["id"], les["id"], w)
                if re.search(r"undefined|NaN|\bnull\b|\[object|Infinity", text):
                    bad.append((*at, "word", text[:200]))
                marked = {q: t for t, q in block if q}
                for q, t in marked.items():
                    if t == "not known":
                        bad.append((*at, "missing " + q, text[:200]))
                    if S[q]["words"][w] not in text and not (q == "rate.wacc" and "WACC" in text):
                        bad.append((*at, "no words for " + q, text[:200]))
                    if seen.setdefault(q, t) != t:
                        bad.append((*at, f"{q}: {t} and {seen[q]}", ""))
                if where:                       # tables, formulas and the boxes of calculators have their own headings
                    continue
                for q, x in S.items():
                    if x["v"] is None or abs(x["v"]) < 1e-4:
                        continue
                    kind = q.split(".")[0]
                    said = [f"{abs(x['v']):.2f}"] if kind == "beta" else [f"{abs(x['v']) * 100:.{d}f}%" for d in range(x["d"] + 1)]
                    for s in said:              # three digits at least: a shorter one is as often the round number of an example
                        if len(re.sub(r"\D", "", s).lstrip("0")) >= 3 - (kind == "beta") and s not in marked.values() and re.search(r"(?<![\d.,])" + re.escape(s) + r"(?!\d)", loose) and re.search(ABOUT[kind], text):
                            bad.append((*at, f"{q} = {s} is not marked", text[:260]))
    return bad


FX = json.loads((Path(__file__).parent / "fixtures" / "lesson_records.json").read_text(encoding="utf-8"))      # real records of Dec 23, 2026, cut down to the fields the lessons read
REC = {r["id"]: r for r in FX["records"]}
ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def out(tmp_path_factory):
    if not NODE:
        pytest.skip("node is not installed")
    return {r["id"]: r for r in js("lessons", FX, tmp_path_factory.mktemp("lessons"))}


def les(rec, id_, w):
    """The text of one lesson in one wording, every block on its own line."""
    html = next(x["html"] for x in rec["lessons"] if x["id"] == id_)
    return "\n".join(re.sub(r"\s+", " ", "".join(t for t, _ in b)).strip() for _, b in read(html, w))


def val(id_, n, key=None):
    e = REC[id_]["equations"][str(n)]
    return e.get("value") if key is None else e.get("detail", {}).get(key)


def test_every_number_that_several_lessons_show_says_what_it_covers(out):
    """Return on equity, beta, volatility, cost, growth, returns and rates: each carries its window or basis, has one value in all lessons, and
    is written through the shared list. A US stock, a fund, a leveraged fund, a bank, Hong Kong stocks with and without options, and one with little data."""
    assert len(out) == 12
    bad = [p for rec in out.values() for p in problems(rec)]
    # two different numbers can have the same digits; these were looked up one by one
    same = {("US:AAPL", "garch", "vol.day"), ("US:SPY", "volatility", "vol.day"), ("HK:2630", "garch", "vol.day"), ("HK:0002", "diversify", "vol.option")}
    bad = [b for b in bad if (b[0], b[1], b[3].split(" ")[0]) not in same]
    assert not bad, "\n".join(map(str, bad[:12]))
    for rec in out.values():
        assert {n for x in rec["lessons"] for n in x["eqs"]} == set(range(1, 91)) and len(rec["lessons"]) == 29


def test_an_estimate_from_the_vix_is_never_called_implied_volatility(out):
    title = lambda i, w: next(x["title"][w] for x in out[i]["lessons"] if x["id"] == "options")
    for i in ("US:AAPL", "US:COST", "US:SPY"):
        assert "VIX-based proxy" in title(i, 0) and "estimate from the VIX" in title(i, 1) and "mplied" not in title(i, 0) + title(i, 1)
        pro, plain = les(out[i], "options", 0), les(out[i], "options", 1)
        assert "It is not the option market's own price for this" in pro and "This is not the market's own option price for this" in plain
        v, (level, beta, said) = val(i, 27), map(float, re.search(r"VIX ([\d.]+) .* beta (-?[\d.]+), plus its own non-market volatility (\d+)%", REC[i]["equations"]["27"]["note"]).groups())
        own = math.sqrt(max(v * v - (beta * level / 100) ** 2, 0))
        own = own if abs(own - said / 100) < 0.0051 else said / 100                                # the engine's own figure, in whole percents
        for t in (pro, plain):
            assert f"× {level:.1f}%)² + {own * 100:.1f}%" in t and f"= {v * 100:.1f}% (" in t and not re.search(r"implied volatility (\([^)]*\) )?(of|:)", t)
            assert "options market expects" not in t and "Option-implied move" not in t
    i = "HK:1928"                             # its own option prices from the exchange: the usual words stay
    assert "implied volatility" in title(i, 0) and "VIX" not in title(i, 0) + les(out[i], "options", 0).split("The four betas")[0]
    assert f"implied volatility (Eq 27): {val(i, 27) * 100:.1f}% (from its option prices" in les(out[i], "options", 0)
    assert "No options are listed" in les(out["HK:1112"], "options", 0)


@pytest.mark.skipif(not NODE, reason="node is not installed")
def test_the_eq_27_line_and_its_note_say_estimate_too(tmp_path):
    ids = ["US:AAPL", "HK:1928"]
    note = REC["US:AAPL"]["equations"]["27"]["note"]
    a, b, n = call(tmp_path, *[["SIMPLE", "explain", [27, {**REC[i]["equations"]["27"], "status": "used"}, REC[i]]] for i in ids], ["WORDS", "tr", [note]])
    assert "VIX-based proxy" in a and "estimate from the VIX" in a and "mplied" not in a and "mplied" in b and "VIX" not in b
    assert "VIX-based proxy" in n[0] and "estimate from the VIX" in n[1] and "options market" not in n[0] + n[1]
    assert re.findall(r"[\d.]+", n[0].replace("30-day", "")) == re.findall(r"[\d.]+", n[1].replace("30-day", ""))


def test_dupont_multiplies_to_the_return_on_equity_used_everywhere(out):
    for i in ("US:AAPL", "US:COST", "HK:0002", "HK:0565"):
        p, y = REC[i]["financials"]["years"][-2:]
        last = 1 / val(i, 9, "dupont_asset_turnover") * y["revenue"]
        both = bool(p.get("net_income") and p.get("roa"))
        assets = (p["net_income"] / p["roa"] + last) / 2 if both else last                               # average of the two year-ends, where both are known
        assert out[i]["dupont"]["assets"] == both
        margin, turnover, mult = y["net_income"] / y["revenue"], y["revenue"] / assets, assets / (y["net_income"] / y["roe"])
        assert abs(margin * turnover * mult - y["roe"]) < 1e-9 and abs(y["roe"] - val(i, 9, "roe_avg_equity")) < 1e-9
        for w in (0, 1):
            t = les(out[i], "othervalue", w)
            assert all(x in t for x in (f"{margin * 100:.1f}%", f" {turnover:.2f} ", f" {mult:.2f} = ROE of {y['roe'] * 100:.1f}% (last full year"))
            assert (("averages of the last two year-ends", "average of the last two year-ends") if both else ("assets are the year-end figure, because the earlier year is missing", "what it owns is the year-end figure, because the earlier year is missing"))[w] in t
    for i in ("US:AZO", "HK:2595"):           # equity below zero: a ratio would mislead (HK:2595 made a loss, the ratio says +2,533%)
        for id_ in ("othervalue", "workflow")[:2 if i == "US:AZO" else 1]:       # without a revenue figure the workflow has no such line
            assert "not meaningful, because shareholders' equity is negative" in les(out[i], id_, 0) and "owes more than it owns" in les(out[i], id_, 1)
        assert out[i]["dupont"] is None and out[i]["scope"]["roe.avg"]["v"] is None
    d = out["HK:2630"]["dupont"]                # one year on file: year-end figures, and the text says why
    assert not d["assets"] and not d["equity"] and abs(d["margin"] * d["turnover"] * d["multiplier"] - val("HK:2630", 9, "dupont_roe")) < 1e-9
    assert "year-end figures, because the earlier year is missing" in les(out["HK:2630"], "othervalue", 0)
    assert all("last two year-ends" not in les(out["HK:2630"], "workflow", w) for w in (0, 1))


def test_the_four_betas_stand_side_by_side_in_four_lessons(out):
    for i, rec in out.items():
        rows = []
        for id_ in ("capm", "regimes", "factors", "options"):
            assert f"The four betas of this {'fund' if REC[i].get('is_etf') else 'stock'}" in les(rec, id_, 1)
            html = next(x["html"] for x in rec["lessons"] if x["id"] == id_)
            rows.append(re.findall(r'<td class="num">(?:<b><span data-q="(beta\.\w+)">)?([^<]*)', html[html.index('class="betas"'):]))
        assert all(r == rows[0] for r in rows) and len(rows[0]) == 4
        want = {"beta.capm": val(i, 16, "beta_used"), "beta.now": val(i, 23), "beta.six": (val(i, 17, "loadings") or {}).get("MKT")}
        assert all(dict(rows[0])[k] == f"{v:.2f}".replace("-0.00", "0.00") for k, v in want.items() if v is not None)
    assert "not used in Hong Kong" in les(out["HK:0005"], "capm", 0)


def test_one_day_and_one_year_volatility_are_compared_in_words(out):
    ways = set()
    for i, rec in out.items():
        r = REC[i]
        day, year = r["short_term"]["horizons"]["1"]["sigma"] * math.sqrt(252), r["forecast"]["volatility"]["sigma_1y"]
        way = "calm periods end" if day < 0.95 * year else "turbulent periods fade" if day > 1.05 * year else "the two are close"
        ways.add(way)
        for id_ in ("garch", "var", "workflow"):
            line = next(x for x in les(rec, id_, 0).split("\n") if x.startswith("One day against one year"))
            assert line.startswith(f"One day against one year: {day * 100:.1f}% (") and f"{year * 100:.1f}% (forecast for the next year)" in line and way.lower() in line.lower()
        for w in (0, 1):                      # the 2% move of lesson 3 is an example, and says so
            assert all("What if" in x and re.search("not a forecast|not our forecast", x) for x in les(rec, "garch", w).split("\n") if "0.02²" in x)
    assert len(ways) >= 2


def test_a_growth_rate_nobody_can_keep_up_comes_with_a_warning(out):
    src = (ROOT / "engine/pipeline/analyze.py").read_text(encoding="utf-8")
    assert "np.clip(g1, -0.05, 0.15)" in src and "np.clip(cagr, -0.05, 0.25)" in src         # the limits the warning names
    seen = set()
    for i, rec in out.items():
        g = val(i, 9)
        if g is None or REC[i].get("is_etf"):
            continue
        seen.add(g > 0.25)
        for w in (0, 1):
            assert (("No company sustains this", "No company keeps this up")[w] + ". The valuation uses 15% at most with the Cautious method and 25% with the Growth-friendly method." in les(rec, "othervalue", w)) == (g > 0.25), (i, g)
    assert seen == {True, False}


def test_the_lesson_about_scores_shows_the_published_score_and_its_sum(out):
    row_of = {i: (FX["ctx"][r["market"]]["quick"]["rows"] or {}).get(i) for i, r in REC.items()}
    caps = set()
    for i, row in row_of.items():
        if not row:
            assert "not available" in les(out[i], "score", 0) or "not known" in les(out[i], "score", 0)
            continue
        s, lab = sum(row["pts"].values()), row["v"]
        assert round(s) == row["raw"] and row["g"] == (min(row["raw"], row["cap"]) if row["cap"] else row["raw"])
        caps.add(row["cap"])
        for w in (0, 1):
            t = les(out[i], "score", w)
            assert f"= {s:.2f}, rounded {row['raw']}." in t and f"{row['g']} of 100: {lab}" in t and ("A limit applies: %s at most" % row["cap"] in t) == bool(row["cap"])
            assert re.search(rf"score is {row['g']}, and the label is {lab}(?: \((?:US|Hong Kong): (?:too few past trades|[^)]*after costs)\))?\.|Score {row['g']}, label {lab}(?: \((?:US|Hong Kong): (?:too few past trades|[^)]*after costs)\))?\.", t)
            assert "must be earned in each market's own test" in t
            assert f"{REC[i]['scorecard']['score']:.0f} of 100: {REC[i]['scorecard']['rating']}" in t
    assert None in caps and len(caps) >= 2
    labels = (ROOT / "engine/pipeline/score.py").read_text(encoding="utf-8")
    for n, word in ((75, "Strong Buy"), (60, "Buy"), (45, "Hold"), (30, "Reduce")):
        assert re.search(rf'\(\s*{n}\s*,\s*"{word}"', labels) and f"{word} from {n}" in les(out["US:AAPL"], "score", 1)


def test_the_words_of_the_label_come_from_the_shared_rule(tmp_path, out):
    """A market that has not earned a word: the lesson shows what site/quickgrade.js says, not a list of its own."""
    code = (SITE / "school.js").read_text(encoding="utf-8")
    assert "G.label(s, (row || {}).no)" in code and "No tested gain" not in code and not re.search(r"Buy from 70|Watch from 60", code)


def test_equations_87_to_89_are_worked_out_in_their_lessons(out):
    for i, rec in out.items():
        u, year = REC[i]["scorecard"].get("uncertainty"), REC[i]["forecast"]["volatility"]["sigma_1y"]
        c = val(i, 87)
        for w in (0, 1):
            assert c is None or f"c = {c:.3f} times the model" in les(rec, "testing", w)
            t = les(rec, "workflow", w)
            if u and not REC[i].get("is_etf"):
                p = u["parts"]
                if None not in p.values():
                    assert abs(math.sqrt(sum(p[k] ** 2 for k in ("models", "market", "price"))) - u["value"]) < 2e-3 and abs(p["price"] - year / 2) < 2e-3
                assert f"= {u['value']:.3f}: {u['level']}" in t
            assert ("not used for this company" in les(rec, "othervalue", w)) == (val(i, 88) is None and not REC[i].get("is_etf"))
    pb, per = val("HK:0005", 88), val("HK:0005", 88, "value_per_share")
    assert f"HKD {per / pb:.2f} × {pb:.3f} = HKD {per:.2f}" in les(out["HK:0005"], "othervalue", 1) and abs(per / pb - val("HK:0005", 8, "book_per_share")) < 0.01


def test_the_capm_sum_shows_the_least_premium_where_it_applies(out):
    i = "US:COST"
    rf, b, erp, re_ = val(i, 16, "rf"), val(i, 16, "beta_used"), val(i, 16, "erp"), val(i, 16)
    assert re_ - rf - b * erp > 1e-3 and abs(re_ - rf - 0.03) < 1e-9
    for w in (0, 1):
        assert f"= {(rf + b * erp) * 100:.2f}%. " in les(out[i], "capm", w) and f"less than r_f + 3%, so here it is {re_ * 100:.2f}%" in les(out[i], "capm", w)


def test_the_position_size_of_the_lesson_is_the_one_of_the_score(out):
    """A Hold rating and a low confidence cut the Kelly part only, not the smallest of all the limits (AAPL: 6.3%, not "6.3%, cut in half")."""
    for i, rec in REC.items():
        z, texts = rec["scorecard"]["sizing"], [les(out[i], "kelly", w) for w in (0, 1)]
        w = z["example_100k_balanced"]["weight_target"]
        for t in texts:
            assert "halved" not in t and "cut in half" not in t
            assert (f"→ {w * 100:.1f}% of" in t) == bool(z["allowed"]), (i, w)
        if not z["allowed"]:
            assert "the rating precludes a purchase" in texts[0] and "the rating says not to buy it at all" in texts[1]
    for t in (les(out["US:AAPL"], "kelly", w) for w in (0, 1)):
        assert "× 0.75" in t and "medium" in t and "× 0.50" in t and "Hold" in t and re.search(r"= 10\.9%\. (These factors apply|Only the Kelly amount)", t)
    assert "× 0.50" not in les(out["US:SPY"], "kelly", 0).split("Risk budget")[0].split("inputs are uncertain")[1].split("\n", 1)[1]      # High confidence and Buy: no further cut


def test_the_altman_lesson_shows_the_formula_that_was_used(out):
    for i, mfr in (("US:AAPL", True), ("US:COST", False), ("HK:1928", False)):      # the engine's own note says which of the two it was
        assert REC[i]["equations"]["12"]["note"].startswith("Z (manufacturer)") == mfr
        for w in (0, 1):
            t = les(out[i], "health", w)
            assert ("1.2·X₁ + 1.4·X₂ + 3.3·X₃ + 0.6·X₄ + 1.0·X₅" in t and "above 2.99 safe" in t and "below 1.81" in t) == mfr
            assert ("6.56·X₁ + 3.26·X₂ + 6.72·X₃ + 1.05·X₄" in t and "above 2.6 safe" in t and "below 1.1 " in t) != mfr
            assert f"{'Z' if mfr else 'Z″'} = {val(i, 12):.2f}, " in t


def test_dupont_reads_the_engines_own_averages(out, tmp_path):
    """New files hold averages (and say so), older ones year-end figures: the lesson says the same with both."""
    r = json.loads(json.dumps(REC["US:AAPL"]))
    d, was = r["equations"]["9"]["detail"], out["US:AAPL"]["dupont"]
    d.update(dupont_asset_turnover=was["turnover"], dupont_equity_multiplier=was["multiplier"], dupont_roe=d["roe_avg_equity"], dupont_average_assets=True, dupont_average_equity=True)
    now = js("lessons", {**FX, "records": [r]}, tmp_path)[0]
    assert now["dupont"] == pytest.approx(was) and les(now, "othervalue", 1) == les(out["US:AAPL"], "othervalue", 1)
    d.update(dupont_average_assets=False, dupont_average_equity=False)
    assert "are year-end figures, because the earlier year is missing" in les(js("lessons", {**FX, "records": [r]}, tmp_path)[0], "othervalue", 1)


def test_the_risk_premium_names_its_real_source(out):
    for w, (own, his) in enumerate((("covered companies", "Damodaran's published estimate"), ("Worked out from the prices of", "The published estimate of Professor Aswath Damodaran"))):
        us, hk = (next(x for x in les(out[i], "capm", w).split("\n") if "ERP = " in x and "Eq 40" in x) for i in ("US:AAPL", "HK:0002"))
        assert his in us and own not in us and own in hk and his not in hk, (us, hk)


def test_the_share_of_right_directions_is_the_measured_one(out, tmp_path):
    for i, want in (("US:AAPL", "50.7% to 50.9%"), ("HK:0002", "49.2% to 51.2%")):
        for w in (0, 1):
            t = les(out[i], "testing", w)
            assert want in t and "50–54%" not in t
    ctx = json.loads(json.dumps(FX["ctx"]))
    ctx["US"]["mk"]["short"]["horizons"] = {"1": {"direction_hit_rate": None}}
    t = les(js("lessons", {"records": [REC["US:AAPL"]], "ctx": ctx}, tmp_path)[0], "testing", 1)
    assert "they get no say in that" in t and "of the time in tests" not in t


def test_a_p_value_is_never_rounded_onto_the_line_it_is_compared_with(tmp_path):
    want = {.0488: "0.049", .0512: "0.051", .04996: "0.04996", .05004: "0.05004", .356: "0.36", .979: "0.98", .012: "0.01", .004: "0.004", .0004: "less than 0.001", .05: "0.05"}
    assert call(tmp_path, *[["SCHOOL", "pval", [p]] for p in want]) == list(want.values())
