"""Half days, closed days and volumes that aren't known: 0 is only ever a real 0, the full update starts once, right after the real
close, and the page names the same moment."""
import gzip
import json
import re
import shutil
import subprocess
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import hk_market_log as ARC  # noqa: E402
import live_keeper as LK  # noqa: E402

from engine import config  # noqa: E402
from engine.data import hkex  # noqa: E402
from engine.data import prices as PX  # noqa: E402
from engine.pipeline import charts as CH  # noqa: E402
from engine.pipeline import collect as COL  # noqa: E402

UTC = timezone.utc
needs_node = pytest.mark.skipif(shutil.which("node") is None, reason="Node.js not installed")


def node(code, data=None):
    js = "const D = JSON.parse(require('fs').readFileSync(0, 'utf8')); console.log(JSON.stringify((() => {" + code + "})()));"
    out = subprocess.run(["node", "-e", js], cwd=ROOT, input=json.dumps(data), capture_output=True, text=True, timeout=120)
    assert out.returncode == 0, out.stderr[-1500:]
    return json.loads(out.stdout)


# ------------------------------------------------------------------ 1 and 2: false zeros, flat bars, closed days
HALF, SHUT = "2025-12-24", "2025-12-19"                                 # a half day as the source sends it; a closed day (made up here)


def market(names=40, end="2026-02-06"):
    """One market: name 0 is thinly traded (real days without a trade), all others trade every day; the half day and the closed day
    look as they do in the source: volume 0, open = high = low = close."""
    days, rng = pd.bdate_range("2025-10-01", end), np.random.default_rng(1)
    out = []
    for j in range(names):
        c = 50 * np.exp(np.cumsum(rng.normal(0, .02, len(days))))
        f = pd.DataFrame({"open": c * .999, "high": c * 1.01, "low": c * .99, "close": c, "volume": 1e6 + j if j else 2000.0, "adjclose": c, "dividend": 0.0}, index=days)
        for d, close in ((HALF, None), (SHUT, f["close"].shift(1)[SHUT])):
            v = f.loc[d, "close"] if close is None else close
            f.loc[d, ["open", "high", "low", "close", "adjclose", "volume"]] = [v, v, v, v, v, 0]
        out.append(f)
    for d in ("2025-11-04", "2025-11-11"):                              # no trade that day; the exchange's own closing price moved all the same
        out[0].loc[d, ["open", "high", "low", "volume"]] = [out[0].loc[d, "close"]] * 3 + [0]
    return out


def test_only_false_zeros_become_unknown_and_closed_days_go():
    fs = market()
    fs[5].loc["2026-01-20", "volume"] = 0                                # high above low: there were trades
    fs[6].loc["2026-01-21", ["open", "high", "low", "volume"]] = [fs[6].loc["2026-01-21", "close"]] * 3 + [0]       # a busy share, another price, not one trade: no
    out, info = PX.settle_volumes(fs, "HK")
    assert info["closed"] == [SHUT] and all(pd.Timestamp(SHUT) not in f.index and len(f) == len(fs[0]) - 1 for f in out)
    assert info["unknown"] == {HALF: 40, "2026-01-20": 1, "2026-01-21": 1}
    assert all(np.isnan(f.loc[HALF, "volume"]) for f in out) and out[0]["volume"].eq(0).sum() == 2                   # the thin share's real zeros stay
    assert fs[5].loc["2026-01-20", "volume"] == 0 and (out[1]["volume"].dropna() == 1e6 + 1).all()                    # the input is not changed
    # a few names alone say nothing about a market, and a normal market is not touched
    assert PX.settle_volumes(fs[:5], "HK")[0] is not None and PX.settle_volumes(fs[:5], "HK")[1] == {"closed": [], "unknown": {}}
    normal = [f.drop([pd.Timestamp(HALF), pd.Timestamp(SHUT)]) for f in market()]
    assert all(a is b for a, b in zip(PX.settle_volumes(normal, "HK")[0], normal))


