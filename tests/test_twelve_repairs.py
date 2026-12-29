"""The repairs of December 29, 2026: the money plan of the Invest page, RSI without movement, calls to buy at a stated price, the first
reading of a call, and the live scoreboard."""
import json
import re
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from engine.pipeline import experts as X
from engine.pipeline import scoreboard as SB
from tests.test_cards import call, two
from tests.test_quick_grade import call as grade_call
from tests.test_quick_grade import grade, market, path, stock
from tests.test_site_js import NODE, js

ROOT = Path(__file__).resolve().parents[1]
needs_node = pytest.mark.skipif(NODE is None, reason="Node.js not installed")


# ------------------------------------------------------------------ the money plan
def plan(m="HK", n=8, seed=1, etf=False):
    rng = np.random.default_rng(seed)
    pos = [{"id": f"{m}:{i}", "market": m, "weight": 1 / n, "price": float(round(rng.uniform(2, 90), 2)), "lot": int(rng.choice([1] if m == "US" else [100, 200, 500])), "sector": f"s{i}",
            "is_etf": etf, "stamp": m == "HK" and not etf, "expected_gross": .08, "sigma": .2, "cost": .003} for i in range(n)]
    return {"max_weight": .5, "sector_cap": 1, "corr": [], "positions": pos}


@needs_node
def test_a_plan_with_its_fees_never_costs_more_than_the_money(tmp_path):
    P = [(plan(m, seed=s), a, fill) for m, amounts in (("HK", (9000, 50000, 200000)), ("US", (400, 10000))) for a in amounts for s in (1, 2) for fill in (True, False)]
    out = call(tmp_path, *[["INVEST", "executable", list(p)] for p in P])
    assert any(sum(x["amount"] for x in rows) > 0 for rows in out)
    for (p, a, _), rows in zip(P, out):
        assert sum(x["amount"] for x in rows) + sum(x["fee"] for x in rows) <= a + 1e-6
        assert all(x["fee"] > 0 for x in rows if x["amount"] > 0)


@needs_node
def test_the_buying_fee_of_a_hong_kong_stock_has_the_stamp_duty_and_that_of_a_fund_has_none(tmp_path):
    x = plan("HK", 1)["positions"][0]
    st, fund = call(tmp_path, ["INVEST", "buyFee", [x, 100000]], ["INVEST", "buyFee", [dict(x, is_etf=True, stamp=False), 100000]])
    assert st - fund == pytest.approx(100, abs=1)                      # 0.1% of 100,000


def test_the_box_starts_empty():
    s = (ROOT / "site" / "invest.js").read_text(encoding="utf-8")
    assert "mustBuy: false" in s and "mustBuy: true" not in s


@needs_node
@pytest.mark.parametrize("m, days, now, buy, sell", [
    ("HK", 5, "2026-12-29T15:06:00Z", "2026-12-30", "2027-01-07"),       # the evening of Dec 29 in Hong Kong; Jan 1 is a holiday, Dec 31 a half day
    ("US", 5, "2026-12-29T15:06:00Z", "2026-12-29", "2027-01-06"),       # New York is open
    ("US", 1, "2026-12-31T22:00:00Z", "2027-01-04", "2027-01-05"),       # closed for the year, then a holiday and a weekend
    ("HK", 1, "2026-12-24T03:00:00Z", "2026-12-24", "2026-12-28")])      # Christmas
def test_the_days_to_buy_and_to_sell_follow_the_exchange_calendar(tmp_path, m, days, now, buy, sell):
    assert call(tmp_path, ["INVEST", "planDates", [m, days, now]]) == [{"buy": buy, "sell": sell}]


@needs_node
def test_the_steps_of_a_short_plan_name_the_day_to_sell(tmp_path):
    when = {"buy": "2026-12-30", "sell": "2027-01-07"}
    short, long = call(tmp_path, ["SIMPLE", "howToBuy", ["HK", "HKD", 5, when]], ["SIMPLE", "howToBuy", ["HK", "HKD", 252, None]])
    for t in two(short):
        assert "Sell all of it on" in t and "Jan 7, 2027" in t and "5 trading days" in t and "monthly" not in t and "once a month" not in t
    for t in two(long):
        assert "Sell all of it on" not in t


