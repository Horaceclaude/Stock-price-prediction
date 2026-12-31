"""Unknown stays unknown: a missing figure is never shown as 0, "none", praise or a tick, and a company value from a wrong share count
is not shown at all (engine/pipeline/facts.py, site/metrics.js and the texts of the stock page)."""
import copy
import json
import re
import subprocess
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from engine.equations import events as EV
from engine.pipeline import analyze as A
from engine.pipeline import facts as FACTS
from engine.pipeline import score as SC
from engine.run import jdump
from tests.test_pipeline import fake_bundle

ROOT = Path(__file__).parent.parent
CTX = {"rf": 0.04, "erp": 0.05, "crp": {"United States": 0.0}, "home_country": "United States", "home_crp": 0.0, "index_name": "test index",
       "factors": None, "factor_freq": 252, "factor_cols": [], "factor_premia": {}, "factor_source": "", "roe_star": {"_market": 0.1},
       "hvz": {"ok": False}, "peer_multiples": {"_market": {"pe": 15.0, "ev_ebitda": 10.0, "pb": 2.0}}, "median_fv_gap": 0.0, "fx": 1.0,
       "hvz_fx": 1.0, "iv": None, "insider_npr": 0.2, "short_ratio": 0.4, "short_note": "test", "market_model": {"status": "none"}}
PRAISE = r"✅|\bstrong|\bsafe\b|\bsolid\b|\blow\b|\bfine\b|unproblematic|backed by|no sign|no manipulation|no flag|no warning|almost no debt|up from"
BROKEN = r"\b(NaN|undefined|null|Infinity|\[object)\b"


@pytest.fixture(scope="module")
def bundle():
    return fake_bundle(0, "US", np.random.default_rng(3))


def analyzed(b, tmp_path_factory=None, **cur):
    """The published record of the bundle, with some figures of its newest full year changed."""
    b = dict(b, meta=dict(b["meta"]), fund=b["fund"].copy())
    fy = b["fund"][b["fund"]["ptype"] == "FY"]["period_end"].idxmax()
    for k, v in cur.items():
        b["fund"].loc[fy, k] = v
    idx = pd.Series(np.random.default_rng(5).normal(0.0003, 0.01, len(b["prices"])), index=b["prices"].index)
    r = A.analyze(b, dict(CTX, index_ret=idx))
    r["scorecard"] = SC.scorecard(r, {"status": "none"})
    return r


@pytest.fixture(scope="module")
def record(bundle, tmp_path_factory):
    """What the engine publishes for a company, with good figures everywhere, so that every praise is on the page."""
    p = tmp_path_factory.mktemp("rec") / "r.json"
    jdump(analyzed(bundle), p)
    r = json.loads(p.read_text())
    F, e = r["financials"], r["equations"]
    F["latest_change"].update(rev_growth=0.12, earn_growth=0.2, earn_now=120.0, earn_before=100.0, margin_change=0.01, net_issuance=-0.02)
    F["years"][-1].update(roe=0.22, roa=0.09, equity_to_assets=0.41, debt_to_equity=0.2, net_margin=0.2)
    F["years"][0]["net_margin"] = 0.1
    r["debt_known"], r["value_unknown"] = True, None
    r["fair_value"].update(value=r["price"] * 1.4, upside=0.4, upside_vs_market=0.4)
    r["forecast"]["dividend_yield"], r["dividends"] = 0.021, {"status": "paid", "last": "2026-11-05"}
    tests = ["roa_positive", "cfo_positive", "roa_improving", "cfo_exceeds_net_income", "leverage_falling", "current_ratio_rising",
             "no_new_shares", "gross_margin_rising", "asset_turnover_rising"]
    for n, v, d in ((9, 0.11, {"roe_avg_equity": 0.22}), (11, 8.0, {t: float(t != "no_new_shares") for t in tests}), (12, 4.2, {"zone": "safe"}),
                    (13, -2.6, {"flagged": 0}), (42, -0.02, {}), (43, 0.4, {}), (75, -0.02, {}), (76, 0.12, {"earnings_growth": 0.2, "margin_change": 0.01}),
                    (83, 6.5, {"default_probability_1y": 0.00001, "debt": 1e9}), (37, 0.12, {"roe_now": 0.22})):
        e[str(n)] = {"status": "used", "value": v, "note": "", "detail": d}
    return r


