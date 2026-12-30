"""The same answer everywhere on the stock page: cash against profit, a value nobody should believe, a debt that isn't known, the stars, the
steps to the expected return and the size of a trade with the reader's own fees."""
import copy
import json
import math
import re
import subprocess
from pathlib import Path

import pytest

from engine.pipeline import score as SC
from tests.test_cards import call, two
from tests.test_site_js import NODE
from tests.test_unknown import SURVIVE, bundle, js, record  # noqa: F401  (fixtures)

ROOT = Path(__file__).resolve().parents[1]
pytestmark = pytest.mark.skipif(NODE is None, reason="Node.js not installed")
ROIC, GROWTH, CHEAP = "check: Does it earn more on its money than that money costs?", "check: What growth does the price already assume?", "check: Is it cheap or expensive?"
VALUE_POINTS = ("fair_value_upside", "icc_spread", "earnings_yield")


def points(sc, *keys):
    return {c["criterion"]: c["points"] for s in sc["sections"] for c in s["criteria"] if c["criterion"] in keys}


# ------------------------------------------------------------------ 1. cash against profit
def test_cash_against_profit_only_where_it_means_something(record, tmp_path):
    def year(cc, ni, **kw):
        r = copy.deepcopy(dict(record, **kw))
        r["financials"]["years"][-1].update(cash_conversion=cc, net_income=ni)
        return r
    good, weak, burns, loss, loss2, bank = js({"records": [year(1.2, 5e8), year(0.4, 5e8), year(-3.0, 5e8), year(1.5, -5e8), year(-23.7, -5e8), year(-2.6, 5e8, financial=True)]}, tmp_path)["pages"]
    said = [" ".join(v for k, v in p.items() if k.startswith("report")) for p in (good, weak, burns, loss, loss2, bank)]
    assert "backed by real cash" in said[0] and "Only 40.0% of its profit" in said[1]
    assert "more cash left the business than came in" in said[2] and "Only -" not in said[2]
    for t in said[3:]:
        assert "real cash" not in t and "operating cash flow" not in t                      # a loss has no share that came in as cash
    for p in (loss, loss2, bank):
        assert p["row: Cash conversion"].endswith("n.m. no meaning")
    assert good["row: Cash conversion"].endswith("1.20")


# ------------------------------------------------------------------ 2. a value of more than 3 times the price
def test_a_value_nobody_believes_gets_the_points_of_an_unknown_value(record):
    def score(k, key="fair_value"):
        r = copy.deepcopy(record)
        r[key] = dict(r["fair_value"], value=k and r["price"] * k, upside=k and k - 1, upside_vs_market=k and k - 1)
        return SC.scorecard(r, {}, key)
    for key in ("fair_value", "fair_value_growth"):
        fine, wild = score(2.9, key), score(3.1, key)
        assert points(fine, "fair_value_upside")["fair_value_upside"] > 5
        assert set(points(wild, *VALUE_POINTS).values()) == {None}
        assert wild["sections"][0]["score"] == 10 and wild["sections"][1:] == fine["sections"][1:]
    assert SC.value_believed(3.0, 1.0) and not SC.value_believed(3.01, 1.0) and SC.value_believed(None, 1.0)
    assert f"MAX_VALUE_TO_PRICE = {SC.MAX_VALUE_TO_PRICE:g};" in (ROOT / "site/metrics.js").read_text()      # one limit for the page and the engine