@needs_node
def test_newer_prices_that_make_the_plan_too_dear_are_said_with_the_lot_to_leave_out(tmp_path):
    row = lambda i, p: {"id": i, "m": "US", "p": p, "pd": "2026-12-28", "t": "S"}  # noqa: E731
    quote = lambda p: {"date": "2026-12-29", "price": p, "prev": 1, "time": 1, "at": "10:00 AM", "session": "regular", "stale": False}  # noqa: E731
    hold = [{"id": "US:A", "price": 100, "lot": 1, "shares": 50}, {"id": "US:B", "price": 40, "lot": 1, "shares": 100}]
    f = lambda q: ["INVEST", "costNow", [hold, 9100, q and {"q": q}, "regular"]]  # noqa: E731
    none, dear, cheap, days = js("cards", [["ROWS", {"US:A": row("US:A", 100), "US:B": row("US:B", 40)}], f(None), f({"US:A": quote(102.5), "US:B": quote(40)}), f({"US:A": quote(90)}), ["INVEST", "priceDays", [hold]]], tmp_path)
    assert none is None and days == ["2026-12-28", "2026-12-28"]
    assert dear["sum"] == pytest.approx(9125, abs=2) and dear["over"] == pytest.approx(25, abs=2) and dear["drop"]["id"] == "US:B"       # one share of B (40) is enough
    assert cheap["sum"] == pytest.approx(8500, abs=2) and cheap["over"] < 0 and cheap["drop"] is None


# ------------------------------------------------------------------ RSI
@needs_node
def test_rsi_has_no_value_without_a_single_move(tmp_path):
    n = 60
    flat, up = [5.0] * n, [5.0 + .01 * i for i in range(n)]
    f = {k: flat for k in "ohlc"} | {"v": [1] * n, "session": [0] * n}
    u = {k: up for k in "ohlc"} | {"v": [1] * n, "session": [0] * n}
    assert all(x is None for x in js("indicators", f, tmp_path)["rsi14"]) and js("indicators", u, tmp_path)["rsi14"][-1] == 100


@needs_node
def test_a_high_rsi_alone_is_no_run_up(tmp_path):
    creep = {"r5": .001, "r20": .003, "rsi": 99.8, "d20": .001}                 # a money-market fund: a cent a day
    rose, still = {"r5": .03, "r20": .02, "rsi": 85, "d20": .02}, {"r5": .03, "r20": .0199, "rsi": 85, "d20": .02}
    jump = {"r5": .15, "r20": .01, "rsi": None, "d20": .05}
    assert grade_call(tmp_path, *[("ranUp", [x]) for x in (creep, rose, still, jump)]) == [0, 1, 0, 1]


@needs_node
def test_a_price_that_never_moved_is_neither_low_nor_hot(tmp_path):
    d = path(noise=0, spread=0)
    d = dict(d, **{k: [50.0] * len(d["c"]) for k in "ohlc"})
    f = grade_call(tmp_path, ("facts", [{"d": d}]))[0]
    if f is not None:
        assert f["rsi"] is None and grade_call(tmp_path, ("ranUp", [f]), ("isLow", [f, False])) == [0, False]


# ------------------------------------------------------------------ calls to buy at a stated price
def read(quote, p, code="US:PANW", names=("Palo Alto Networks", "PANW")):
    sec = {"id": code, "symbol": code[3:], "name": names[0], "market": code[:2], "is_etf": False, "name_zh": names[1] if code.startswith("HK") else None}
    al = X.build_aliases([sec])
    hits = X.analyze_video({"video_id": "v", "title": "t", "description": quote, "channel": "c", "published": "2026-12-20"}, al, {code: {"price": p, "market": code[:2], "currency": "USD" if code.startswith("US") else "HKD"}})
    return (hits.get(code) or {}) if isinstance(hits, dict) else {}


@pytest.mark.parametrize("cond, price, met, tone", [("<=430", 500.11, False, "conditional"), ("<=430", 430, True, "positive"), (">=82.5", 66.05, False, "conditional"), (">=82.5", 83, True, "positive"),
                                                    ("-", 5, True, "positive"), (None, 5, True, "positive"), ("<=430", None, False, "conditional")])
def test_a_call_to_buy_counts_only_when_its_price_is_there(cond, price, met, tone):
    assert X.condition_met(cond, price) is met and X.tone_now("positive", cond, price) == tone
    assert X.tone_now("negative", cond, price) == "negative"


