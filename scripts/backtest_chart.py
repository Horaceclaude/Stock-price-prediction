"""Chart for the Quick trades backtest report: growth of 10,000 following the page's default ranking (top 10, hold
1 week, after costs) vs the equal-weight average of the same stocks and the market index, one panel per market.

    python scripts/backtest_chart.py backtest/quick_backtest.json docs/quick_trades_backtest.png
"""
import json
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.dates as mdates  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402

# categorical slots 1-3 of the validated reference palette (light); text in text inks, never the series colour
COL = {"strategy": "#257de0", "equal": "#f47230", "index": "#00b894"}
TEXT, TEXT2, GRID = "#191919", "#666666", "#e6e6e6"


def curve(eq: dict) -> pd.Series:
    s = pd.Series(eq, dtype=float)
    s.index = pd.to_datetime(s.index)
    return 10000 * s.sort_index()


def main(src: str, dst: str, horizon: str = "5") -> None:
    res = json.loads(Path(src).read_text())
    mk = [m for m, r in res["markets"].items() if (r.get("horizons") or {}).get(horizon, {}).get("strategies")]
    fig, axes = plt.subplots(1, len(mk), figsize=(6.2 * len(mk), 4.6), dpi=200, squeeze=False)
    for ax, m in zip(axes[0], mk):
        out = res["markets"][m]["horizons"][horizon]
        main_key = next(k for k in out["strategies"] if k.startswith("page default") and k.endswith("top 10"))
        st = out["strategies"][main_key]["ideal_close"]
        inv = st.get("invested_periods", 0) / max(1, st.get("periods", 1))
        name = ("Quick trades top 10 (after costs)" if inv > 0.5 else
                f"Quick trades top 10: nothing positive after costs {100 * (1 - inv):.0f}% of weeks, so cash")
        series = [("strategy", name, curve(out["strategies"][main_key]["equity_monthly"])),
                  ("equal", "All the same stocks, equal weight", curve(out["equal_weight_same_stocks"]["equity_monthly"])),
                  ("index", out["index"]["name"].split(" (")[0], curve(out["index"]["equity_monthly"]))]
        for key, label, s in series:
            ax.plot(s.index, s.values, color=COL[key], lw=2, solid_capstyle="round", solid_joinstyle="round", label=label)
        ax.set_yscale("log")
        ax.grid(True, which="major", color=GRID, lw=1, ls="-")
        ax.set_axisbelow(True)
        for sp in ("top", "right"):
            ax.spines[sp].set_visible(False)
        for sp in ("left", "bottom"):
            ax.spines[sp].set_color(GRID)
        ax.tick_params(colors=TEXT2, labelsize=8)
        ax.yaxis.set_major_locator(matplotlib.ticker.LogLocator(base=10, subs=(1.0, 2.0, 5.0)))
        ax.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f"${v:,.0f}"))
        ax.yaxis.set_minor_formatter(matplotlib.ticker.NullFormatter())
        ax.xaxis.set_major_locator(mdates.YearLocator(2))
        ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
        # direct labels at the line ends (text in text ink, a short colour key beside it), nudged apart if close
        ends = sorted(((s.iloc[-1], key, label) for key, label, s in series), reverse=True)
        last_y = None
        for v, key, label in ends:
            y = v if last_y is None or last_y / v > 1.12 else last_y / 1.12
            ax.annotate(f"${v:,.0f}", xy=(series[0][2].index[-1], y), xytext=(6, 0), textcoords="offset points",
                        va="center", fontsize=8, color=TEXT)
            ax.plot([series[0][2].index[-1]], [v], marker="o", ms=4, color=COL[key], mec="white", mew=1)
            last_y = y
        r = res["markets"][m]
        ax.set_title(f"{'United States' if m == 'US' else 'Hong Kong'}: hold 1 week, {out['trade_years']}",
                     fontsize=10, color=TEXT, loc="left")
        ax.legend(frameon=False, fontsize=8, labelcolor=TEXT, loc="upper left")
        ax.margins(x=0.08)
        ax.text(0, -0.13, f"{r['stocks']} stocks · growth of $10,000 · log scale · today's companies followed back (survivorship bias)",
                transform=ax.transAxes, fontsize=7, color=TEXT2)
    fig.tight_layout()
    Path(dst).parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(dst, facecolor="white")
    print("written", dst)


if __name__ == "__main__":
    main(*sys.argv[1:3], *(sys.argv[3:4] or []))