def js(data, tmp_path):
    a, b = tmp_path / "in.json", tmp_path / "out.json"
    a.write_text(json.dumps(data))
    subprocess.run(["node", str(ROOT / "tests/js/unknown.js"), str(a), str(b)], check=True, timeout=120)
    return json.loads(b.read_text())


def bad_words(t):
    return re.search(PRAISE, t, re.I) or re.search(r"(?<![\d.])0\.0+%", t) or re.search(BROKEN, t) or re.search(r"\bnone\b", t)


LC, Y = "financials.latest_change.", "financials.years.-1."
SURVIVE, TRUST, SLICE = "check: Could it survive a bad year?", "check: Do the accounts look trustworthy?", "check: Is your slice of the company getting smaller?"
# fact: where it is in the record, and the texts that are about it alone
FACTS_ON_PAGE = {
    "sales growth": ([LC + "rev_growth", "equations.76.value"], ["check: Is the business growing?", "eq: 76"]),
    "profit growth": ([LC + "earn_growth", LC + "earn_now", LC + "earn_before"], ["check: Are profits growing with it?"]),
    "debt": (["debt_known", Y + "debt_to_equity", "equations.83.value", "equations.83.detail", "equations.5.detail.debt_to_value"], ["eq: 83", "row: Debt / equity"]),
    "company value": (["market_cap"], ["key: Market", "eq: 5", "eq: 6", "eq: 10", "eq: 83", "check: Is it cheap or expensive?",
                                       "check: What growth does the price already assume?", "stars"]),
    "fair value": (["fair_value.value", "fair_value.upside", "fair_value.upside_vs_market"], ["check: Is it cheap or expensive?", "stars"]),
    "dividends": (["forecast.dividend_yield", "dividends"], ["key: Dividend"]),
    "return on equity": ([Y + "roe", "equations.9.value", "equations.9.detail", "equations.37.detail.roe_now"], ["eq: 9", "row: Return on equity"]),
    "health tests": (["equations.11.value"], ["eq: 11"]),
    "bankruptcy test": (["equations.12.value", "equations.12.detail.zone"], ["eq: 12"]),
    "dressed-up profits": (["equations.13.value", "equations.13.detail.flagged"], ["eq: 13"]),
    "both account tests": (["equations.11.value", "equations.13.value", "equations.13.detail.flagged"], [TRUST]),
    "debt and bankruptcy": (["debt_known", Y + "debt_to_equity", "equations.83.value", "equations.83.detail", "equations.5.detail.debt_to_value",
                             "equations.12.value", "equations.12.detail.zone"], [SURVIVE]),
    "share count change": ([LC + "net_issuance", "equations.75.value"], [SLICE, "eq: 75"]),
    "accruals": (["equations.42.value"], ["eq: 42"]),
    "gross profitability": (["equations.43.value"], ["eq: 43"]),
}


def test_a_missing_fact_is_never_a_zero_or_a_praise(record, tmp_path):
    out = js({"records": [record], "facts": {k: v[0] for k, v in FACTS_ON_PAGE.items()}, "every": True}, tmp_path)
    page = out["pages"][0]
    for k, (_, where) in FACTS_ON_PAGE.items():
        # the page with all its facts says something good or a number there, so that the check below can fail
        assert any(re.search(PRAISE + r"|\d%|★", page.get(w, ""), re.I) for w in where), k
        for how, p in out["facts"][k].items():
            for w in where:
                assert not bad_words(p.get(w, "")), (k, how, w, p[w])
            for w, t in p.items():
                assert not re.search(BROKEN, t), (k, how, w, t)
    # and every method on the list: without its result it gets no tick; without one of the numbers behind it nothing broken shows
    for path, texts in out["every"].items():
        n = path.split(".")[1]
        for t in texts:
            assert not re.search(BROKEN, t), (path, t)
            if path.endswith(".value") and n not in ("56", "77") and page["eq: " + n][0] == "✅" and n != "11":
                assert t.startswith("⚠️") and not bad_words(t), (path, t)


