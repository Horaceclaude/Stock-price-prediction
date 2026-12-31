"""The predicted next closing prices (site/tomorrow.js, scripts/tomorrow.js) worked out a second time, by a program that shares no code with them.

    python scripts/check_tomorrow.py <data>                 every build of the website, after `tomorrow.js build`: the numbers behind each name's
                                                            forecast; a name with a wrong one gets no forecast (the pages say why)
    python scripts/check_tomorrow.py <data> <live> <time>   the live job, after `tomorrow.js last`: the forecasts themselves, as they stand with
                                                            the prices of that moment; a wrong one is not kept for the record

What it can't check: the range's width and the drift of a day come from the nightly model and are only compared with its files.
Plain Python: the live job has no numpy."""
from __future__ import annotations

import json
import math
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from check_quick import Days, MOST_WRONG, ROOT, ZONE, day, num, reader, text

FUNDS = ["US:SPY", "US:FXI", "US:KWEB"]
DAYS, LEAST, TINY = 750, 60, 1e-10
PULL = {0: 4000, 1: 300, 2: 300}                # how strongly a stock, a fund, a share listed in both cities is held at the market's weights
PULL_INDEX, PULL_OWN = 20, 100
JUMP, OLD = 0.6, 5


def solve(a: list[list[float]], y: list[float]) -> list[float]:
    """a x = y by elimination with the largest pivot"""
    n = len(y)
    m = [list(r) + [v] for r, v in zip(a, y)]
    for i in range(n):
        k = max(range(i, n), key=lambda q: abs(m[q][i]))
        m[i], m[k] = m[k], m[i]
        for q in range(i + 1, n):
            f = m[q][i] / m[i][i]
            if f:
                m[q] = [u - f * v for u, v in zip(m[q], m[i])]
    x = [0.0] * n
    for i in reversed(range(n)):
        x[i] = (m[i][n] - sum(m[i][k] * x[k] for k in range(i + 1, n))) / m[i][i]
    return x


def steps(P: dict, days: list[int]) -> list[float | None]:
    """the log move from each of the days to the next one; None when one of the two has no trade or the move can't be true"""
    d = P["d"]
    vol = d.get("v") or [None] * len(d["t"])
    price = {t: math.log(c) for t, c, v in zip(d["t"], d["c"], vol) if num(c) and c > 0 and not (num(v) and v <= 0)}
    # the first day may be one without volume: only the trades of the day itself count, as in the test
    held = {t: math.log(c) for t, c in zip(d["t"], d["c"]) if num(c) and c > 0}
    out = []
    for a, b in zip(days, days[1:]):
        x = held[b] - price[a] if a in price and b in held else None
        out.append(None if x is None or abs(x) > JUMP else x)
    return out + [None]


def night(P: dict, days: list[int]) -> list[tuple[float, float]]:
    """one US price between a Hong Kong closing and the next opening there: (first price to last price, last close before to first price)"""
    d, out = P["d"], []
    for a, b in zip(days, days[1:]):
        some = [i for i in range(night.at(d["t"], a), night.at(d["t"], b))]
        if not some or some[0] == 0:
            out.append((0.0, 0.0))
            continue
        i, j = some[0], some[-1]
        ok = lambda x: num(x) and x > 0      # noqa: E731
        out.append((math.log(d["c"][j] / d["o"][i]) if ok(d["c"][j]) and ok(d["o"][i]) else 0.0, math.log(d["o"][i] / d["c"][i - 1]) if ok(d["o"][i]) and ok(d["c"][i - 1]) else 0.0))
    return out + [(0.0, 0.0)]


def _at(ts, t):
    import bisect
    return bisect.bisect_left(ts, t)


night.at = _at