def test_a_day_the_calendar_lists_as_closed_goes_only_without_volume():
    fs = [f.rename(index={pd.Timestamp("2026-02-05"): pd.Timestamp("2027-01-01")}).sort_index() for f in market()]    # New Year's Day 2027
    assert "2027-01-01" not in PX.settle_volumes(fs, "HK")[1]["closed"]                                                # with volume it was a trading day
    for f in fs:
        f.loc["2027-01-01", "volume"] = 0                                                                              # prices moved, but nobody traded
    assert "2027-01-01" in PX.settle_volumes(fs, "HK")[1]["closed"]


def test_chart_files_say_null_and_name_the_days_with_only_a_close():
    f = PX.settle_volumes(market(), "HK")[0][3]
    p = CH.daily_payload(f, None, "HKD")
    k = p["d"]["t"].index((date(2025, 12, 24) - date(1970, 1, 1)).days)
    assert p["d"]["v"][k] is None and p["close_only"] == [p["d"]["t"][k]] and p["d"]["v"].count(None) == 1 and "null" in json.dumps(p["d"]["v"])
    week = CH.weekly(CH.clean_ohlc(f)).loc["2025-12-26", "volume"]
    assert week == 4 * (1e6 + 3)                                                                                       # the days with a known volume
    one = CH.weekly(CH.clean_ohlc(f.loc[[HALF]]))["volume"]
    assert np.isnan(one.iloc[0])                                                                                       # none known: no 0
    assert "close_only" not in CH.daily_payload(f.drop(pd.Timestamp(HALF)), None, "HKD")
    assert set(CH.daily_payload(f.drop(columns="volume"), None, None)["d"]["v"]) == {None}                             # a series without volumes


def test_the_exchange_fills_half_days_and_names_the_real_zeros(monkeypatch, tmp_path):
    fs = PX.settle_volumes(market(), "HK")[0]
    b = [{"meta": {"id": f"HK:{j}", "market": "HK", "hk_code": j}, "prices": fs[j]} for j in (1, 2, 3)]
    c = [float(f.loc[HALF, "close"]) for f in fs]
    day = {1: {"c": c[1], "h": c[1] * 1.02, "l": c[1] * .98, "v": 7e5, "o": c[1] * .99}, 2: {"c": c[2], "h": None, "l": None, "v": None, "o": None},
           3: {"c": c[3] / 2, "h": c[3] / 2, "l": c[3] / 2, "v": 9e5, "o": c[3] / 2}}                                   # 3: split in two since then
    monkeypatch.setattr(COL.hkex, "saved_quotations", lambda: {})
    monkeypatch.setattr(COL.hkex, "daily_quotations", lambda http, d: None)
    monkeypatch.setattr(COL.hkex, "archived_quotations", lambda d: day if d == date(2025, 12, 24) else {})
    COL.check_hk_prices(None, b, today=date(2026, 2, 6))                                                              # six weeks later: only the archive has it
    r = b[0]["prices"].loc[HALF]
    assert r[["open", "high", "low", "volume"]].tolist() == pytest.approx([c[1] * .99, c[1] * 1.02, c[1] * .98, 7e5])
    assert b[1]["prices"].loc[HALF, "volume"] == 0 and np.isnan(b[2]["prices"].loc[HALF, "volume"]) and b[2]["prices"].loc[HALF, "close"] == c[3]


def test_a_quote_without_a_volume_is_not_a_day_without_trades():
    days = pd.bdate_range("2026-12-01", "2026-12-23")
    df = pd.DataFrame({k: 10.0 for k in ("open", "high", "low", "close", "adjclose")} | {"volume": 5e5, "dividend": 0.0}, index=days)
    t0 = int(datetime(2026, 12, 24, 1, 30, tzinfo=UTC).timestamp())

    class Web:
        def get_json(self, *a, **k):
            return {"chart": {"result": [{"meta": {"gmtoffset": 28800}, "timestamp": [t0, t0 + 300], "indicators": {"quote": [
                {"open": [10, 10.1], "high": [10.2, 10.2], "low": [9.9, 10], "close": [10.1, 10.1], "volume": [0, 0]}]}}]}}
    now = datetime(2026, 12, 24, 4, 40, tzinfo=UTC).timestamp()                                                        # 12:40 in Hong Kong
    meta = {"regularMarketPrice": 10.1, "regularMarketTime": t0 + 9000, "gmtoffset": 28800}
    out = PX.fill_closed_day(df, {"meta": meta}, Web(), "0700.HK", now)
    assert out.index[-1] == pd.Timestamp("2026-12-24") and np.isnan(out["volume"].iloc[-1]) and out["high"].iloc[-1] == 10.2
    assert PX.fill_closed_day(df, {"meta": {**meta, "regularMarketVolume": 7000}}, Web(), "0700.HK", now)["volume"].iloc[-1] == 7000


