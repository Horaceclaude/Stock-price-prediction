"""Is a quick trade better when the longer trend is good too ("both high")? The owner's question of December 28, 2026.

The site keeps its 1-year ratings only since December 2026, so they can't be tested on past trades. This looks at the part of them that old prices
do show, the longer trend: strong = 12-month return in the better half of the market and price above its 200-day average; weak = neither; mixed =
one of the two. Same trades, costs and unseen years (2020 on) as the table "Past results" (quick_stats.py). It describes; it sets no rule.

    python scripts/research/both_high.py --data DIR --market US|HK        (the same DIR as quick_stats.py; about 80 seconds)
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import quick_stats as Q  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True)
    ap.add_argument("--market", required=True)
    a = ap.parse_args()
    Z = Q.prepare(Path(a.data), a.market)
    D, (score, _) = Z.D, Z.unseen()
    sc, S, N = np.floor(score + .5), D["S"] & Z.late[:, None], Z.R - Z.cost
    up, good = D["c"] > Q.mean(D["c"], 200), D["rank"] >= .5
    loser = Q.is_loser(D) if a.market == "US" else np.zeros(S.shape, bool)
    trends = (("strong", good & up), ("weak", ~good & ~up & np.isfinite(D["rank"])), ("mixed", good != up))
    groups = [("60+", sc >= Q.WATCH), ("the year's losers at the year end, 70+", (sc >= Q.BUY) & loser), ("any score", np.isfinite(sc))]
    for name, g in groups:
        for trend, w in ((("all", np.ones(S.shape, bool)),) if "losers" in name else trends):
            z = S & g & w & np.isfinite(N)
            mu, t, n = Q.tstat(N, z)
            if n >= 30:
                print(f"{a.market} {name}, trend {trend}: {n:,} trades on {int(z.any(1).sum()):,} days, after costs {100 * mu:+.2f}% (t {t:.1f}), with a gain {100 * (N[z] > 0).mean():.0f}%, worst 1 in 20 {100 * np.quantile(N[z], .05):.1f}%")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