def weights(X, y, index, own, pull, cache) -> list[float] | None:
    """what a name usually does after each of the moves: least squares on the days with a trade, held at beta times the index fund's weights"""
    n, K = len(X), len(X[0])
    if "S" not in cache:
        full = [[sum(r[i] * r[j] for r in X) for j in range(K)] for i in range(K)]
        S = [[full[i][j] / n + (TINY if i == j else 0) for j in range(K)] for i in range(K)]
        right = [sum(r[i] * v for r, v in zip(X, index)) for i in range(K)]
        cache.update(full=full, S=S, w=solve([[full[i][j] + PULL_INDEX * S[i][j] for j in range(K)] for i in range(K)], right))
    S, use = cache["S"], [t for t in range(n) if y[t] is not None]
    if len(use) < LEAST:
        return None
    beta = sum(y[t] * index[t] for t in use) / max(sum(index[t] ** 2 for t in use), 1e-9)
    goal = [beta * v for v in cache["w"]]
    if own is None:
        gone = [X[t] for t in range(n) if y[t] is None]
        a = [[cache["full"][i][j] - sum(r[i] * r[j] for r in gone) + pull * S[i][j] for j in range(K)] for i in range(K)]
        b = [sum(X[t][i] * y[t] for t in use) + pull * sum(S[i][j] * goal[j] for j in range(K)) for i in range(K)]
        return solve(a, b)
    Z = [list(X[t]) + list(own[t]) for t in use]
    N = K + 3
    a = [[sum(r[i] * r[j] for r in Z) for j in range(N)] for i in range(N)]
    b = [sum(r[i] * y[t] for r, t in zip(Z, use)) for i in range(N)]
    for i in range(K):
        for j in range(K):
            a[i][j] += pull * S[i][j]
            b[i] += pull * S[i][j] * goal[j]
    for i in range(K, N):
        a[i][i] += PULL_OWN * (sum(r[i] ** 2 for r in Z) / len(Z) + TINY)
    return solve(a, b)


def near(a, b, rel=2e-4, least=2e-6) -> bool:
    return num(a) and num(b) and abs(a - b) <= max(rel * abs(b), least)


def twins() -> dict[str, str]:
    return dict(re.findall(r"(\w+): \"(\d+)\"", re.search(r"const TWINS = \{(.*?)\}", (ROOT / "scripts" / "tomorrow.js").read_text(encoding="utf-8"), re.S)[1]))