def test_research_reads_the_same_rules(tmp_path):
    sys.path.insert(0, str(ROOT / "scripts" / "research"))
    import quick_stats as Q
    fs = market()
    c = np.array([f["close"] for f in fs], np.float32).T
    rel = {k[0]: np.round((np.array([f[k] for f in fs]).T / c - 1) * 1e4).astype(np.int16) for k in ("open", "high", "low")}
    v = np.round(np.log1p(np.array([f["volume"] for f in fs]).T) * 2000).astype(np.uint16)
    (tmp_path / "HK").mkdir()
    np.savez_compressed(tmp_path / "HK" / "HK_prices.npz", T=np.array([(d - pd.Timestamp("1970-01-01")).days for d in fs[0].index]), c=c, v=v, **rel)
    used, T, o, h, low, c2, v2, bare = Q.read_prices(tmp_path, "HK")
    k = list(fs[0].index).index(pd.Timestamp(HALF))
    assert (~used).sum() == 1 and len(T) == len(c2) == len(c) - 1 and np.isnan(v2[k - 1]).all() and bare[k - 1].all() and bare.sum() == 40 and (v2[:, 0] == 0).sum() == 2
    m = Q.mean_known(v2, 50, 40)
    assert np.isfinite(m[-1]).all() and np.isfinite(Q.mean(c2, 50)[-1]).all() and m[-1, 5] == pytest.approx(1e6 + 5, rel=1e-3)


# ------------------------------------------------------------------ 1, 5 and 6: the pages
@needs_node
def test_indicators_skip_unknown_volumes():
    out = node("""const I = require('./site/indicators.js'), M = require('./site/metrics.js'), n = 40, c = D.c, h = c.map((x) => x + 1), l = c.map((x) => x - 1), v = c.map(() => 100);
      const u = v.slice(), z = v.slice(); u[30] = null; z[30] = 0;
      const few = v.map((x, i) => (i < 30 && i > 20 ? null : x));
      const liq = (w) => M.liquidity({ market: 'US' }, { c, v: w }, null).turnover;
      const five = { t: c.map((_, i) => 1e9 - 1e9 % 86400 + 34200 + 300 * i), v: v.map((x, i) => (i < 10 ? null : 5)) };
      return { cmf: I.cmf(h, l, c, u), cmfz: I.cmf(h, l, c, z), few: I.cmf(h, l, c, few), obv: I.obv(c, u), liq: [liq(v), liq(u.map((x, i) => (i < 38 ? x : null))), liq(v.map(() => null)), liq(v.map(() => 0))], empty: M.liquidity({ market: 'US' }, null, five).empty };""",
               {"c": [50 + (i % 7) for i in range(40)]})
    assert out["cmf"][30] is None and out["cmfz"][30] is not None and out["cmf"][31] == pytest.approx(out["cmfz"][31]) and out["few"][30] is None
    assert out["obv"][30] is None and out["obv"][31] == out["obv"][29] + 100 and None not in out["obv"][:30]
    assert out["liq"][0] > 0 and out["liq"][1] > 0 and out["liq"][2] is None and out["liq"][3] == 0
    assert out["empty"] == pytest.approx(1 - 30 / (78 - 10))


