"""The closing prices of a second source (Tencent's public quote address), read in every full update, so that no quick-trade score rests on
the word of one source only. It asks for all names, 60 at a time (about 20 requests), and writes second_prices.json; scripts/check_quick.py
compares them with the site's own closing prices. When the source doesn't answer, the file says so and nothing else changes.

    python scripts/second_prices.py build/data [--show]          --show: prints how far the two sources are apart (workflow "Diagnose data")"""
from __future__ import annotations

import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import live_backup as LB  # noqa: E402


def compact(answers: dict) -> dict:
    """id -> [price, its day on the exchange's clock, the close before it, high, low, volume]"""
    out = {}
    for i, d in answers.items():
        m = d["meta"]
        at = datetime.fromtimestamp(d["t"][-1], timezone.utc).astimezone(ZoneInfo(LB.ZONES[i[:2]]))
        out[i] = [d["c"][-1], at.strftime("%Y-%m-%d"), d.get("prev"), m.get("regularMarketDayHigh"), m.get("regularMarketDayLow"), m.get("regularMarketVolume"), at.strftime("%H:%M")]
    return out


def read(dir_: Path, http) -> dict:
    rows = json.loads((dir_ / "index.json").read_text(encoding="utf-8"))
    return {"read_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "source": "Tencent", "asked": len(rows), "rows": compact(LB.fetch(http, rows))}


def show(dir_: Path, S: dict) -> None:
    import statistics
    for m in ("US", "HK"):
        gap, late, times = {"close": [], "prev": [], "high": [], "low": []}, 0, {}
        for i, q in S["rows"].items():
            p = json.loads((dir_ / "prices" / f"{i.replace(':', '_')}.json").read_text(encoding="utf-8"))["d"] if i.startswith(m) else None
            if not p:
                continue
            days = [(datetime(1970, 1, 1) + timedelta(days=t)).strftime("%Y-%m-%d") for t in p["t"][-3:]]
            times[q[6]] = times.get(q[6], 0) + 1
            if q[1] != days[-1]:
                late += 1
                continue
            for k, a, b in (("close", q[0], p["c"][-1]), ("prev", q[2], p["c"][-2]), ("high", q[3], p["h"][-1]), ("low", q[4], p["l"][-1])):
                if a and b:
                    gap[k].append((abs(a / b - 1), i, a, round(b, 4)))
        print(m, "another day:", late, "| time of the price:", sorted(times.items(), key=lambda x: -x[1])[:6])
        for k, g in gap.items():
            if g:
                g.sort(reverse=True)
                print(f"  {k}: {len(g)} compared, middle {statistics.median(x[0] for x in g):.6f}, above 0.1%: {sum(x[0] > .001 for x in g)}, 0.5%: {sum(x[0] > .005 for x in g)}, 2%: {sum(x[0] > .02 for x in g)}; largest", g[:12])


def main() -> None:
    from engine.data.http import Http
    dir_ = Path(sys.argv[1])
    S = read(dir_, Http(cache_dir=Path("/tmp/none")))
    (dir_ / "second_prices.json").write_text(json.dumps(S), encoding="utf-8")
    print(f"second source: {len(S['rows'])} of {S['asked']} names answered")
    if "--show" in sys.argv:
        show(dir_, S)


if __name__ == "__main__":
    main()