def behind(dir_: Path) -> dict:
    """the numbers behind the forecasts, from the prices again: {market: {"names", "numbers", "wrong": {id: [what]}}}"""
    read, D, out = reader(dir_), Days(), {}
    index = [x for x in read("index.json")]
    price = lambda i: read(f"prices/{i.replace(':', '_')}.json", None)      # noqa: E731
    papers = read("filings.json", {})
    other = {hk: us for us, hk in twins().items()}
    here = {x["id"] for x in index}
    for m in ("US", "HK"):
        doc = read(f"tomorrow/{m}.json", None)
        if not doc:
            continue
        days = price("US:SPY" if m == "US" else "HK:2800")["d"]["t"]
        last, n = days[-1], len(days)
        a, b = max(0, n - 1 - DAYS), n - 2
        market = steps(price("US:SPY" if m == "US" else "HK:2800"), days)
        mk = [v if v is not None else 0.0 for v in market[a:b]]
        X, cache, bad, count = None, {}, {}, 0
        us = {f: price(f) for f in FUNDS} if m == "HK" else {}
        if m == "HK" and all(us.values()):
            N = [night(us[f], days) for f in FUNDS]
            X = [[v for f in N for v in f[k]] + [market[k - 1] if k and market[k - 1] is not None else 0.0] for k in range(n)]
            if not near(doc["last"], X[-1][-1]):
                bad["HK:2800"] = [f"last move of the index: {doc['last']} instead of {X[-1][-1]:.6g}"]
        if doc["day"] != text(last):
            bad["HK:2800" if m == "HK" else "US:SPY"] = [f"last day: {doc['day']} instead of {text(last)}"]
        soon = [text(D.after(last, 1, m)), text(D.after(last, 2, m))]
        for x in index:
            i = x["id"]
            if x["m"] != m:
                continue
            row, wrong = doc["rows"].get(i), []
            P, r = price(i), read(f"stocks/{i.replace(':', '_')}.json", None)
            h = (((r or {}).get("short_term") or {}).get("horizons") or {}).get("1") or {}
            q = h.get("price_quantiles") or {}
            if row is None:
                if P and P.get("d") and P["d"]["t"] and num(h.get("sigma")) and h["sigma"] > 0 and num(q.get("0.1")) and q["0.1"] > 0:
                    wrong.append("no forecast although every number for it is there")
            else:
                d, fund = P["d"], x.get("t") == "ETF"
                vol = d.get("v") or [None] * len(d["t"])
                traded = [t for t, v in zip(d["t"], vol) if not (num(v) and v <= 0)]

                def same(what, got, want, **k):
                    nonlocal count
                    count += 1
                    if not (near(got, want, **k) if num(want) else got == want):
                        wrong.append(f"{what}: {got} instead of {want}")
                same("last close", row["p"], d["c"][-1], rel=1e-7)
                same("trading days since the last trade", row.get("old", 0), min(60, D.between(traded[-1] if traded else 0, last, m)))
                same("average daily drift", row["e"], h.get("expected_gross"))
                same("a usual day's move", row["s"], h["sigma"])
                same("lower end of the range", math.exp(row["q"][0]), q["0.1"] / r["price"], rel=1e-5)
                same("upper end of the range", math.exp(row["q"][1]), q["0.9"] / r["price"], rel=1e-5)
                moves = steps(P, days)
                y = moves[a:b]
                twin = "US:" + other[x["s"]] if m == "HK" and x["s"] in other and "US:" + other[x["s"]] in here else None
                kind = 1 if fund else 0
                if m == "US":
                    k = [t for t in range(len(y)) if y[t] is not None]
                    low = sum(mk[t] ** 2 for t in k)
                    same("its move for each 1% of the market", row["b"], sum(y[t] * mk[t] for t in k) / low if low > 0 else 0, rel=2e-3, least=1e-4)
                elif X:
                    own, T = None, price(twin) if twin else None
                    if T and T.get("d"):
                        own = [list(v) + [moves[k - 1] if k and moves[k - 1] is not None else 0.0] for k, v in enumerate(night(T, days))]
                    w = weights(X[a:b], y, mk, own[a:b] if own else None, PULL[2 if own else kind], cache)
                    if w is None:
                        same("weights", row.get("w"), None)
                    else:
                        if own:
                            kind = 2
                            same("last own move", row.get("l"), own[-1][2])
                            same("its share in New York", row.get("o"), twin)
                        got = row.get("w") or []
                        for j, v in enumerate(w):
                            same(f"weight {j + 1}", got[j] if j < len(got) else None, v, rel=2e-3, least=2e-4)
                same("stock, fund or both cities", row["g"], kind)
                paid = [[s, sum(v["a"] for v in (papers.get("dividends") or {}).get(i, []) if v["x"] == s and num(v.get("a")) and v["a"] > 0)] for s in soon]
                paid = [v for v in paid if 0 < v[1] < d["c"][-1] / 2]
                same("dividend days", [v[0] for v in row.get("x") or []], [v[0] for v in paid])
                for got, want in zip(row.get("x") or [], paid):
                    same("dividend", got[1], want[1])
                new = sorted((v["x"], v["k"]) for v in (papers.get("changes") or {}).get(i, []) if v["x"] <= soon[1] and (v["x"] > text(last) or not num(v.get("f")) and v["k"] not in ("split", "merge")))
                same("day of another price scale", (row.get("c") or [None])[0], new[0][0] if new else None)
            if wrong:
                bad[i] = bad.get(i, []) + wrong
        out[m] = {"day": doc["day"], "names": len(doc["rows"]), "numbers": count, "wrong": bad}
    return out