ZH = {"price": 500.0, "market": "US"}
HK = {"price": 60.0, "market": "HK"}


@pytest.mark.parametrize("clause, p, want", [
    ("(US.PANW)待430美元以下買入", ZH, "<=430"), ("(01347)待突破82.5元買入", HK, ">=82.5"), ("(02318)待50元可買", HK, "<=50"), ("(00700)買入價宜40元以下 分注分散", HK, "<=40"),
    ("(02018)待回至34元以下吸納較好", HK, "<=34"), ("(00700)可買入", HK, ""), ("(00700)目標價80元 買入", HK, ""), ("(00700)買入 跌穿50元止蝕", HK, ""), ("(00700)買入 上望75元", HK, "")])
def test_the_price_of_a_chinese_call_is_read_and_targets_and_stops_are_not(clause, p, want):
    assert X.only_if("§" + clause, clause, p) == want


@pytest.mark.parametrize("t, want", [("I would buy § below $430", "<=430"), ("Buy § if it breaks above $520", ">=520"), ("We would add to § on a pullback to $450-$460", "<=460"), ("Buy §, price target $600", ""), ("Buy § now, worth $450 billion", ""),
                                     ("Buy § under $9", ""),                  # more than 4 times away: misread
                                     ("Buy § with a stop below $460", ""), ("Buy § now, stop-loss under $460", ""), ("Buy § below $480 with a stop at $450", "<=480"), ("Buy § after its fall to $475", ""),
                                     ("§ is still a buy even if it falls to $420", ""), ("Buy § if oil drops to $460", ""), ("I'd buy § if it falls to $450", "<=450"), ("Buy § once the stock closes above $510", ">=510"),
                                     ("Buy § when it dips below $450", "<=450"), ("Add to § as soon as it drops to $450", "<=450"), ("Buy § as it drops to $495", ""), ("Buy §, which is down to $480", ""), ("Buy §, below $460 as a stop", ""),
                                     ("Buy § below $460, stop $450", "<=460"), ("Buy § below $460, stop-loss at $450", "<=460"), ("I would buy § after it falls to $450", "<=450"), ("Buy § after a pullback to $450", "<=450"),
                                     ("Buy § after a 10% drop to $475", ""), ("Buy § after the drop to $475", ""), ("Buy § and sell if it falls below $460", ""), ("Buy § but get out if it drops to $450", ""),
                                     ("Buy §, it will move above $550", ""), ("Buy §: it should break above $550", ""), ("We'd buy § should it fall to $450", "<=450"), ("Wait for § to drop to $450 before you buy", "<=450"),
                                     ("Own § for a move above $550", ""), ("Buy § if the stock drops below $450", "<=450"), ("Buy § at or below $480", "<=480"),
                                     ("Buy § at $450 or below", "<=450"), ("Buy § at $450 or lower", "<=450"), ("We would add to § on pullbacks to $450", "<=450"), ("Buy § on a decline to $450", "<=450"),
                                     ("Buy § at $495", ""), ("Buy § and sell at $450 or less", ""), ("Buy § with a stop at $450 or below", ""), ("Buy §, support sits below $460", ""),
                                     ("Buy §, worst case it falls to $450", ""), ("Buy § before it moves above $510", ""), ("Wait before you buy § until it drops to $450", "<=450")])
def test_the_price_of_an_english_call(t, want):
    assert X.only_if(t, "", ZH) == want


def arch(**kw):
    return pd.DataFrame([{"video_id": "v1", "id": "US:A", "channel": "C", "tone": "positive", "published": "2026-06-01", **kw}])


def test_the_first_reading_of_a_call_stays():
    old = X.first_reading(arch(only_if="<=90"), pd.DataFrame(), {"US:A": {"price": 100.0, "price_date": "2026-06-01"}})
    assert old.iloc[0][["tone0", "only_if", "ref", "ref_day"]].tolist() == ["positive", "<=90", 100.0, "2026-06-01"]
    again = X.first_reading(arch(tone="neutral", only_if=""), old, {"US:A": {"price": 70.0, "price_date": "2026-06-30"}})
    assert again.iloc[0]["tone"] == "neutral" and again.iloc[0][["tone0", "only_if", "ref", "ref_day"]].tolist() == ["positive", "<=90", 100.0, "2026-06-01"]
    assert X.first_reading(arch(only_if=""), pd.DataFrame(), {}).iloc[0]["only_if"] == X.NO_CONDITION


