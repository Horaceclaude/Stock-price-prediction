"""Eq 90: the Quick score, a 0-100 score for trades of a day to a week, recalculated every trading day.

Every night the short-horizon models (models.run_short_market) are re-trained on all past weeks and tested on the
last three years they had not seen, for the next trading day, 3 trading days and 1 week. Each horizon's forecast for
today becomes a rank among the market's securities, and the ranks are blended with weights equal to how reliable that
horizon proved out of sample: w_h = max(0, t-statistic of its rank correlation with what then happened). The blend's
rank is the score: 50 = an average security today, 90 = in the top 10% of its market today. A horizon whose model
found nothing reliable gets no weight; when none did, the market gets no score at all rather than a made-up one.

Everything it uses changes daily (last day's, week's and month's moves, unusual volume, overnight and daytime
returns, recent results surprises, results due soon, the sector's moves...), so the score moves every day.

Also here: which signals moved a security's score today (its drivers), the change since the last run, a 20-day
history, and the live track record, all from a small nightly archive (store/quick_scores, one file per market and
trading day, kept on the data branch).
"""
from __future__ import annotations

import gzip
import json
import math
from pathlib import Path

import numpy as np

QUICK_HORIZONS = ("1", "3", "5")
HISTORY_DAYS = 20


def _finite(x) -> bool:
    return x is not None and isinstance(x, (int, float)) and math.isfinite(x)


def horizon_weights(short_model: dict) -> dict[str, float]:
    """w_h = max(0, Newey-West t of the out-of-sample rank correlation), 0 when the horizon had no tested view or no
    spread in today's forecasts."""
    out = {}
    for h in QUICK_HORIZONS:
        hv = (short_model.get("horizons") or {}).get(h) or {}
        ic = hv.get("ic") or {}
        t = ic.get("t_nw")
        vals = [v for v in (hv.get("live") or {}).values() if _finite(v)]
        varies = len(vals) >= 10 and (max(vals) - min(vals)) > 1e-12
        out[h] = round(max(0.0, float(t)), 3) if (_finite(t) and ic.get("n") and varies) else 0.0
    return out


def pct_rank(values: dict) -> dict:
    """(rank - 0.5) / n with ties sharing their average rank: 0 < p < 1, 0.5 in the middle."""
    items = sorted(((k, v) for k, v in values.items() if _finite(v)), key=lambda kv: kv[1])
    n, out, i = len(items), {}, 0
    while i < n:
        j = i
        while j + 1 < n and items[j + 1][1] == items[i][1]:
            j += 1
        p = ((i + j) / 2 + 0.5) / n
        for k in range(i, j + 1):
            out[items[k][0]] = p
        i = j + 1
    return out


def _pct(x: float, sign: bool = True) -> str:
    return f"{x * 100:+.1f}%" if sign else f"{x * 100:.1f}%"


def _log_pct(x: float) -> str:
    return _pct(math.expm1(x))


# what each signal measured today, in plain words (raw value as computed in panel.short_panel / models.short_features)
DESCRIBE = {
    "rev_1d": lambda v: f"moved {_log_pct(-v)} on the last trading day",
    "rev_1w": lambda v: f"moved {_log_pct(-v)} over the last week",
    "rev_1m": lambda v: f"moved {_log_pct(-v)} over the last month",
    "mom_12_1": lambda v: f"{_pct(v)} over the 12 months before last month",
    "high_52w": lambda v: "at its 52-week high" if v >= 0.995 else f"{_pct(1 - v, False)} below its 52-week high",
    "max_1m": lambda v: f"biggest one-day jump last month {_log_pct(v)}",
    "vol_1m": lambda v: f"price swings of {_pct(v, False)} a year last month",
    "ivol_1m": lambda v: f"own price swings beyond the market's (idiosyncratic) last month: {_pct(v, False)} a year",
    "amihud_1m": lambda v: "how thinly it trades",
    "abn_volume": lambda v: f"trading volume {math.exp(v):.1f}x its usual level this week",
    "sue_recent": lambda v: "latest results beat the trend" if v > 0 else "latest results fell short of the trend",
    "overnight_1m": lambda v: f"{_log_pct(v)} between the close and the next open, over the last month",
    "intraday_1m": lambda v: f"{_log_pct(v)} during trading hours, over the last month",
    "seasonal": lambda v: f"this calendar month averaged {_pct(v)} in past years",
    "rev_growth": lambda v: f"revenue {_pct(v)} on a year earlier",
    "earn_growth": lambda v: f"earnings {_pct(v)} on a year earlier",
    "margin_chg": lambda v: f"profit margin {v * 100:+.1f} points on a year earlier",
    "net_issuance": lambda v: f"share count {_pct(v)} in a year",
    "tone_chg": lambda v: "latest report's tone more positive" if v > 0 else "latest report's tone more negative",
    "results_soon": lambda v: "results expected within 2 weeks" if v >= 0.5 else "no results expected within 2 weeks",
    "sector_mom_1m": lambda v: f"its sector {_log_pct(v)} over the last month",
    "ind_rev_1w": lambda v: f"{_log_pct(-v)} against its sector over the last week",
}