def test_the_points_for_being_cheap_fade_out_between_2_and_3_times_the_price(record, tmp_path):
    def rec(k, key="fair_value"):
        r = copy.deepcopy(record)
        r[key] = dict(r["fair_value"], value=r["price"] * k, upside=k - 1, upside_vs_market=k - 1)
        r["scorecard"] = SC.scorecard(r, {}, key)
        return r
    for key in ("fair_value", "fair_value_growth"):
        got = {k: rec(k, key)["scorecard"] for k in (1.9, 2.0, 2.25, 2.5, 2.75, 2.99, 3.0, 3.01, 6.0)}
        val = {k: sc["sections"][0] for k, sc in got.items()}
        assert "before" not in val[1.9] and "before" not in val[2.0] and val[2.0]["score"] > 10                       # nothing changes up to 2 times
        for k, left in ((2.25, .75), (2.5, .5), (2.75, .25), (2.99, .01), (3.0, 0)):
            q = val[k]
            assert abs(q["score"] - (10 + (q["before"] - 10) * left)) < .011 and abs(q["belief"] - left) < 1e-6
        assert val[3.0]["score"] == val[3.01]["score"] == val[6.0]["score"] == 10 and abs(got[2.99]["score"] - got[3.01]["score"]) <= .2      # no step any more
        assert all(sc["sections"][1:] == got[1.9]["sections"][1:] for sc in got.values())                             # the rest of the score isn't touched
    # it only takes points away: a dear or doubtful one below the neutral half keeps its points
    r = rec(2.5)
    r["equations"].pop("39", None)
    r["signals"]["percentiles"]["ep"] = 0.0
    r["fair_value"]["upside_vs_market"] = -0.6
    low = SC.scorecard(r, {})["sections"][0]
    assert low["score"] < 10 and "before" not in low
    assert SC.value_belief(None, 1.0) == SC.value_belief(5.0, None) == 1.0
    # the page says how many points it took, and why
    soft, fine = js({"records": [rec(2.5), rec(1.9)]}, tmp_path)["soft"]
    assert "2.5 times the price" in soft[1] and "instead of" in soft[1] and "phase out linearly" in soft[0] and fine is None


def test_a_value_nobody_believes_gets_no_stars_and_no_margin_of_safety(record, tmp_path):
    def rec(k, new=False):
        r = copy.deepcopy(record)
        r["fair_value"].update(value=r["price"] * k, upside=k - 1, upside_vs_market=k - 1)
        r["scorecard"] = SC.scorecard(r, {}) if new else r["scorecard"]
        for c in r["scorecard"]["sections"][0]["criteria"]:
            c["points"] = c["points"] if new else c["max"]                     # a file from before this rule: full points
        return r
    fine, old, new = js({"records": [rec(2.9), rec(5), rec(5, True)]}, tmp_path)["pages"]
    assert "★" in fine["stars"] and "Looks cheap" in fine["strengths"] and "no stars" not in fine["grades"] and "next update" not in fine["grades"]
    for p in (old, new):
        assert p["stars"] == "" and "★" not in p["grades"] and "no stars" in p["grades"] and "We don't count this as cheap" in p["grades"]
        assert "margin of safety against" not in p["grades"] and not re.search("Looks cheap|Earns a lot of profit for its price|higher return than investors", p["strengths"])
        assert p[CHEAP].startswith("mid")
    assert "The next update of the data works the score out again" in old["grades"] and "next update" not in new["grades"]
    # "What would change the view" doesn't call it a margin of safety either
    r = rec(5)
    r["fair_value_growth"] = dict(r["fair_value"])
    code = (ROOT / "site/pro.js").read_text()
    assert code.index("if (wild) t.push") < code.index("that is a margin of safety")


# ------------------------------------------------------------------ 3. a debt that isn't known
def test_without_a_debt_figure_a_check_is_not_done_and_not_counted(record, tmp_path):
    known = copy.deepcopy(record)
    known["dcf_steps"] = dict(known.get("dcf_steps") or {}, wacc=0.08)
    known["fair_value"].setdefault("details", {})["dcf"] = {"roic": 0.4, "implied_growth": 0.02, "growth_terminal": 0.03, "implied_excess_market_median": 0.1}
    none = copy.deepcopy(known)
    none["debt_known"] = False
    none["equations"]["83"] = {"status": "not available", "value": None, "note": ""}
    none["financials"]["years"][-1]["debt_to_equity"] = None
    dear, shaky = copy.deepcopy(none), copy.deepcopy(none)
    dear["fair_value"].update(value=dear["price"] * .5, upside=-.5, upside_vs_market=-.5)
    shaky["equations"]["12"]["detail"]["zone"] = "distress"
    out = js({"records": [known, none, dear, shaky], "tally": True}, tmp_path)
    (a, b, c, d), (ta, tb) = out["pages"], out["tally"][:2]
    for k in (ROIC, GROWTH, CHEAP, SURVIVE):
        assert a[k].startswith("✅"), k
        assert b[k].startswith("na") and "an't be checked: debt not known" in b[k], (k, b[k])
    assert ta["passed"] - tb["passed"] == 4 and ta["available"] - tb["available"] == 4
    assert c[CHEAP].startswith("❌") and d[SURVIVE].startswith("❌")                # too dear even without its debt, or in the danger zone: that stays a warning