def test_debt_three_cases(bundle, tmp_path):
    none, zero, some = analyzed(bundle, total_debt=np.nan), analyzed(bundle, total_debt=0.0), analyzed(bundle)
    assert (none["debt_known"], zero["debt_known"], some["debt_known"]) == (False, True, True)
    assert none["equations"]["83"]["status"] == "not available" and "no debt figure on file" in none["equations"]["83"]["note"]
    assert zero["equations"]["83"]["note"].startswith("almost no debt")
    assert none["fair_value"]["value"] == zero["fair_value"]["value"]                     # the value itself is worked out as before
    p, z = tmp_path / "a.json", tmp_path / "b.json"
    jdump(none, p), jdump(zero, z)
    old = json.loads(p.read_text())                                       # a file from before debt_known, with the old wrong sentence
    old.pop("debt_known"), old["equations"].update({"83": {"status": "not applicable", "value": None, "note": zero["equations"]["83"]["note"]}})
    a, b, c = js({"records": [json.loads(p.read_text()), json.loads(z.read_text()), old]}, tmp_path)["pages"]
    for x in (a, c):
        assert "no debt figure" in x[SURVIVE] and "almost no debt" not in " ".join(x.values())
        assert "counted as zero here, so the value may be too high" in x["check: Is it cheap or expensive?"]
    assert "almost no debt" in b[SURVIVE] and "counted as zero" not in " ".join(b.values())


def test_health_tests_count_only_those_that_ran(record, tmp_path):
    r = copy.deepcopy(record)
    del r["equations"]["11"]["detail"]["no_new_shares"]
    full, part = js({"records": [record, r]}, tmp_path)["pages"]
    assert "8 of 9 tests;" in full[TRUST].replace(" ;", ";") and "could not" not in full[TRUST]
    for t in (part[TRUST], part["eq: 11"]):
        assert "8 of 8 tests that could be run (1 could not, because figures are missing)" in t and " of 9" not in t


@pytest.mark.parametrize("was,now,g,pro", [
    (100, 112, 0.12, "net profit +12.0% year on year"), (100, 80, -0.2, "net profit −20.0% year on year"),
    (100, 900, 3, "net profit up more than 300% year on year (over 4 times the earlier figure)"),
    (-100, 50, 1.5, "from a net loss to a net profit year on year"), (100, -900, -3, "from a net profit to a net loss year on year"),
    (-100, -50, 0.5, "net loss smaller than a year earlier"), (-100, -900, -3, "net loss larger than a year earlier")])
def test_profit_change_in_words(was, now, g, pro, tmp_path):
    lc = {"type": "interim", "period_end": "2026-09-30", "earn_growth": g}
    new = {"financials": {"years": [], "latest_change": dict(lc, earn_now=now, earn_before=was)}}
    old = {"financials": {"years": [{"net_income": was}, {"net_income": now}], "latest_change": lc}}                # an interim report: the signs aren't known
    a, b = js({"records": [], "changes": [new, old]}, tmp_path)["changes"]
    assert a[0] == pro and ("%" not in a[0] or was > 0)
    assert "%" not in b[0].replace("more than 300%", "") or was > 0


def test_growth_table_gives_both_profits():
    d = lambda y: pd.Timestamp(f"{y}-12-31")  # noqa: E731
    f = pd.DataFrame([dict(period_end=d(2024 + i), available=d(2024 + i), ptype="FY", months=12, revenue=100.0, net_income=n, shares_outstanding=1.0,
                           gross_profit=np.nan, operating_income=np.nan) for i, n in enumerate((-50.0, 400.0))])
    g = EV.growth_table(f).iloc[-1]
    assert (g["earn_growth"], g["earn_now"], g["earn_before"]) == (3.0, 400.0, -50.0)            # the model's figure stays cut at 300%


def test_no_company_value_while_the_share_count_is_older_than_the_price(bundle):
    """New World Development: from January 8, 2027 the price is that of a share with 11 new ones beside it; the new shares are in the count weeks later."""
    day = bundle["prices"].index[-1].date()
    count, before, ahead = FACTS.share_count(bundle["fund"]), str(day - pd.Timedelta(days=3)), str(day + pd.Timedelta(days=3))
    row = {"k": "rights", "x": before, "n": 11, "per": 1, "p": 0.9, "f": 0.41, "s": count}
    said = lambda *rows: FACTS.check_share_count(dict(bundle, meta=dict(bundle["meta"])), A.latest_fy(bundle["fund"])[0], 1.0, list(rows))      # noqa: E731
    assert said(row) == "change" and said({**row, "x": ahead}) is None and said() is None
    assert said({**row, "s": count / 12}) is None                                  # the new shares are in the count now
    assert said({**row, "n": 1, "per": 25}) is None and said({**row, "s": None}) is None          # 4% more shares; nothing known from before
    split = {"k": "split", "x": before, "f": 0.125, "s": count}
    assert said(split) == "change" and said({**split, "s": count / 8}) is None and said({"k": "merge", "x": before, "f": 2.0, "s": count}) == "change"
    assert said({"k": "gift", "x": before, "f": 0.97, "s": count}) is None