@needs_node
def test_the_score_never_reads_unknown_as_zero():
    n = 300
    c = [100 + 5 * np.sin(i / 9) + i / 30 for i in range(n)]
    d = {"t": list(range(20000, 20000 + n)), "o": c, "h": [x * 1.01 for x in c], "l": [x * .99 for x in c], "c": c, "v": [1e6] * n}
    out = node("""const Q = require('./site/quickgrade.js'), f = (v) => { const x = Q.facts({ d: Object.assign({}, D, { v }) }); return [x.turnover, x.idle, x.brk.vr]; }, set = (is, q) => D.v.map((x, i) => (is.includes(i) ? q : x));
      return { all: f(D.v), some: f(set([285, 290], null)), zero: f(set([285, 290], 0)), last: f(set([299], null)), none: f(D.v.map(() => null)), many: f(set([...Array(11)].map((_, i) => 280 + i), null)) };""", d)
    assert out["some"][1] == [0, 18] and out["zero"][1] == [2, 20] and out["some"][2] == pytest.approx(1) and out["zero"][2] == pytest.approx(50 / 48)
    assert out["last"][2] is None and out["last"][0] > 0 and out["none"][0] is None and out["many"][2] is None and out["all"][2] == 1


@needs_node
def test_the_brief_does_not_compare_a_half_day():
    """A half day with 40% of the usual volume was called weak; the days after it had it in their average."""
    t = [d for d in range(20700, 20812) if (d + 3) % 7 < 5]                              # day numbers of weekdays
    half = (date(2026, 12, 24) - date(1970, 1, 1)).days
    t = [d for d in t if d < half][-60:] + [half]
    c = [50 + i / 10 for i in range(61)]
    v = [1e6] * 60 + [4e5]
    out = node("""const B = require('./site/brief.js'), run = (t, v, mk) => { const d = { t, o: D.c, h: D.c.map((x) => x * 1.01), l: D.c.map((x) => x * 0.995), c: D.c, v };
        const x = { r: { market: mk, price: D.c[60], short_term: {} }, market: mk, fund: false, P: { d, div: [] }, live: false, full: d, thin: false, plan: null, filings: { rows: [], checked: true }, news: { at: 5, pts: [] }, due: null };
        const b = B.build(x); return Object.assign({}, b.rows.find((r) => r.key === 'vol'), { head: b.headline }); };
      const last = D.v.slice(0, 60), on = (q) => last.concat([q]), after = (q) => D.v.map((x, i) => (i === 40 ? q : 1e6));
      const T2 = D.t.map((x, i) => (i === 40 ? D.half : i < 40 ? D.half - 57 + i : D.half + i - 40 + 20));
      return { half: run(D.t, D.v, 'HK'), us: run(D.t, D.v, 'US'), unsaid: run(D.t, on(null), 'HK'), old: run(D.t, on(0), 'HK'), full: run(D.t.map((x) => x - 1), D.v, 'HK'), low: run(D.t, D.v.map((x, i) => (i === 59 ? 5e5 : x)), 'HK'), short: run(D.t, D.v.map((x, i) => (i < 40 ? null : x)), 'HK'), quiet: run(D.t.map((x) => x - 1), on(0), 'HK'), avg: run(T2, after(3e5), 'HK') };""",
               {"t": t, "c": c, "v": v, "half": half})
    a = out["half"]
    assert a["half"] and not a["weak"] and a["ratio"] is None and a["avg"] == 1e6 and "(half day: the market closed at 12:00 noon" in a["text"][0] and "short trading day" in a["text"][1]
    assert "had 1.00× its average (about usual)." in a["text"][0] and "; the last full day, " in a["text"][1] and a["text"][0].count(". ") <= 1 and "weak" not in a["text"][0] + a["text"][1] + a["head"][0]
    b = out["low"]                                                                          # the check for weak volume: the last full day decides
    assert b["weak"] and b["stance"] == "Neutral" != a["stance"] and "had 0.50× its average (weak)." in b["text"][0] and b["ratio"] is None
    s = out["short"]                                                                        # 20 full days before the half day, too few before the last full day: not known
    assert s["avg"] == 1e6 and not s["weak"] and s["stance"] == "Neutral" and "the last full day" not in s["text"][0]
    assert "1:00 p.m. New York time" in out["us"]["text"][0]
    for k in ("unsaid", "old"):                                                             # not known, also as a 0 in an old file: not a day without trading
        assert "not reported yet" in out[k]["text"][0] and "we don't know the number yet" in out[k]["text"][1] and "nobody traded" not in out[k]["text"][1] and out[k]["ratio"] == 1
    assert out["full"]["weak"] and out["full"]["ratio"] == pytest.approx(.4) and "no shares traded in the 1 session since" in out["quiet"]["text"][0]
    assert out["avg"]["avg"] == 1e6                                                         # a half day among the 20 days before is left out