# ---------------------------------------------------------------------------------------------------------------- the forecasts of a moment
def above(z: float) -> float:
    return 0.5 * (1 + math.erf(z / math.sqrt(2)))


def forecasts(doc: dict, mine: dict, usq: dict, now: float, D: Days, target: str) -> dict:
    """{id: (from, price, low, high, chance)} between two trading days: what `tomorrow.js last` keeps. mine, usq: rows of quotes.json"""
    m, start, S = doc["market"], doc["day"], doc["stats"][doc["market"]]
    ny = ZoneInfo(ZONE["US"])
    when = lambda q: datetime.fromtimestamp(q[2], timezone.utc).astimezone(ny)      # noqa: E731
    out = {}

    def since(b, q):
        """how a US price moved since Hong Kong's close, and which part of its session is over"""
        s = [list(v) for v in b["s"]]
        late = s[-1][0] if s else ""
        if q and start <= when(q).date().isoformat() < target and when(q).date().isoformat() > late:
            at, how = when(q), q[4] or "regular"
            if how == "pre":
                return (0.0, math.log(q[0] / b["pc"]), 0.0) if not s else result(s, b, 1.0)
            if num(q[3]) and q[3] > 0 and len(q) > 5 and num(q[5]) and q[5] > 0:
                s.append([at.date().isoformat(), q[5], q[3]])
                return result(s, b, spent(at, D) if how == "regular" else 1.0)
        return result(s, b, 1.0) if s else None
    result = lambda s, b, part: (math.log(s[-1][2] / s[0][1]), math.log(s[0][1] / b["pc"]), part)      # noqa: E731
    for i, r in doc["rows"].items():
        if r.get("c") and r["c"][0] <= target or r.get("old", 0) > OLD:
            continue
        kind = ("stocks", "funds", "both")[r["g"]]
        st = S[kind]
        move, wide, tilt, x = 0.0, 1.0, ([st["chance"][0], 1] if m == "US" else st["chance"]), r["e"] if m == "US" else 0.0
        if m == "US":
            def outside(q, close):
                if not q or not close > 0:
                    return None
                d, how = when(q).date().isoformat(), q[4] or "regular"
                if not (how == "post" and d == start or how == "pre" and d == target):
                    return None
                v = math.log(q[0] / close)
                return v if abs(v) < JUMP else None
            E, own, spy = S["ext"], outside(mine.get(i), r["p"]), outside(mine.get("US:SPY"), doc["rows"]["US:SPY"]["p"])
            q = mine.get(i) if own is not None else mine.get("US:SPY")
            if own is not None or spy is not None:
                part = "post" if (q[4] or "") == "post" else "early" if when(q).hour < 8 else "late"
                R = E[part]["funds" if r["g"] == 1 else "stocks"]
                if own is None:
                    move = E[part]["market"] * r["b"] * spy
                else:
                    big = abs(own) / r["s"]
                    h = min(1.0, max(0.0, (big - 1) / 2))
                    move, wide, tilt = own * (R["k"][0] + h * (R["k"][1] - R["k"][0])), R["width"][0 if big < 1 else 1 if big < 3 else 2], R["chance"]
        elif r.get("w"):
            got = [since(doc["funds"][f], usq.get(f)) for f in FUNDS]
            own = since(doc["funds"][r["o"]], usq.get(r["o"])) if r.get("o") else None
            if all(got) and (own or not r.get("o")):
                use = [v for g in got for v in g[:2]] + [doc["last"]] + ([own[0], own[1], r["l"]] if own else [])
                move = min(JUMP, max(-JUMP, sum(a * b for a, b in zip(r["w"], use))))
                wide = math.sqrt(1 - (1 - st["width"] ** 2) * min(g[2] for g in got))
        mid, base = x + move, r["p"]
        off = next((v[1] for v in r.get("x") or [] if v[0] == target), 0.0)
        out[i] = (base, base * math.exp(mid) - off, base * math.exp(mid + (r["q"][0] - r["e"]) * wide) - off, base * math.exp(mid + (r["q"][1] - r["e"]) * wide) - off,
                  above(tilt[0] + tilt[1] * (move - off / base) / (r["s"] * wide)))
    return out