def test_two_jobs_keep_the_first_reading(tmp_path):
    a, b = tmp_path / "ours.csv.gz", tmp_path / "theirs.csv.gz"
    arch(tone="neutral", tone0="neutral", only_if="-").to_csv(a, index=False, compression="gzip")
    arch(tone0="positive", only_if="<=90", ref=100.0, ref_day="2026-06-01").to_csv(b, index=False, compression="gzip")
    subprocess.run([sys.executable, str(ROOT / "scripts" / "merge_mentions.py"), str(a), str(b)], check=True, capture_output=True)
    m = pd.read_csv(a)
    assert len(m) == 1 and m.iloc[0]["tone"] == "neutral" and (m.iloc[0]["tone0"], m.iloc[0]["only_if"], m.iloc[0]["ref"]) == ("positive", "<=90", 100.0)


def test_a_call_with_a_condition_enters_the_record_at_the_first_close_that_meets_it(monkeypatch):
    monkeypatch.setattr(X, "MIN_CASES", 1)
    days = pd.bdate_range("2026-05-25", periods=80)
    s = pd.Series(100.0, index=days)
    s.iloc[12:] = 80.0                                                    # ten days after the call
    s.iloc[12 + 21:] = 88.0                                               # +10% a month after that
    idx = {"US": pd.Series(1000.0, index=days)}
    f = lambda **kw: X.track_record(arch(tone0="positive", ref=100.0, ref_day="2026-06-01", **kw), {"US:A": s}, idx, {"US:A": "US"})  # noqa: E731
    h = next(k for k, v in X.HORIZONS.items() if v == 21)
    assert f(only_if="<=90")["C"]["positive"][h]["mean_excess"] == pytest.approx(.10) and f(only_if="-")["C"]["positive"][h]["mean_excess"] == pytest.approx(-.20)
    assert f(only_if="<=70") == {} and f(only_if=">=150") == {}           # never met: no case
    # after a 2-for-1 split all closes are halved, the words "below $90" are not
    half = X.track_record(arch(tone0="positive", ref=100.0, ref_day="2026-06-01", only_if="<=90"), {"US:A": s / 2}, idx, {"US:A": "US"})
    assert half["C"]["positive"][h]["mean_excess"] == pytest.approx(.10)
    # later rules read it as neutral: the record still has the call
    assert X.track_record(arch(tone="neutral", tone0="positive", only_if="-", ref=100.0, ref_day="2026-06-01"), {"US:A": s}, idx, {"US:A": "US"})


# ------------------------------------------------------------------ the live scoreboard
def store(tmp_path, days, labels):
    (tmp_path / "news_log").mkdir()
    (tmp_path / "predictions").mkdir()
    pd.DataFrame([{"day": d, "id": i, "label": v, "close": 1} for d in days for i, v in labels.items()]).to_csv(tmp_path / "news_log" / "2026-01.csv.gz", index=False, compression="gzip")
    for d in days[:3]:
        pd.DataFrame([{"date": d, "id": i, "rating": "Buy"} for i in labels]).to_csv(tmp_path / "predictions" / f"{d}.csv.gz", index=False, compression="gzip")
    return tmp_path


def closes(ids, n=120, seed=3):
    rng, days = np.random.default_rng(seed), pd.bdate_range("2026-01-05", periods=n)
    return {i: pd.Series(50 * np.exp(np.cumsum(rng.normal(0, .02, n))), index=days) for i in ids}


def test_the_scoreboard_matches_a_plain_loop(tmp_path):
    labels = {f"US:S{i}": ("Buy" if i < 3 else "Avoid") for i in range(6)}
    c = closes([*labels, "US:SPY"])
    days = [d.date().isoformat() for d in c["US:SPY"].index[:30]]
    b = SB.build(store(tmp_path, days, labels), c, {i: .002 for i in labels})
    for lab in ("Buy", "Avoid"):
        net, extra = [], []
        for sid in [i for i, v in labels.items() if v == lab]:
            for d in days:
                k = list(c[sid].index.strftime("%Y-%m-%d")).index(d) + 1                     # the next close
                r = c[sid].iloc[k + 5] / c[sid].iloc[k] - 1 - .002
                net.append(r)
                extra.append(r - (c["US:SPY"].iloc[k + 5] / c["US:SPY"].iloc[k] - 1))
        e = b["quick"]["US"]["labels"]["5"][lab]
        assert e["n"] == len(net) == 90 and e["days"] == 30
        assert e["net"] == pytest.approx(np.mean(net)) and e["extra"] == pytest.approx(np.mean(extra)) and e["beat"] == pytest.approx(np.mean(np.array(extra) > 0)) and np.isfinite(e["t"])
    assert b["quick"]["US"]["labels"]["5"]["Watch"] == {"n": 0, "days": 0} and "HK" not in b["quick"]
    assert b["year"]["US"]["days"] == 1 and b["year"]["US"]["labels"]["21"]["Buy"] == {"n": 6, "days": 1}       # one list a month; under 20 cases no result
    json.dumps(b)


