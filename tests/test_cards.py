"""The tabs Trade, 1 year, Company and Score, the Invest page and the math page: typed values, the price a calculation
starts from, the direct answers and the sentences beside the numbers. They run in Node.js (skipped where it is missing)."""
import json
import math
import re
import subprocess
from pathlib import Path

import pytest

from tests.test_site_js import NODE, js

SITE = Path(__file__).resolve().parents[1] / "site"
pytestmark = pytest.mark.skipif(NODE is None, reason="Node.js not installed")


def call(tmp_path, *calls):
    return js("cards", [list(c) for c in calls], tmp_path)


def two(html):
    """(Pro, Plain) as a reader sees them: the other wording and all tags removed."""
    t = str.maketrans({"\u00a0": " "})
    pro = re.sub(r'<(span|p|li)[^>]*class="[^"]*\bln\b[^"]*"[^>]*>.*?</\1>', "", html, flags=re.S)
    plain = re.sub(r'<(span|p|li)[^>]*class="[^"]*\blp\b[^"]*"[^>]*>.*?</\1>', "", html, flags=re.S)
    return tuple(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", x)).translate(t).strip() for x in (pro, plain))


# ------------------------------------------------------------------ what a reader types
def test_a_value_outside_the_limits_is_refused_with_a_message_and_never_replaced(tmp_path):
    o = {"min": 0.1, "max": 5, "unit": "%", "keep": "1%"}
    r = call(tmp_path, ["SIMPLE", "check", ["50", o]], ["SIMPLE", "check", ["2.5", o]], ["SIMPLE", "check", ["", o]], ["SIMPLE", "check", ["", {**o, "empty": None}]],
             ["SIMPLE", "check", ["0", {"above": 0, "max": 100}]], ["SIMPLE", "check", ["abc", o]], ["SIMPLE", "check", ["", {**o, "empty": 7}, True]])
    assert not r[0]["ok"] and r[0]["v"] is None
    for text in r[0]["say"]:
        assert "from 0.1% to 5%" in text and "1%" in text
    assert r[1] == {"ok": True, "v": 2.5}
    assert not r[2]["ok"]                                  # empty where a number is needed
    assert r[3] == {"ok": True, "v": None}                 # empty where that means "none"
    assert not r[4]["ok"] and "above 0 and up to 100" in r[4]["say"][0]
    assert not r[5]["ok"]
    assert not r[6]["ok"]                                  # the browser says the text is no number


def test_costs_outside_the_limits_are_ignored_even_if_an_older_visit_saved_them(tmp_path):
    lim = js("cards", [["FEES", "get", [{"market": "HK", "currency": "HKD", "price": 100, "short_term": {}}]]], tmp_path)[0]
    assert 0 <= lim["brokerage"] <= 0.05 and lim["position"] >= 1
    code = """global.window = {}; const store = { "fees:HK": JSON.stringify({ brokerage: 5, minComm: 99999, position: -4, exchange_stamp: 0.0011 }) };
      global.localStorage = { getItem: (k) => store[k] || null, setItem() {}, removeItem() {} }; require("./site/lang.js"); window.localStorage = global.localStorage;
      const F = require("./site/fees.js"); console.log(JSON.stringify(F.get({ market: "HK", currency: "HKD", price: 100, short_term: {} })));"""
    x = json.loads(subprocess.run([NODE, "-e", code], capture_output=True, text=True, check=True).stdout)
    assert x["brokerage"] == lim["brokerage"] and x["minComm"] == lim["minComm"] and x["position"] == lim["position"] and x["exchange"] == 0.0011


# ------------------------------------------------------------------ the starting price is the one in the header
def test_the_starting_price_is_the_headers_or_the_dated_close(tmp_path):
    r = {"price": 360.6, "price_date": "2026-12-23"}
    a, b, c = call(tmp_path, ["SIMPLE", "fromHeader", [r, {"price": 357.6, "kind": "live", "at": "10:40 HKT", "date": "2026-12-24"}]],
                   ["SIMPLE", "fromHeader", [r, {"price": 360.6, "kind": "close", "date": "2026-12-23"}]], ["SIMPLE", "fromHeader", [r, None]])
    assert a["price"] == 357.6 and a["live"] and all("10:40 HKT" in x for x in a["when"])
    for x in (b, c):
        assert x["price"] == 360.6 and not x["live"] and all("Dec 23, 2026" in w for w in x["when"])


# ------------------------------------------------------------------ "as promised" needs both promises
def test_a_missed_bad_case_is_never_called_as_promised(tmp_path):
    ok = {"n": 250, "inside_rate": 0.8, "breach_05_rate": 0.056, "kupiec_05_pvalue": 0.66, "pass": True}
    r = call(tmp_path, ["SELLCORE", "promises", [ok]], ["SELLCORE", "promises", [{**ok, "breach_05_rate": 0.1, "kupiec_05_pvalue": 0.002}]],
             ["SELLCORE", "promises", [{"n": 50, "inside_rate": 0.74, "breach_05_rate": 0.1, "kupiec_05_pvalue": 0.16, "pass": True}]],
             ["SELLCORE", "promises", [{**ok, "inside_rate": 0.7, "pass": False}]], ["SELLCORE", "promises", [{"n": 12, "inside_rate": 0.8, "breach_05_rate": 0.0, "pass": True}]],
             ["SELLCORE", "promises", [{"n": 250, "inside_rate": 0.8, "breach_05_rate": 0.1, "pass": True}]], ["SELLCORE", "promises", [{"n": 500, "inside_rate": 0.8, "pass": True}]])
    assert r[0]["off"] == [] and not r[0]["few"]
    assert r[1]["off"] == ["often"]
    assert r[2]["off"] == [] and r[2]["few"] and r[2]["seen"] == 5 and math.isclose(r[2]["due"], 2.5)      # 10% instead of 5%, but only 50 tests: cannot tell
    assert r[3]["off"] == ["narrow"]
    assert r[4]["few"] and r[4]["fewRange"]
    assert r[5]["off"] == ["often"]                        # without the stored test the same test is done here
    assert r[6]["few"] and r[6]["seen"] is None            # the bad case was not measured: no "as promised"


# ------------------------------------------------------------------ the simulator's picture
def test_the_two_names_under_the_simulators_chart_never_touch(tmp_path):
    band = {"values": [[0.95 + 0.02 * k] * 5 for k in range(5)]}
    for width in (320, 366, 720):
        for start in ("now", "last close"):
            svg = call(tmp_path, ["SIMUI", "svgPaths", [[100 + k % 3 for k in range(20)], None, band, [], 101, None, None, "HKD", 5, None, width, start]])[0]
            assert f'viewBox="0 0 {width} ' in svg and "today" not in svg
            assert all(float(x) >= 11 for x in re.findall(r'font-size="([\d.]+)"', svg))      # one unit is one pixel, so 11 is 11 px
            x, anchor = re.search(r'<text x="([\d.]+)" y="[\d.]+" text-anchor="(\w+)"[^>]*>' + start, svg).groups()
            right = float(x) + (0 if anchor == "end" else len(start) * 3.1)
            end = float(re.search(r'<text x="([\d.]+)"[^>]*text-anchor="end"[^>]*>\+5 trading days', svg).group(1))
            assert right <= end - len("+5 trading days") * 5.6


# ------------------------------------------------------------------ how much to buy
def stock(**k):
    """A Hong Kong share rated Hold, with the fields the size card reads."""
    prof = {n: {"kelly_fraction": f, "max_weight": m, "es_budget": e} for n, f, m, e in (("conservative", .25, .05, .02), ("balanced", .5, .10, .04), ("aggressive", .75, .15, .06))}
    h = {"expected_net": 0.004, "expected_gross": 0.007, "es_99": 0.13, "prob_net_gain": 0.5}
    si = {"mu_excess": 0.0677, "sigma2": 0.1135, "param_var": 0.04, "es99": 0.627, "price": 360.6, "lot_size": 100, "adv_value": 8e9}
    r = {"id": "HK:0700", "symbol": "0700", "market": "HK", "currency": "HKD", "price": 360.6, "price_date": "2026-12-23", "board_lot": 100, "price_step": 0.2,
         "scorecard": {"rating": "Hold", "score": 53, "confidence_multiplier": 0.8, "sizing": {"allowed": True, "rating_factor": 0.5, "liquidity_share_of_adv": 0.02, "profiles": prof}},
         "sizing_inputs": si, "sizing_by_horizon": {"5": {"mu_excess": 0.02, "sigma2": 0.02, "param_var": 0, "es99": 0.13}, "252": {}},
         "short_term": {"round_trip_cost": 0.0034, "spread": 0.0008, "horizons": {"5": h}}, "forecast": {"expected_total_return": 0.102, "es_99": 0.627, "round_trip_cost": 0.0034}}
    r.update(k)
    return r


def card(tmp_path, r, **o):
    o = {"pv": 100000, "prof": "balanced", "hz": "252", "quick": None, "from": {"price": 357.6, "live": True, "when": ["latest delayed quote, 10:40 HKT", "latest price, 10:40 HKT"]}, **o}
    return two(call(tmp_path, ["INVEST", "sizeHTML", [r, o]])[0])


def test_no_shares_comes_with_the_amount_that_would_buy_one_lot(tmp_path):
    r = stock()
    si = {**r["sizing_inputs"], "price": 357.6}
    n = call(tmp_path, ["INVEST", "needed", [si, r["scorecard"], "balanced"]])[0]
    at, below = call(tmp_path, ["INVEST", "size", [si, r["scorecard"], "balanced", n["total"]]], ["INVEST", "size", [si, r["scorecard"], "balanced", n["total"] * 0.985]])
    assert n["one"] == 35760 and at["lots"] == 1 and below["lots"] == 0      # the smallest amount, not just any
    for text in card(tmp_path, r):
        assert "0 shares" in text and "HKD 35,760" in text and f"HKD {n['total']:,.0f}" in text and "10:40 HKT" in text
    thin = stock(sizing_inputs={**r["sizing_inputs"], "adv_value": 1e6})      # one lot is more than 2% of a day's trading: no amount helps
    assert call(tmp_path, ["INVEST", "needed", [thin["sizing_inputs"], thin["scorecard"], "balanced"]])[0]["why"] == "liquidity_cap"
    sc = {**r["scorecard"], "rating": "Reduce", "sizing": {**r["scorecard"]["sizing"], "allowed": False, "rating_factor": 0}}
    for text in card(tmp_path, stock(scorecard=sc)):
        assert "0 shares" in text and "about HKD" not in text and "rating" in text


def test_the_rating_is_named_only_as_what_it_does(tmp_path):
    r = stock()
    pro, plain = card(tmp_path, r, pv=5e6)
    assert "lower still and sets the size" in pro and "even smaller and decides the size" in plain      # the very-bad-year limit decides, not the Hold
    low = stock(sizing_inputs={**r["sizing_inputs"], "mu_excess": 0.02})
    pro, plain = card(tmp_path, low, pv=5e6)
    assert "that sets this size" in pro and "that decides the size here" in plain
    sc = {**r["scorecard"], "rating": "Buy", "sizing": {**r["scorecard"]["sizing"], "rating_factor": 1}}
    assert "halve" not in " ".join(card(tmp_path, stock(scorecard=sc), pv=5e6))


def test_a_size_for_up_to_a_week_stands_beside_the_quick_trade_label(tmp_path):
    r = stock()
    for text in card(tmp_path, r, pv=5e6, hz="5", quick={"label": "Avoid", "score": 50}):
        assert "Avoid (50 of 100)" in text and text.lower().count("if you buy anyway") == 2 and "1 lots" not in text
    for text in card(tmp_path, r, pv=5e6, hz="5", quick={"label": "Buy", "score": 75}):
        assert "Buy (75 of 100)" in text and "anyway" not in text
    assert "no quick-trade score" in card(tmp_path, r, hz="5")[1].lower()
    assert "quick-trade" not in card(tmp_path, r, pv=5e6)[1]      # a year is not a quick trade
    one = card(tmp_path, r, pv=700000)[1]
    assert re.search(r"100 shares ?1 lot ×", one)


# ------------------------------------------------------------------ from the opinions to the number at the top
def test_the_steps_end_on_the_expected_return_at_the_top(tmp_path):
    s, prior, post = 0.6312778998507067, 0.1255851572935909, -0.0575646989478324
    total = math.exp(post + s * s / 2) - 1
    f = {"volatility": {"sigma_1y": s}, "prior_expected_return": prior, "posterior_log_mean": post, "expected_total_return": total, "alpha_cross_sectional": 0.02,
         "view_weights": {"prior": 0.775, "cross-sectional model": 0.184, "ARIMA time series": 0.041}}
    r = {"symbol": "NVDA", "market": "US", "forecast": f, "equations": {"31": {"status": "used", "value": post, "detail": {"prior": -0.081, "w_prior": 0.775, "w_cross-sectional model": 0.184, "w_ARIMA time series": 0.041}}}}
    m, text = call(tmp_path, ["SIMPLE", "mix", [r]], ["SIMPLE", "explain", [31, r["equations"]["31"], r]])
    assert math.isclose(math.exp(m["post"] + m["half"]) - 1, m["total"]) and math.isclose(m["prior"], math.log(1 + prior) - s * s / 2)
    assert m["merged"] is None and len(m["weights"]) == 3
    for t in two(text):
        assert "-5.6%" in t and "+15.2%" in t
    fund = {**r, "is_etf": True, "forecast": {**f, "alpha_cross_sectional": 0}}
    m, res = call(tmp_path, ["SIMPLE", "mix", [fund]], ["SIMPLE", "results", [fund]])
    w = dict(m["weights"])
    assert math.isclose(m["merged"], 0.184) and math.isclose(w["prior"], 0.959) and "cross-sectional model" not in w      # a model that isn't used never "counts 18.4%"
    assert "w_cross-sectional model" not in res["31"]["detail"] and math.isclose(res["31"]["detail"]["w_prior"], 0.959)


def test_the_count_of_methods_adds_up_to_all_of_them(tmp_path):
    r = stock(equations={str(n): {"status": "used", "value": 1} for n in range(1, 91) if n not in (61, 62)})
    r["scorecard"]["sizing"]["profiles"]["balanced"]["es_budget"] = 0.04
    res, line = call(tmp_path, ["SIMPLE", "results", [r]], ["SIMPLE", "coverageLine", [r]])
    assert len(res) == 90 and math.isclose(res["61"]["value"], 0.0677 / 0.1535) and math.isclose(res["62"]["value"], 0.04 / 0.627)
    for t in two(line):
        assert sum(int(x) for x in re.findall(r"\b\d+\b", t)) == 90


def test_the_checklist_and_the_trade_tab_give_the_same_results_day_move():
    for f in ("pro.js", "invest.js"):
        for x in re.findall(r"[^;\n]*st\.results_day_variance_ratio\)[^;\n]*", (SITE / f).read_text()):
            assert "Math.sqrt(st.results_day_variance_ratio)" in x, x


def test_the_plain_score_table_has_no_equation_numbers():
    app = (SITE / "app.js").read_text()
    assert r"esc(d[1].replace(/\s*\(Eq [^)]*\)/g" in app


# ------------------------------------------------------------------ the Invest page
def test_a_gain_is_never_called_a_loss_and_the_two_very_bad_cases_are_told_apart(tmp_path):
    def s(var, es, q):
        return {"var_95": var, "es_99": es, "quantiles": {"0.01": q}}
    normal, calm = call(tmp_path, ["INVEST", "badCases", [s(.1228, .3938, -.2550), 10000, "USD"]], ["INVEST", "badCases", [s(-.0132, .0139, -.0009), 20000, "HKD"]])
    for t in (re.sub("<[^>]+>", "", x) for x in normal):
        assert "USD 1,228 or more" in t and "a loss of about USD 2,550" in t.replace("loss of USD", "loss of about USD") and "USD 3,938" in t and "average" in t
    for t in (re.sub("<[^>]+>", "", x) for x in calm):
        assert "-HKD" not in t and "no loss" in t and re.search(r"gain of (about )?HKD 264", t) and "HKD 278" in t


def test_a_mix_cannot_lose_more_than_the_money_in_it_and_its_average_is_that_of_the_table(tmp_path):
    # USD 50 in two very volatile stocks showed "their average is a loss of about USD 55" (Dec 24, 2026)
    hold = [{"i": i, "amount": 25, "expected_gross": .10 + .02 * i, "sigma": .75, "cost": .001} for i in (0, 1)]
    s = call(tmp_path, ["INVEST", "simulate", [hold, [[1, .7], [.7, 1]], .04, 50, 6000]])[0]
    assert .7 < s["es_99"] <= 1 and s["quantiles"]["0.01"] >= -1
    assert s["expected"] == pytest.approx(.11 - .001)      # the sum of the holdings' own averages, not the luck of the draws


def test_the_amount_for_every_holding_really_buys_every_holding(tmp_path):
    P = {"max_weight": .10, "sector_cap": .25, "corr": [], "positions": [
        {"id": "US:A", "weight": .10, "price": 90, "sector": "a", "expected_gross": .08, "sigma": .2, "cost": .001}, {"id": "US:B", "weight": .05, "price": 700, "sector": "b", "expected_gross": .08, "sigma": .2, "cost": .001},
        {"id": "US:C", "weight": .08, "price": 300, "sector": "c", "expected_gross": .08, "sigma": .2, "cost": .001}]}
    a = call(tmp_path, ["INVEST", "amountForAll", [P, 2000, False]])[0]
    now, then = call(tmp_path, ["INVEST", "executable", [P, 2000, False]], ["INVEST", "executable", [P, a, False]])
    assert any(x["shares"] == 0 for x in now) and all(x["shares"] > 0 for x in then) and a > 2000      # never less than what the reader typed


# ------------------------------------------------------------------ the math page
def test_one_point_less_growth_also_lowers_next_years_dividend(tmp_path):
    out = call(tmp_path, ["SCHOOL.CALCS", "gordon", [{"d": 2, "r": 9, "g": 2}]])[0]
    assert f"{2 * 1.02 / .07:.2f}" in out and f"{2 * 1.01 / .08:.2f}" in out and f"{2 * 1.02 / .08:.2f}" not in out


def test_a_margin_limit_that_is_passed_is_said_and_never_a_negative_fall(tmp_path):
    a, b = call(tmp_path, ["SCHOOL.CALCS", "lev", [{"L": 5, "m": 25, "R": -10, "b": 8}]], ["SCHOOL.CALCS", "lev", [{"L": 2, "m": 25, "R": -10, "b": 8}]])
    for t in two(a):
        assert "already passed" in t and "-6" not in t and "20%" in t
    for t in two(b):
        assert "33.3%" in t and "already" not in t


def test_every_box_of_every_calculator_has_limits(tmp_path):
    src = (SITE / "school.js").read_text()
    lim = json.loads(subprocess.run([NODE, "-e", "global.window = {}; for (const f of ['lang', 'equations', 'school']) require('./site/' + f + '.js'); console.log(JSON.stringify(window.SCHOOL.LIM))"], capture_output=True, text=True, check=True, cwd=SITE.parent).stdout)
    for name, inputs in re.findall(r'\$\{calc\("(\w+)", \[.*?\], (\[\[.*)\)\}', src):
        for k in re.findall(r'\["(\w+)", (?:\[|")', inputs):
            assert k in lim[name], (name, k)
    assert lim["div"]["rho"] == {"min": 0, "max": 1} and lim["regime"]["pc"]["max"] < 100
    r = call(tmp_path, ["SIMPLE", "check", ["1.45", lim["div"]["rho"]]], ["SIMPLE", "check", ["148", lim["regime"]["pc"]]], ["SIMPLE", "check", ["", lim["div"]["rho"]]])
    assert not any(x["ok"] for x in r)


def test_the_math_page_counts_its_lessons_and_equations_from_the_lists():
    src = (SITE / "school.js").read_text()
    covered = {int(n) for x in re.findall(r"eqs: \[([\d, ]*)\]", src) for n in x.split(",") if n.strip()}
    total = {int(n) for n in re.findall(r"\{n:(\d+), c:", (SITE / "equations.js").read_text())}
    assert covered == set(range(1, 91)) and total == set(range(1, 91))
    assert "every one of the site" not in src and "cover all ${nEq}" not in src and "|| 86" not in src


def test_the_example_company_is_found_by_name_and_a_miss_is_told(tmp_path):
    ix = [{"id": "HK:0700", "s": "0700", "n": "TENCENT"}, {"id": "US:AAPL", "s": "AAPL", "n": "Apple Inc."}, {"id": "HK:0939", "s": "0939", "n": "CHINA CON BANK"}, {"id": "HK:3988", "s": "3988", "n": "BANK OF CHINA"}]
    a, b, c, d = call(tmp_path, *[["SCHOOL", "find", [ix, t]] for t in ("Tencent", "700", "china", "XYZQ")])
    assert a["go"]["id"] == b["go"]["id"] == "HK:0700"
    assert c["go"] is None and c["found"] and len(c["list"]) == 2
    assert d["go"] is None and not d["found"]


def test_the_period_buttons_of_the_trade_tab_are_never_cut_off():
    assert re.search(r"\.sim-bar \.seg \{ flex-wrap: wrap; \}", (SITE / "style.css").read_text())
    for f in ("sell.js", "sim.js"):
        src = (SITE / f).read_text()
        assert all('class="sim-bar' in src[max(0, m.start() - 1500):m.start()] for m in re.finditer('class="seg"', src))