def spent(at: datetime, D: Days) -> float:
    """the part of a New York session's ups and downs that is over at this time (the table of site/tomorrow.js, on half days in less time)"""
    pairs = [(int(a), float(b)) for a, b in re.findall(r"\[(\d+), ([\d.]+)\]", re.search(r"const SPENT = \{ US: (\[\[.*?\]\])", (ROOT / "site" / "tomorrow.js").read_text(encoding="utf-8"))[1])]
    h, mi = D.close(at.date().isoformat(), "US").split(":")
    t = 570 + (at.hour * 60 + at.minute - 570) * 390 / (int(h) * 60 + int(mi) - 570)
    if t >= pairs[-1][0]:
        return 1.0
    for (a, u), (b, v) in zip(pairs, pairs[1:]):
        if t <= b:
            return u + (v - u) * max(0.0, t - a) / (b - a)
    return 1.0


def kept(dir_: Path, live: Path, now: float) -> dict:
    """the forecasts just written to <live>/<market>/forecast.json, worked out again; a wrong one is taken out"""
    D, out, box = Days(), {}, reader(live)
    usq = box("US/quotes.json", {}).get("q") or {}
    for m in ("US", "HK"):
        file, doc = live / m / "forecast.json", reader(dir_)(f"tomorrow/{m}.json", None)
        F = box(f"{m}/forecast.json", None)
        if not F or not doc or abs(datetime.fromisoformat(F["made"].replace("Z", "+00:00")).timestamp() - now) > 61:
            continue
        want = forecasts(doc, (box(f"{m}/quotes.json", {}).get("q") or {}), usq, now, D, F["target"])
        wrong = {}
        for i in set(want) | set(F["rows"]):
            a, b = F["rows"].get(i), want.get(i)
            if not a or not b:
                wrong[i] = "only one of the two programs gives a forecast"
            elif not (all(near(u, v, rel=2e-5) for u, v in zip(a[:4], b[:4])) and abs(a[4] - b[4]) < 2e-4):
                wrong[i] = f"{a[:5]} instead of {[round(v, 6) for v in b]}"
        out[m] = {"names": len(F["rows"]), "wrong": wrong}
        if wrong:
            F["rows"] = {i: v for i, v in F["rows"].items() if i not in wrong}
            file.write_text(json.dumps(F, separators=(",", ":")), encoding="utf-8")
    return out


def main() -> int:
    a = sys.argv[1:]
    if len(a) == 3:
        for m, q in kept(Path(a[0]), Path(a[1]), float(a[2])).items():
            print(f"{m}: {q['names']} forecasts worked out a second time, {len(q['wrong'])} wrong", "; ".join(f"{i}: {v}" for i, v in list(q["wrong"].items())[:5]))
        return 0
    dir_ = Path(a[0])
    for m, q in behind(dir_).items():
        bad = q["wrong"]
        print(f"next close, {m}: {q['numbers']} numbers behind {q['names']} forecasts worked out a second time, {len(bad)} names with something wrong")
        for i, v in list(bad.items())[:20]:
            print(f"  {i}: " + "; ".join(v[:4]))
        f = dir_ / "tomorrow" / f"{m}.json"
        doc = json.loads(f.read_text(encoding="utf-8"))
        # one wrong name loses its forecast; when it is the index fund, or many, the program is wrong and nobody gets one
        gone = set(doc["rows"]) if len(bad) > MOST_WRONG * max(1, q["names"]) or {"US:SPY", "HK:2800"} & set(bad) else set(bad)
        doc["rows"] = {i: r for i, r in doc["rows"].items() if i not in gone}
        doc["check"] = {"numbers": q["numbers"], "names": q["names"], "wrong": sorted(gone)}
        f.write_text(json.dumps(doc, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
