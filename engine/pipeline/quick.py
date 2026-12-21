"""Quick-trade ranking data: for every security, the short-term numbers its own page shows (expected result after
costs, chance of a gain after costs, typical move, 1-in-20 loss) for the next trading day, 3 trading days and 1 week,
in one small file the Quick trades page can sort, plus how well the short-term model did in its out-of-sample tests.

Standard library only, so the website-only deploy can rebuild the file from the stored stock pages
(scripts/quick_from_site_data.py) without installing the model's dependencies."""
from __future__ import annotations

import json
import math
from pathlib import Path

HORIZONS = {"1": "Next trading day", "3": "3 trading days", "5": "1 week"}


def _f(x, nd: int = 6):
    try:
        x = float(x)
    except (TypeError, ValueError):
        return None
    return round(x, nd) if math.isfinite(x) else None


def rows(results: list[dict]) -> list[dict]:
    """One compact row per security: h[horizon] = [expected after costs, chance of a gain after costs,
    typical move (sigma), 1-in-20 loss, 1 if a results announcement falls inside the period]."""
    out = []
    for r in results:
        st = r.get("short_term") or {}
        hz = st.get("horizons") or {}
        h = {}
        for k in HORIZONS:
            x = hz.get(k) or {}
            e, s = _f(x.get("expected_net")), _f(x.get("sigma"))
            if e is None or s is None or s <= 0:
                continue
            h[k] = [e, _f(x.get("prob_net_gain"), 4), s, _f(x.get("var_95")), 1 if x.get("includes_results") else 0]
        if not h:
            continue
        etf = r.get("etf") or {}
        qs = st.get("quick_score") or {}
        quick = {}
        if qs.get("score") is not None:
            # Eq 90: q = Quick score today, dq = change since the last run, qh = by horizon, qd = what moved it
            quick = {"q": qs["score"], "dq": qs.get("change"), "qh": qs.get("by_h"),
                     "qd": [[d.get("text"), 1 if d.get("up") else 0] for d in qs.get("drivers") or []]}
        out.append({**quick, "id": r["id"], "s": r.get("symbol"), "n": r.get("name"), "m": r.get("market"), "c": r.get("currency"),
                    "p": _f(r.get("price"), 4), "ps": r.get("price_step"), "rt": (r.get("scorecard") or {}).get("rating"),
                    "rt2": (r.get("scorecard_growth") or r.get("scorecard") or {}).get("rating"),
                    "t": "ETF" if r.get("is_etf") else "S", "li": bool(etf.get("leveraged_inverse")),
                    "lv": etf.get("leverage") if etf.get("leveraged_inverse") else None, "cc": bool(etf.get("covered_call")),
                    "rc": _f(st.get("round_trip_cost")), "st": int(r.get("stale_days") or 0), "h": h})
    return out


def accuracy(markets: dict) -> dict:
    """Per market and horizon: how often the short-term model picked correctly whether a security would beat or lag
    the average one (50% = coin flip) on years it had not seen, and how much the forecasts rely on it."""
    acc = {}
    for m, mm in (markets or {}).items():
        hz = ((mm or {}).get("short") or {}).get("horizons") or {}
        acc[m] = {k: {"direction": _f((hz.get(k) or {}).get("direction_hit_rate"), 4),
                      "weight": _f((hz.get(k) or {}).get("calibration_slope"), 4),
                      "years": (hz.get(k) or {}).get("test_years")} for k in HORIZONS if k in hz}
    return acc


def quick_accuracy(markets: dict) -> dict:
    """Per market: the Quick score's horizon weights, its out-of-sample test (a buyer of the top 10% vs the average
    security, before and after costs) and its live track record since the nightly archive began."""
    out = {}
    for m, mm in (markets or {}).items():
        q = (mm or {}).get("quick_score") or {}
        if q:
            out[m] = {"status": q.get("status"), "day": q.get("day"), "weights": q.get("weights"),
                      "tests": q.get("tests"), "live": q.get("live"), "n": q.get("n_scored")}
    return out


def build(results: list[dict], markets: dict, generated: str | None = None) -> dict:
    return {"generated": generated, "horizons": HORIZONS, "accuracy": accuracy(markets), "quick": quick_accuracy(markets),
            "rows": rows(results)}


def from_site_data(folder: Path | str) -> dict:
    """Rebuild quick.json from a published data folder (stocks/*.json, markets/*.json, meta.json)."""
    folder = Path(folder)
    results = [json.loads(p.read_text()) for p in sorted((folder / "stocks").glob("*.json"))]
    markets = {p.stem: json.loads(p.read_text()) for p in sorted((folder / "markets").glob("*.json"))}
    meta = json.loads((folder / "meta.json").read_text()) if (folder / "meta.json").exists() else {}
    return build(results, markets, meta.get("generated_utc"))
