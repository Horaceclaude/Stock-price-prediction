"""Would a "2 to 4 weeks" score pay in Hong Kong? A test with its plan written down first (December 28, 2026).

Why: Hong Kong trades of up to 5 trading days with 60 to 69 points lose 0.20% on average after costs (about 0.40% for a share, both ways). A longer
trade pays those costs only once for a longer way, so the owner asked for a test of longer trades.

The plan, fixed before this script ran:
  trade    buy at the next day's open, sell at the close 10 or 20 trading days later (40 only for information), costs of quick_stats.py; once
           without a stop, once with the site's stop, widened with the square root of the time (a gap through it fills at the open)
  rule A   the quick-trade score as it is: 60 points or more
  rule B   a score made for the longer trade: the effect of every sign of quick_stats.py on the 10- or 20-day result against equally jumpy stocks
           of the same day, shrunk by its uncertainty, measured only in the years before (trades that end in the tested year are left out); bought
           when the sum of the effects is more than the costs
  bar      ALL of these, or no new score: a gain after costs in the earlier years (A: 2015-2019, B: 2017-2019, it needs two years to learn) AND in
           2020-2026; in 2020-2026, years that the score's averages have not seen, t of 3 or more for the result after costs. 3 and not 2,
           because several rules are tried: 2 rules x 2 lengths x with and without a stop = 8 tries
  also     shown, not part of the bar: the lead over the average stock of the same days, the years one by one, stocks bought in ordinary
           weeks only (no trade open in the last 10 trading days of a year), points against results, 40 days
  known    before this plan, rule A without a stop had been looked at for 2020-2026 (10 days +0.49%, t 1.2; 20 days +1.32%, t 1.8): it can
           hardly pass. Delisted companies are missing from the prices, so all averages are a little too good, more so for longer trades.

    python scripts/research/hk_longer.py --data DIR [--out docs/hk_longer.json]        (the same DIR as quick_stats.py; about 3 minutes)
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import quick_stats as Q  # noqa: E402

BAR_T, LENGTHS, INFO = 3.0, (10, 20), (40,)


def hold(D: dict, h: int, stop: bool) -> np.ndarray:
    """the result of every trade before costs: next open to the close h days later, or to the stop"""
    O = Q.lead(D["o"], 1)
    if not stop:
        return np.clip(Q.lead(D["c"], h) / O - 1, -.9, 3.0)
    s = D["c"] - Q.stop_distance(D) * np.sqrt(h / Q.H) * D["A"]
    R, live = np.full(O.shape, np.nan, np.float32), np.isfinite(O) & (O > s)
    end = np.isfinite(Q.lead(D["c"], h))
    for i in range(1, h + 1):
        op, lo = Q.lead(D["o"], i), Q.lead(D["l"], i)
        z = live & end & (op <= s) & (i > 1)
        R[z], live = op[z] / O[z] - 1, live & ~z
        z = live & end & (lo <= s)
        R[z], live = s[z] / O[z] - 1, live & ~z
    z = live & end
    R[z] = Q.lead(D["c"], h)[z] / O[z] - 1
    return np.clip(R, -.9, 3.0)


def edge(D: dict, F: dict, J: np.ndarray, h: int, first: int) -> np.ndarray:
    """rule B: the sum of the signs' effects, in shares of the price, measured in the years before each year"""
    out, left = np.full(J.shape, np.nan), Q.left_in_year(D["T"], D["yr"])
    for y in [int(y) for y in np.unique(D["yr"]) if y >= first]:
        per = (D["yr"] >= Q.START) & ((D["yr"] < y - 1) | ((D["yr"] == y - 1) & (left > h)))
        eff, z = Q.sign_effects(D, J, F, per), D["yr"] == y
        out[z] = sum(np.where(F[k][z] > 0, F[k][z] * e[0], 0) for k, e in eff.items()) * D["n"][z]
    return np.where(D["S"] & ~D["soon"], out, np.nan)


def run(folder: Path) -> dict:
    Z = Q.prepare(folder, "HK")
    D, ok = Z.D, Z.D["S"] | Z.D["E"]
    cost, yr, left = np.broadcast_to(Z.cost, ok.shape), D["yr"], Q.left_in_year(D["T"], D["yr"])
    new, _ = Z.unseen()
    seen, _ = Z.scored(Z.measured(), np.ones(len(yr), bool))
    points = np.floor(np.where((yr >= 2020)[:, None], new, seen) + .5)

    def record(R, z, h):
        N, a = np.where(ok, R - cost, np.nan), np.nanmean(np.where(D["S"], R, np.nan), 1, keepdims=True)
        z = z & np.isfinite(N)
        net, x = Q.tstat(N, z, h), Q.tstat(R - a, z, h)
        r = lambda v, d=5: None if not np.isfinite(v) else round(float(v), d)          # noqa: E731
        return {"n": net[2], "days": int(z.any(1).sum()), "net": r(net[0]), "t": r(net[1], 2), "lead": r(x[0]), "lead_t": r(x[1], 2), "gain": r((N[z] > 0).mean(), 3) if z.any() else None}

    out = {"first": str(np.datetime64(int(D["T"][Z.full][0]), "D")), "last": str(np.datetime64(int(D["T"][-1]), "D")), "cost": Q.COST["HK"], "bar_t": BAR_T, "tests": []}
    for h in LENGTHS + INFO:
        for stop in (False, True):
            R = hold(D, h, stop)
            _, J = Q.against(R, D["S"], D["n"])
            for rule, pick, y0 in (("A", points >= 60, 2015), ("B", np.nan_to_num(edge(D, Z.F, J, h, 2017), nan=-1) > cost, 2017)):
                w = lambda a, b=9999: ((yr >= a) & (yr <= b))[:, None]                 # noqa: E731
                e, l = record(R, pick & w(y0, 2019), h), record(R, pick & w(2020), h)
                t = {"rule": rule, "days": h, "stop": stop, "early": e, "late": l, "ordinary": record(R, pick & w(2020) & (left >= h + 10)[:, None], h),
                     "years": {int(y): record(R, pick & (yr == y)[:, None], h)["net"] for y in np.unique(yr) if y >= y0},
                     "average": {"early": record(R, D["S"] & w(y0, 2019), h)["net"], "late": record(R, D["S"] & w(2020), h)["net"]},
                     "passed": bool(h in LENGTHS and (e["net"] or 0) > 0 and (l["net"] or 0) > 0 and (l["t"] or 0) >= BAR_T)}
                out["tests"].append(t)
                print(rule, h, "stop" if stop else "no stop", "early", e, "late", l, "ordinary weeks", t["ordinary"]["net"], t["ordinary"]["t"], t["years"], "PASSED" if t["passed"] else "-", flush=True)
            if not stop:
                out.setdefault("by_points", {})[h] = [[a, b, *(record(R, (points >= a) & (points < b) & w(2020), h)[k] for k in ("n", "net", "t"))] for a, b in ((0, 30), (30, 40), (40, 50), (50, 60), (60, 65), (65, 101))]
    out["passed"] = [t for t in out["tests"] if t["passed"]]
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True)
    ap.add_argument("--out", default=str(Q.ROOT / "docs" / "hk_longer.json"))
    a = ap.parse_args()
    res = run(Path(a.data))
    Path(a.out).write_text(json.dumps(res, indent=1))
    print("passed:", len(res["passed"]), "of", sum(t["days"] in LENGTHS for t in res["tests"]))