def test_receipts_with_an_unknown_ratio_have_no_company_value(bundle, tmp_path):
    def b(**meta):
        return dict(bundle, meta=dict(bundle["meta"], **meta))

    def why(x, market_cur="USD"):
        return FACTS.check_share_count(x, A.latest_fy(x["fund"])[0], 1.0)
    assert why(b()) is None                                                        # an ordinary US company of before the repair: no ratio read yet
    assert why(b(shares_per_receipt=1.0, foreign_filer=True)) is None and why(b(shares_per_receipt=8.0, foreign_filer=True)) is None
    assert why(b(foreign_filer=True)) == "receipt" and why(b(foreign_filer=True, shares_per_receipt=None)) == "receipt"
    assert why(b(reporting_currency="JPY", price_currency="USD")) == "receipt"
    assert why(b(shares_per_receipt=None)) == "receipt"                            # its report names receipts, but not how many shares they stand for
    assert why(b(market="HK", foreign_filer=True, reporting_currency="CNY", price_currency="HKD")) is None
    wrong = dict(bundle, meta=dict(bundle["meta"]), fund=bundle["fund"].assign(shares_outstanding=bundle["fund"]["shares_outstanding"] * 1e5))
    assert why(wrong) == "absurd" and wrong["fund"]["shares_outstanding"].isna().all() and bundle["fund"]["shares_outstanding"].notna().any()
    x = b(foreign_filer=True)
    why(x)
    r = analyzed(x)
    assert r["value_unknown"] == "receipt" and r["market_cap"] is None and not (r.get("fair_value") or {}).get("value")
    assert all(FACTS.NO_VALUE["receipt"] == r["equations"][n]["note"] for n in ("5", "6", "8", "10", "39"))
    pts = {c["criterion"]: c["points"] for s in r["scorecard"]["sections"] for c in s["criteria"]}
    assert pts["fair_value_upside"] is None and pts["icc_spread"] is None         # the way of every company without a share count


def test_impossible_values_are_for_wrong_counts_only():
    usd = lambda v, ni, eq, ta: FACTS.impossible_value(v, "USD", ni, eq, ta)  # noqa: E731
    assert not usd(5e12, 1.1e11, 9e10, 4e11)                                      # the largest real one
    assert not usd(3.3e10, 3.9e6, 9e8, 2.4e9) and not usd(4e11, 3.2e9, 2.1e7, 1.4e11)        # tiny profit, or tiny book value: both real
    assert not usd(4e11, 1.3e9, 5e9, 7.2e9)                                       # 308 times profit and 81 times book value: real
    assert usd(4.3e13, 1e9, 1e9, 1e10) and usd(9e12, 8e9, 8e10, 8e11) and usd(3e11, -1e8, np.nan, 2e9)
    assert not usd(np.nan, 1.0, 1.0, 1.0)
    # one day a company may really be worth more than 10 trillion dollars: then the profit and the assets fit
    assert not usd(1.2e13, 3e11, 3e11, 5e11) and usd(1.2e13, 3e10, 3e11, 5e11) and usd(1.2e13, 3e11, 3e11, 1e11) and usd(1.2e13, -1e9, 3e11, 5e11) and usd(1.2e13, np.nan, 3e11, 5e11)