@needs_node
def test_the_page_names_a_half_day_and_whether_it_is_over():
    out = node("""const L = require('./site/live.js'), f = (d, m, t) => L.halfText(d, m, new Date(t));
      return [f('2026-12-31', 'HK', '2026-12-31T03:00:00Z'), f('2026-12-31', 'HK', '2026-12-31T05:00:00Z'), f('2025-12-24', 'US', '2026-12-31T05:00:00Z'), f('2026-12-30', 'HK', '2026-12-31T05:00:00Z')];""")
    assert out[0][0] == "Half day: the market closes at 12:00 noon Hong Kong time" and out[1][0] == "Half day: the market closed at 12:00 noon Hong Kong time"
    assert out[2][0] == "Half day: the market closed at 1:00 p.m. New York time" and out[3] is None


# ------------------------------------------------------------------ 3 and 4: one update a day, after the real close
CLOSES = {"HK": {False: (16, 40), True: (12, 40)}, "US": {False: (16, 25), True: (13, 25)}}
LAST = date(2028, 12, 31)


def trading_days(m, last=LAST):
    d = date(2026, 12, 25)
    while d <= last:
        if LK.trades_on(m, d):
            yield d
        d += timedelta(days=1)


def test_every_trading_day_until_2028_has_one_start_right_after_its_close():
    halves = {"HK": 0, "US": 0}
    for m in ("HK", "US"):
        for d in trading_days(m):
            half = PX.is_half(d, m)
            halves[m] += half
            at = LK.update_at(m, d)
            assert (at.hour, at.minute) == CLOSES[m][half] and at.date() == d
            now, done, began = at.astimezone(UTC) - timedelta(minutes=30), {}, []
            while now < at.astimezone(UTC) + timedelta(hours=9):                                # a look every 10 minutes, all afternoon and evening
                for key, _ in LK.due_updates(now, done, "phase1"):
                    if f"-{m}-" in key:
                        done[key] = now.strftime("%Y-%m-%dT%H:%M:%SZ")
                        began.append((key, now))
                now += timedelta(minutes=10)
            assert [k for k, _ in began] == [f"update-{m}-{d}", f"data-{m}-{d}"] and began[0][1] == at.astimezone(UTC), (m, d, began)
            # the download copies from before this close are old by then, and that day's closing prices are the ones expected
            sym = "0700.HK" if m == "HK" else "NVDA"
            t = at.timestamp()
            assert PX.expected_last_day(sym, t) == d and not PX.is_current(t - 3600, sym, t) and PX.is_current(t - 60, sym, t)
            # a keeper that comes back late starts it as long as on a full day, not longer
            late = LK.last_call(m, d).astimezone(UTC)
            assert [k for k, _ in LK.due_updates(late - timedelta(minutes=1), {}, "x") if f"-{m}-" in k] and not [k for k, _ in LK.due_updates(late, {}, "x") if f"-{m}-" in k]
    assert halves == {"HK": 5, "US": 3}                                                          # HK Dec 31, Feb 5, Dec 24 and 31, Jan 25; US Nov 26, Jul 3, Nov 24


def test_without_the_calendar_the_old_times_hold(monkeypatch):
    monkeypatch.setattr(LK.LP, "DAYS", {k: {"HK": set(), "US": set()} for k in ("HOLIDAYS", "HALF")})
    monkeypatch.setattr(PX, "_calendar", lambda name: {})
    for m, d in (("HK", date(2026, 12, 31)), ("US", date(2027, 11, 26))):
        assert (LK.update_at(m, d).hour, LK.update_at(m, d).minute) == LK.AFTER_CLOSE[m]
    assert PX.last_final_close("HK", datetime(2026, 12, 31, 5, tzinfo=UTC).timestamp()) == datetime(2026, 12, 30, 8, 30, tzinfo=UTC).timestamp()


def run(title, t, event="workflow_dispatch", conclusion=None, end=None):
    return {"display_title": title, "created_at": t, "updated_at": end or t, "event": event, "conclusion": conclusion}