# ------------------------------------------------------------------ 4. what the stars compare with
def test_the_caption_of_the_stars_names_the_typical_stock():
    app = (ROOT / "site/app.js").read_text()
    at = app.index('id="value-card"')
    caption = app[at:app.index("Weighted fair value", at)]
    assert "cheaper than the typical share" in caption and "below the typical stock's" in caption and "st.usual === null" in caption
    assert (ROOT / "site/school.js").read_text().count("after allowing for the") >= 2


# ------------------------------------------------------------------ 5. from the required return to the number at the top
def test_the_opinions_add_up_row_by_row(tmp_path):
    s, need, ar = 0.417, 0.0813, 0.0709
    prior = math.log(1 + need) - s * s / 2
    post = .95 * prior + .05 * ar
    f = {"volatility": {"sigma_1y": s}, "prior_expected_return": need, "posterior_log_mean": post, "expected_total_return": math.exp(post + s * s / 2) - 1,
         "alpha_cross_sectional": 0.026, "view_weights": {"prior": .95, "ARIMA time series": .05}}
    r = {"market": "US", "forecast": f, "equations": {"19": {"status": "used", "value": ar}}}
    hk, bare = {**r, "forecast": {**f, "alpha_cross_sectional": 0}}, {**r, "forecast": {**f, "alpha_cross_sectional": 0, "view_weights": {}, "posterior_log_mean": prior}}
    full = {**r, "forecast": {**f, "view_weights": {"prior": .8, "ARIMA time series": .05, "cross-sectional model": .15}}}
    us, h, b, w = (x for x in call(tmp_path, *[["SIMPLE", "mix", [q]] for q in (r, hk, bare, full)]))
    assert [p["k"] for p in us["parts"]] == ["prior", "ARIMA time series"] and math.isclose(sum(p["part"] for p in us["parts"]), post)
    assert math.isclose(us["unused"], prior + .026)                                 # said, but without a weight
    assert h["unused"] is None                                                      # says nothing: no row
    assert len(b["parts"]) == 1 and math.isclose(b["parts"][0]["part"], prior)
    assert w["unused"] is None and math.isclose(w["parts"][2]["part"], .15 * (prior + .026))
    app = (ROOT / "site/app.js").read_text()
    assert "mx.parts.map" in app and 'L("no weight", "no weight")' in app and "The average is higher than the middle" not in app


# ------------------------------------------------------------------ 6. two chances for almost the same price
def test_the_sell_card_says_why_its_chances_differ_from_the_quick_trade_check():
    code = (ROOT / "site/sell.js").read_text()
    assert "Why the quick-trade check shows other chances" in code and "Not the same as the probabilities of the Quick-trade check" in code
    assert "}${other}" in code


# ------------------------------------------------------------------ 7. and 8. how many shares: the broker's minimum for this order's own size
def size(cost, account, r, plan):
    code = """global.window = {}; require("./site/lang.js"); window.METRICS = require("./site/metrics.js"); const Q = require("./site/quickgrade.js"), [c, a, r, p] = JSON.parse(process.argv[1]);
      console.log(JSON.stringify(Q.size({ plan: p, cost: c }, r, a, 1)));"""
    return json.loads(subprocess.run([NODE, "-e", code, json.dumps([cost, account, r, plan])], capture_output=True, text=True, check=True, cwd=ROOT).stdout)