def test_old_files_hide_the_same_values(record, tmp_path):
    old = copy.deepcopy(record)
    for k in ("value_unknown", "debt_known", "dividends"):
        old.pop(k)
    foreign = dict(old, shares_per_receipt=None, reporting_currency="JPY")
    six_k = copy.deepcopy(dict(old, shares_per_receipt=None))
    six_k["equations"]["77"] = {"status": "used", "value": None, "note": "foreign company listed in the US: it files its results as general reports (form 6-K), so the results dates can't be picked out reliably"}
    huge = dict(old, market_cap=4.26e13)
    recs = [dict(old, shares_per_receipt=None), dict(foreign, shares_per_receipt=10.0), foreign, six_k, huge, dict(foreign, market="HK", currency="HKD")]
    out = js({"records": recs, "why": True}, tmp_path)
    assert out["why"] == [None, None, "receipt", "receipt", "absurd", None]
    for p, w in zip(out["pages"], out["why"]):
        assert ("not known" in p["key: Market"]) == bool(w) and ("key: P/E," in p) == (w is None) and bool(p["stars"]) == (w is None)
    assert out["notes"] == FACTS.NO_VALUE                                         # the page and the engine use the same sentences
    page = (ROOT / "site/metrics.js").read_text()
    assert f"MAX_PE = {FACTS.MAX_PE}, MAX_PB = {FACTS.MAX_PB}, MAX_PER_ASSETS = {FACTS.MAX_PER_ASSETS}, HUGE_PE = {FACTS.HUGE_PE}, HUGE_PER_ASSETS = {FACTS.HUGE_PER_ASSETS};" in page
    assert "MAX_VALUE = { USD: 10e12, HKD: 78e12 }" in page and FACTS.MAX_VALUE == {"USD": 10e12, "HKD": 78e12}


def test_roe_without_shareholders_money(record, tmp_path):
    def with_share(x, roe, **kw):
        r = copy.deepcopy(dict(record, **kw))
        r["financials"]["years"][-1].update(equity_to_assets=x, roe=roe)
        return r
    tiny, below, bank, fine = js({"records": [with_share(0.0002, 153.7), with_share(-0.1, -0.9), with_share(0.024, 0.204, financial=True), record]}, tmp_path)["pages"]
    for p, word in ((tiny, "not meaningful: the owners' money on the books is almost zero"), (below, "the owners' money is below zero")):
        t = " ".join(p.values())
        assert word in t and "15367" not in t and not re.search(r"ROE\)[^.]*strong", t) and p["eq: 9"].startswith("➖")
        assert "shareholders' money than" not in p["strengths"] + p["weaknesses"]
    for p in (bank, fine):
        assert "not meaningful" not in " ".join(p.values()) and "which is strong" in " ".join(p.values())


def test_silent_dividend_source(tmp_path, record):
    days = pd.bdate_range("2018-01-01", "2026-12-23")

    def status(paid, ni=10.0, divs=(3.0, 3.0)):
        px = pd.DataFrame({"dividend": 0.0}, index=days)
        for p in paid:
            px.loc[days[days.searchsorted(pd.Timestamp(p))], "dividend"] = 0.5
        d = FACTS.dividends(px, [{"net_income": ni, "dividends_paid": x} for x in divs])
        return d["status"], (d["last"] or "")[:7]
    japan = ["2024-03-27", "2024-09-30", "2025-03-31"]
    assert status(japan) == ("unknown", "2025-03") and status(japan, divs=(np.nan, np.nan))[0] == "unknown"
    assert status(["2022-06-20", "2023-06-20", "2024-06-19", "2025-06-25"])[0] == "unknown"             # once a year
    assert status(japan, divs=(3.0, 0.0)) == ("stopped", "2025-03") and status(japan, ni=-5.0)[0] == "stopped"         # the accounts explain it
    assert status(["2023-08-04", "2023-11-06", "2024-02-06", "2024-08-07"])[0] == "stopped"             # more than two years ago
    assert status(["2025-06-01"])[0] == "stopped" and status([]) == ("none", "") and status(["2026-09-01"]) == ("paid", "2026-09")
    recs = []
    for s, last in (("unknown", "2025-03-31"), ("stopped", "2024-08-07"), ("none", None)):
        recs.append(copy.deepcopy(record))
        recs[-1]["forecast"]["dividend_yield"], recs[-1]["dividends"] = 0.0, {"status": s, "last": last}
    a, b, c = (p["key: Dividend"] for p in js({"records": recs}, tmp_path)["pages"])
    assert "not known our source stopped reporting its dividends (last one on file: March 2025)" in a and "none" not in a
    assert "last payment in our data: August 2024" in b and "no payment in our data" in c
    # a file from before the engine said so: the same rule from the payments in the price file
    day = lambda s: (pd.Timestamp(s) - pd.Timestamp("1970-01-01")).days  # noqa: E731
    old = {"price_date": "2026-12-24", "forecast": {"dividend_yield": 0.0}}
    say = lambda paid: subprocess.run(["node", "-e", "const M = require(process.argv[1]); console.log(M.dividends(JSON.parse(process.argv[2]), JSON.parse(process.argv[3])).status)",  # noqa: E731
                                       str(ROOT / "site/metrics.js"), json.dumps(old), json.dumps({"div": [[day(p), 0.5] for p in paid]})], capture_output=True, text=True, check=True).stdout.strip()
    assert say(japan) == "unknown" and say(["2023-08-04", "2023-11-06", "2024-02-06", "2024-08-07"]) == "none" and say(["2025-06-01"]) == "none"