def describe(feature: str, raw) -> str:
    f = DESCRIBE.get(feature)
    if f is None or not _finite(raw):
        return feature
    try:
        return f(float(raw))
    except (ValueError, OverflowError):
        return feature


def compute(short_model: dict, inputs: dict, ids: list[str], n_drivers: int = 3) -> dict:
    """short_model: models.run_short_market output (live forecasts per horizon, out-of-sample tests);
    inputs: per horizon {"selected", "live_z", "live_raw", "signs"} (taken out of the model by run.py).
    Returns {"weights", "scores": {id: {"score", "by_h", "drivers"}}}; empty scores when no horizon is reliable."""
    w = horizon_weights(short_model)
    use = [h for h in QUICK_HORIZONS if w[h] > 0]
    out = {"weights": w, "scores": {}}
    if not use:
        return out
    idset = set(ids)
    ranks = {h: pct_rank({i: v for i, v in short_model["horizons"][h]["live"].items() if i in idset}) for h in use}
    blend = {}
    for i in ids:
        hs = [h for h in use if i in ranks[h]]
        if hs:
            blend[i] = sum(w[h] * (ranks[h][i] - 0.5) for h in hs) / sum(w[h] for h in hs)
    final = pct_rank(blend)
    tot = sum(w[h] for h in use)
    for i, p in final.items():
        contrib: dict[str, float] = {}
        raw_of: dict[str, float] = {}
        for h in use:
            inp = inputs.get(h) or {}
            feats, z, raw = inp.get("selected") or [], (inp.get("live_z") or {}).get(i), (inp.get("live_raw") or {}).get(i)
            if not feats or z is None:
                continue
            for k, f in enumerate(feats):
                if z[k] is None:
                    continue
                c = w[h] / tot * (inp.get("signs") or {}).get(f, 0.0) * z[k]
                contrib[f] = contrib.get(f, 0.0) + c
                if raw is not None and raw[k] is not None:
                    raw_of[f] = raw[k]
        top = sorted((kv for kv in contrib.items() if abs(kv[1]) >= 0.02), key=lambda kv: -abs(kv[1]))[:n_drivers]
        out["scores"][i] = {
            "score": int(round(100 * p)),
            "by_h": {h: int(round(100 * ranks[h][i])) for h in use if i in ranks[h]},
            "drivers": [{"f": f, "up": c > 0, "text": describe(f, raw_of.get(f))} for f, c in top],
        }
    return out


# ------------------------------------------------------------------ nightly archive (store/quick_scores)
def archive_path(folder: Path, market: str, day: str) -> Path:
    return Path(folder) / f"{market}_{day}.json.gz"


def write_archive(folder: Path, market: str, day: str, scores: dict, alphas: dict | None = None) -> Path:
    """One small file per market and trading day: {id: [score, {h: alpha}]}; a rerun for the same day replaces it."""
    p = archive_path(folder, market, day)
    p.parent.mkdir(parents=True, exist_ok=True)
    doc = {i: [v["score"], {h: round(a[i], 7) for h, a in (alphas or {}).items() if i in a and _finite(a[i])}]
           for i, v in scores.items()}
    with gzip.open(p, "wt") as fh:
        json.dump({"market": market, "day": day, "scores": doc}, fh, separators=(",", ":"))
    return p