@pytest.mark.parametrize("fees", [{"exchange": .0000103, "brokerage": 0, "minComm": 5}, {"exchange": .00123, "brokerage": .002, "minComm": 3}, {"exchange": .00123, "brokerage": .0003, "minComm": 0}])
@pytest.mark.parametrize("amount,risk", [(10000, .01), (1500, .05), (300, .05), (200000, .02)])
def test_the_size_counts_the_fee_of_its_own_order(fees, amount, risk):
    r, p = {"market": "US", "currency": "USD", "short_term": {"spread": .0004}}, {"entry": 209.30, "stop": 198.17}
    z = size({"buy": .01, "sell": .01}, {"amount": amount, "currency": "USD", "riskPct": risk, "fees": fees}, r, p)      # the costs box is about another order: 1% each way
    fee = lambda n, x: n * x * (.0002 + fees["exchange"]) + max(fees["minComm"], fees["brokerage"] * n * x)              # noqa: E731
    loss = lambda n: n * (p["entry"] - p["stop"]) + fee(n, p["entry"]) + fee(n, p["stop"])                              # noqa: E731
    fits = [n for n in range(1, 3000) if loss(n) <= amount * risk + 1e-9 and n * p["entry"] + fee(n, p["entry"]) <= amount + 1e-9]
    n = max(fits, default=0)
    assert z["shares"] == n and math.isclose(z["risk"], loss(n) if n else 0, abs_tol=1e-9)
    assert z["minFee"] == (fees["minComm"] if n and fees["minComm"] > fees["brokerage"] * n * p["entry"] else 0)


def test_the_size_in_words(tmp_path):
    code = """const store = { "fees:US": JSON.stringify({ minComm: 5 }) }; global.localStorage = { getItem: (k) => store[k] || null, setItem() {}, removeItem() {} };
      global.window = { localStorage: global.localStorage, addEventListener() {} }; global.document = { addEventListener() {}, querySelectorAll: () => [], getElementById: () => null };
      global.L = require("./site/lang.js") && window.L || window.L; window.METRICS = require("./site/metrics.js"); window.FEES = require("./site/fees.js"); window.QUICKGRADE = require("./site/quickgrade.js");
      window.PAGECORE = require("./site/pagecore.js"); window.SIMPLE = require("./site/simple.js"); window.LIVESCORE = { hm: String }; require("./site/quicktrade.js");
      const row = { od: { rs: -0.0532 } }, g = (e, s) => ({ plan: { entry: e, stop: s }, cost: { buy: .0014, sell: .0014 } });
      console.log(JSON.stringify([window.QTUI.sizeText(g(1000, 947), { id: "a", market: "US", currency: "USD", short_term: {} }, row),
        window.QTUI.sizeText(g(359, 341.4), { id: "b", market: "HK", currency: "HKD", board_lot: 100, short_term: {} }, row)]));"""
    us, hk = json.loads(subprocess.run([NODE, "-e", code], capture_output=True, text=True, check=True, cwd=ROOT).stdout)
    for t in two(us):
        assert "Buy 1 share for" in t and "USD 5.00" in t
    for t in two(hk):
        assert "costs about HKD 35,900 before trading costs" in t


def test_whole_sentences():
    simple = (ROOT / "site/simple.js").read_text()
    assert "the extra risk justify" not in simple and "is too small to pay" in simple


def test_topics_have_names_and_a_variance_ratio_needs_proof():
    """Coca-Cola's list of topics showed "capital_return"; a ratio of 0.8 with a p-value of 0.5 was called a reversing price."""
    from engine.pipeline import experts as X
    from pathlib import Path
    pro = (Path(__file__).resolve().parents[1] / "site" / "pro.js").read_text(encoding="utf-8")
    line = next(x for x in pro.splitlines() if "const FACTOR_NAMES = " in x)
    topics = next(v for v in vars(X).values() if isinstance(v, (list, tuple)) and v and isinstance(v[0], tuple) and len(v[0]) == 4 and any(q[0] == "capital_return" for q in v))
    assert len(topics) >= 10 and all(f'{k}: "{name}"' in line for k, name, *_ in topics)
    simple = (Path(__file__).resolve().parents[1] / "site" / "simple.js").read_text(encoding="utf-8")
    assert "case 3: if (isNum(d.p21) && d.p21 > 0.05)" in simple