def test_an_update_that_was_started_already_is_not_started_again(monkeypatch):
    now = datetime(2026, 12, 31, 5, 30, tzinfo=UTC)                                              # 13:30 in Hong Kong, a half day
    up, data = "update-HK-2026-12-31", "data-HK-2026-12-31"
    title = lambda key, collect: f"Full update: after the Hong Kong close: x ({key}), company data: {collect}"      # noqa: E731
    first = run(title(up, "none"), "2026-12-31T04:40:05Z")
    assert LK.begun([first], up, now) == "2026-12-31T04:40:05Z" and LK.begun([first], data, now) is None
    assert LK.begun([first], "update-US-2026-12-31", now) is None and LK.begun([first], "update-HK-2026-12-30", now) is None
    hand = lambda t, collect="all", tail="", **k: run(f"Full update: started by hand, company data: {collect}{tail}", t, **k)      # noqa: E731
    assert LK.begun([hand("2026-12-31T04:45:00Z")], up, now) and LK.begun([hand("2026-12-31T04:45:00Z")], data, now)
    assert LK.begun([hand("2026-12-31T04:45:00Z", "none")], up, now) and not LK.begun([hand("2026-12-31T04:45:00Z", "none")], data, now)
    assert not LK.begun([hand("2026-12-31T04:45:00Z", "US")], data, now)
    for bad in (hand("2026-12-31T04:20:00Z"), hand("2026-12-31T04:45:00Z", conclusion="failure"), hand("2026-12-31T04:45:00Z", tail=" (test)")):
        assert LK.begun([bad], up, now) is None                                                   # before the close; failed; a test with few names
    timer = "Full update: backup timer, company data: all"
    assert LK.begun([run(timer, "2026-12-31T04:50:00Z", "schedule")], up, now) and not LK.begun([run(timer, "2026-12-31T04:50:00Z", "schedule", "success", "2026-12-31T04:51:00Z")], up, now)
    # GitHub's list can't be read, or looks different: the update starts, as before
    for bad in (RuntimeError("500"), None):
        def gh(*a, **k):
            if bad:
                raise bad
            return {"workflow_runs": [{"id": 1}]}
        monkeypatch.setattr(LK, "gh", gh)
        assert LK.begun_already("o/r", "t", up, now) is None
    yml = (ROOT / ".github" / "workflows" / "nightly.yml").read_text()
    name = next(x for x in yml.splitlines() if x.startswith("run-name:"))
    assert "inputs.reason" in name and "company data: ${{ inputs.collect || 'all' }}" in name     # where begun() looks


@needs_node
def test_a_timed_run_that_is_skipped_never_waits_in_the_queue():
    """GitHub keeps one waiting run per group and cancels an older one: the gate must be outside, or a timed run could push out the company data."""
    text = (ROOT / ".github/workflows/nightly.yml").read_text()
    top, jobs = text.split("\njobs:\n")
    part = dict(re.findall(r"(?ms)^  (\w+):\n(.*?)(?=^  \w+:\n|\Z)", jobs))
    assert list(part) == ["gate", "build", "deploy"] and "concurrency:" not in top and "concurrency:" not in part["gate"]
    assert "    needs: gate\n" in part["build"] and "    concurrency:\n      group: nightly\n      cancel-in-progress: false\n" in part["build"]


def test_the_close_before_is_the_last_trading_days_or_unknown():
    px = lambda *days: pd.DataFrame({"close": [10.0 + i for i in range(len(days))]}, index=pd.to_datetime(list(days)))  # noqa: E731
    assert PX.close_before(px("2026-12-24", "2026-12-28"), "US") == 10 and PX.close_before(px("2026-12-24", "2026-12-28"), "HK") == 10       # Christmas and a weekend
    assert PX.close_before(px("2026-12-22", "2026-12-24"), "US") is None                    # Dec 23 is missing
    assert PX.close_before(px("2026-12-24"), "US") is None