def archived_days(folder: Path, market: str) -> list[str]:
    return sorted(p.name[len(market) + 1:-len(".json.gz")] for p in Path(folder).glob(f"{market}_*.json.gz"))


def read_archive(folder: Path, market: str, day: str) -> dict:
    try:
        with gzip.open(archive_path(folder, market, day), "rt") as fh:
            return json.load(fh).get("scores") or {}
    except (OSError, ValueError):
        return {}


def change_and_history(folder: Path, market: str, day: str, scores: dict, n: int = HISTORY_DAYS) -> dict:
    """{id: {"change": score - last archived score before `day` (None if none), "history": [[day, score], ...]}}"""
    days = [d for d in archived_days(folder, market) if d < day][-(n - 1):]
    past = {d: read_archive(folder, market, d) for d in days}
    out = {}
    for i, v in scores.items():
        hist = [[d, past[d][i][0]] for d in days if i in past[d]]
        prev = hist[-1][1] if hist and hist[-1][0] == (days[-1] if days else None) else None
        out[i] = {"change": (v["score"] - prev) if prev is not None else None,
                  "history": hist + [[day, v["score"]]]}
    return out


def live_record(folder: Path, market: str, closes: dict, costs: dict | None = None, top: float = 0.9) -> dict:
    """The score's own track record since the archive began: for each archived day and horizon, how much the
    securities scoring in the top 10% beat the average scored security over the next 1, 3 and 5 trading days (log
    returns from `closes`: id -> pandas Series of adjusted closes), before and after one round trip of costs.
    Days without enough later prices yet are skipped."""
    costs = costs or {}
    rec = {h: [] for h in QUICK_HORIZONS}
    days = archived_days(folder, market)
    for d in days:
        sc = read_archive(folder, market, d)
        if len(sc) < 30:
            continue
        rows = []
        for i, (s, _a) in sc.items():
            px = closes.get(i)
            if px is None or len(px) == 0:
                continue
            idx = px.index.searchsorted(np.datetime64(d), side="right") - 1   # the close the score was made from
            if idx < 0 or str(px.index[idx].date()) != d:
                continue
            rows.append((s, i, idx, px))
        for h in QUICK_HORIZONS:
            k = int(h)
            fw = [(s, i, math.log(px.iloc[idx + k] / px.iloc[idx])) for s, i, idx, px in rows
                  if idx + k < len(px) and px.iloc[idx] > 0 and px.iloc[idx + k] > 0]
            if len(fw) < 30:
                continue
            allm = float(np.mean([x[2] for x in fw]))
            cut = np.quantile([x[0] for x in fw], top)
            tops = [x for x in fw if x[0] >= cut]
            gross = float(np.mean([x[2] for x in tops])) - allm
            net = gross - float(np.mean([costs.get(x[1], 0.0) for x in tops]))
            rec[h].append((d, gross, net, len(fw)))
    out = {"first_day": days[0] if days else None, "days_archived": len(days), "horizons": {}}
    for h, xs in rec.items():
        if xs:
            g = np.array([x[1] for x in xs])
            nt = np.array([x[2] for x in xs])
            row = {"days": len(xs), "gross_mean": float(g.mean()), "net_mean": float(nt.mean()),
                   "gross_hit_rate": float((g > 0).mean()), "net_hit_rate": float((nt > 0).mean()),
                   "last_day": xs[-1][0], "n_universe": float(np.mean([x[3] for x in xs]))}
            # drawdown and information ratio from periods that don't overlap (every h-th day), h-day periods: 252/h a year.
            # The website shows them (and win rates) only from 20 results on.
            k = int(h)
            sub = [(x[1], x[2]) for x in xs[::k]]
            st = _edges(sub, 252.0 / k)
            row.update({"n_independent": len(sub), "net_max_drawdown": st.get("net_max_drawdown"),
                        "net_info_ratio_ann": st.get("net_info_ratio_ann"), "net_ci95": st.get("net_ci95")})
            out["horizons"][h] = row
    return out


def _edges(arr, per_year: float) -> dict:
    from .models import edge_stats     # (models imports this module's neighbours; imported here to keep it light)
    return edge_stats(arr, per_year=per_year)