def test_a_company_with_an_unknown_receipt_ratio_stays_on_the_site():
    """Without a share count its value would be 0, and it would drop out of the 500 largest because of one unread report."""
    import pandas as pd
    from engine.pipeline import collect as COL
    px = pd.DataFrame({"close": [50.0]})
    b = lambda sid, count, **m: {"meta": {"id": sid, **m}, "prices": px, "fund": pd.DataFrame({"shares_outstanding": [count]})}      # noqa: E731
    known, unknown, nothing = b("US:A", 1e9), b("US:TM", float("nan"), shares_per_receipt=None, shares_on_file=13e9), b("US:X", float("nan"))
    assert [COL.market_value(x) for x in (known, unknown, nothing)] == [5e10, 0, 0]               # no company value to show
    assert sorted((nothing, known, unknown), key=COL.rank_value, reverse=True) == [unknown, known, nothing]
    source = (Path(COL.__file__).parents[1] / "run.py").read_text(encoding="utf8")
    assert "COL.rank_value, now, held)" in source and "COL.market_value" not in source


def test_a_name_on_the_site_does_not_leave_after_one_bad_day(tmp_path):
    """Fiserv, December 30, 2026: a Buy in the morning, 512th by size in the evening, and its page with the stop was gone."""
    import json
    import pandas as pd
    from engine.pipeline import collect as COL
    size = {"US:A": 90, "US:B": 40, "US:NEW": 30, "US:OLD": 25, "US:SMALL": 20, "US:BUY": 5, "US:LONGAGO": 5}
    bs = [{"meta": {"id": i}} for i in size]
    ids = lambda *a: [b["meta"]["id"] for b in COL.pick(bs, 3, lambda b: size[b["meta"]["id"]], *a)]      # noqa: E731
    assert ids() == ["US:A", "US:B", "US:NEW"]                                                          # nothing known of yesterday: by size alone
    assert ids({"US:A", "US:B", "US:OLD"}) == ["US:A", "US:B", "US:OLD"]                                  # 25 x 1.25 is more than 30
    assert ids({"US:A", "US:B", "US:SMALL"}) == ["US:A", "US:B", "US:NEW"]                                # 20 x 1.25 isn't
    assert ids({"US:A", "US:B", "US:BUY"}, {"US:BUY", "US:A"}) == ["US:A", "US:B", "US:NEW", "US:BUY"]     # a Buy of the last weeks stays, once, on top
    assert ids({"US:A"}, {"US:GONE"}) == ["US:A", "US:B", "US:NEW"]                                       # no prices at all: it can't be shown
    # what is known of the site and of its Buys: the last 20 trading days of each market
    assert COL.on_site(tmp_path) == (set(), set())
    (tmp_path / "site_data").mkdir(), (tmp_path / "news_log").mkdir()
    (tmp_path / "site_data" / "index.json").write_text(json.dumps([{"id": "US:A"}, {"id": "HK:0001"}]))
    days = [d.date().isoformat() for d in pd.bdate_range("2026-11-02", periods=30)]
    rows = [{"day": d, "id": "US:A", "label": "Avoid"} for d in days] + [{"day": days[9], "id": "US:LONGAGO", "label": "Buy"}, {"day": days[10], "id": "US:BUY", "label": "Buy"},
            {"day": days[29], "id": "US:W", "label": "Watch"}, {"day": days[0], "id": "HK:0001", "label": "Buy"}]
    for m, g in pd.DataFrame(rows).groupby(lambda i: rows[i]["day"][:7]):
        g.to_csv(tmp_path / "news_log" / f"{m}.csv.gz", index=False)
    assert COL.on_site(tmp_path) == ({"US:A", "HK:0001"}, {"US:BUY", "HK:0001"})
    (tmp_path / "news_log" / "2026-12.csv.gz").write_bytes(b"not a file"), (tmp_path / "site_data" / "index.json").write_text("{")
    assert COL.on_site(tmp_path) == (set(), set())                                                      # a broken file never stops the update