def test_the_page_and_the_job_name_the_same_next_update():
    """Without status.json the page works it out itself: the same moment for every trading day until the end of 2028, seen from
    the morning, from just before the update and from just after it. With status.json it takes the job's."""
    ask = []
    for m in ("HK", "US"):
        for d in trading_days(m):
            at = LK.update_at(m, d).astimezone(UTC)
            ask += [[m, (at + timedelta(minutes=k)).strftime("%Y-%m-%dT%H:%M:%SZ")] for k in (-300, -1, 0, 1)]
    want = [LK.next_updates(datetime.fromisoformat(t.replace("Z", "+00:00")), {})[m] for m, t in ask]
    got = node("const L = require('./site/live.js'); return D.map(([m, t]) => L.nextUpdate(m, new Date(t)).toISOString().slice(0, 19) + 'Z');", ask)
    assert len(ask) > 3900 and got == want
    now = "2026-12-31T03:00:00Z"
    told = lambda t: node("const L = require('./site/live.js'); return L.nextUpdate('HK', new Date(D[0]), { next_update: { HK: D[1] } }).toISOString();", [now, t])      # noqa: E731
    assert told("2026-12-31T04:41:00Z") == "2026-12-31T04:41:00.000Z"
    assert told("2026-12-30T08:40:00Z") == told("nonsense") == told(None) == "2026-12-31T04:40:00.000Z"      # over or unreadable: worked out
    # started already: the job names the next trading day's
    assert LK.next_updates(datetime(2026, 12, 31, 4, 41, tzinfo=UTC), {})["HK"] == "2027-01-04T08:40:00Z"


# ------------------------------------------------------------------ 7: the archive of the whole market
def test_the_archive_of_the_hong_kong_market_only_grows(tmp_path, monkeypatch):
    cache, store = tmp_path / "cache", tmp_path / "store"
    (cache / "hk_quotes").mkdir(parents=True)

    def put(day, q):
        (cache / "hk_quotes" / f"{day}.json.gz").write_bytes(gzip.compress(json.dumps(q).encode()))
    put("20261130", {"5": {"ccy": "HKD", "p": 100.0, "h": 101.5, "v": 1000.0, "c": 101.0, "l": 99.5, "o": 100.5}})        # read by the older program: no name, no turnover
    put("20261224", {"700": {"n": 'A, "B" CO', "ccy": "HKD", "p": 351.0, "h": 352.0, "v": 5e6, "c": 350.2, "l": 349.0, "t": 1.75e9, "o": 351.0}, "853": {"n": "MICROPORT", "ccy": "HKD", "x": 1}, "9638": {"n": "F", "ccy": "HKD", "p": 23.0, "h": None, "v": None, "c": 23.0, "l": None, "t": None}})
    assert ARC.add(cache, store) == {"2026-11-30": 1, "2026-12-24": 3}
    nov, dec = store / "hk_market" / "2026-11.csv.gz", store / "hk_market" / "2026-12.csv.gz"
    a, b = nov.read_bytes(), gzip.decompress(dec.read_bytes()).decode()
    assert gzip.decompress(a).decode().splitlines()[1] == "2026-11-30,5,,HKD,100,100.5,101.5,99.5,101,1000,,"
    assert '2026-12-24,700,"A, ""B"" CO",HKD,351,351,352,349,350.2,5000000,1750000000,' in b and "2026-12-24,853,MICROPORT,HKD,,,,,,,,1" in b and "2026-12-24,9638,F,HKD,23,,,,23,,," in b
    put("20261224", {"700": {"c": 1.0}})                                                                                  # a day that is there never changes
    put("20261228", {"700": {"c": 352.0, "v": 1.0}})
    (cache / "hk_quotes" / "20261229.json.gz").write_bytes(b"broken")
    assert ARC.add(cache, store) == {"2026-12-28": 1} and nov.read_bytes() == a and gzip.decompress(dec.read_bytes()).decode().startswith(b)
    assert ARC.add(cache, store) == {} and ARC.add(tmp_path / "nothing", store) == {}
    monkeypatch.setattr(config, "STORE", store)
    q = hkex.archived_quotations(date(2026, 12, 24))
    assert q[700] == {"c": 350.2, "h": 352.0, "l": 349.0, "v": 5e6, "o": 351.0} and q[9638]["v"] is None and hkex.archived_quotations(date(2027, 1, 4)) == {}
    step = (ROOT / ".github" / "workflows" / "nightly_build.yml").read_text()
    assert "python scripts/hk_market_log.py cache store || echo" in step                                                  # a failure never stops the job