def test_the_scoreboard_never_counts_a_trade_that_is_still_running_or_can_not_be_followed(tmp_path):
    labels = {f"US:S{i}": "Watch" for i in range(4)}
    c = closes([*labels, "US:SPY"], n=12)
    days = [d.date().isoformat() for d in c["US:SPY"].index]
    del c["US:S3"]
    b = SB.build(store(tmp_path, days, labels), c, {"US:S0": .002, "US:S1": .004})["quick"]["US"]
    # 12 closes: a label of day k buys at k + 1 and sells at k + 6, so days 0 to 5 are finished
    assert b["labels"]["5"]["Watch"] == {"n": 18, "days": 6} and b["state"]["5"] == {"running": 18, "lost": 12}


def test_a_name_with_unknown_costs_is_never_free():
    c = closes(["US:A", "US:B", "US:SPY"], n=20)
    rows = pd.DataFrame([{"day": c["US:A"].index[0].date().isoformat(), "id": i, "label": "Buy"} for i in ("US:A", "US:B")])
    x, _ = SB.cases(rows, c, {"US:A": .003, "US:B": None}, {"5": 5})
    free, _ = SB.cases(rows, c, {"US:A": .003, "US:B": 1e-12}, {"5": 5})
    assert x["net"].tolist() == pytest.approx([free["net"][0], free["net"][1] - .003])
    none, state = SB.cases(rows, c, {}, {"5": 5})
    assert not len(none) and state["5"]["lost"] == 2


def test_an_old_label_counts_as_the_watch_it_was(tmp_path):
    q = SB.quick_labels(store(tmp_path, ["2026-01-05"], {"HK:1": "No tested gain after costs", "HK:2": "Avoid"}))
    assert q["label"].tolist() == ["Watch", "Avoid"]


@needs_node
def test_the_scoreboard_shows_no_result_under_20_cases_and_says_when_it_is_early(tmp_path):
    e = lambda n, d, **k: {"n": n, "days": d, **k}  # noqa: E731
    num = dict(net=.0061, extra=.0042, gain=.56, beat=.55)
    b = {"min_cases": 20, "min_days": 20, "year": {}, "quick": {"US": {"since": "2026-12-23", "labels": {"5": {"Buy": e(19, 3), "Watch": e(300, 4, **num), "Avoid": e(9000, 40, **{**num, "extra": -.004}, t=-2.6)}}, "state": {"5": {"running": 7, "lost": 0}}}}}
    html, none = call(tmp_path, ["SCOREBOARD", "card", [b]], ["SCOREBOARD", "card", [None]])
    row = lambda t, w: re.search(rf"<tr><td><b>{w}</b>.*?</tr>", t, re.S).group(0)  # noqa: E731
    for i in (0, 1):
        buy, watch, avoid = (two(row(html, w))[i] for w in ("Buy", "Watch", "Avoid"))
        assert "too few" in buy and "%" not in buy
        assert "early: 4 of 20 days" in watch and "+0.42%" in watch
        assert ("weak evidence of underperformance", "a weak sign: worse")[i] in avoid and "−2.6" in avoid
        assert "next full update" in two(none)[i]


# ------------------------------------------------------------------ the pages
def test_the_home_card_of_the_experts_is_drawn_again_with_the_other_value_method():
    s = (ROOT / "site" / "app.js").read_text(encoding="utf-8")
    again = s[s.index("again = async () => {\n      await loadIndex();"):][:400]
    assert "if (calls) calls();" in again and 'calls = async (el = box.querySelector("#experts-home"))' in s
