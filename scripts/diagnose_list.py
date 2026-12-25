"""Which large US companies are missing from the website's list, and why?   python scripts/diagnose_list.py   (needs the nightly job's cache)

Prints the first companies of the SEC's own list (it is about in order of size) with what the last full update knows about them. Reads only what that
update has downloaded; one line per company:   place, ticker, price, own value in bn US$, value from the shares on file, value from profit / profit
per share, shares per receipt, the currency of the reports, the day the newest report ends, on the site or not."""
import math
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from engine import config  # noqa: E402
from engine.data.universe import build_universe  # noqa: E402
from engine.data.http import Http  # noqa: E402
from engine.pipeline import collect as COL  # noqa: E402


def row(b: dict | None) -> str:
    if b is None or b.get("prices") is None or not len(b["prices"]):
        return "no data" if b is None else "no prices"
    p, fund, meta = float(b["prices"]["close"].iloc[-1]), b.get("fund"), b["meta"]
    bn = lambda x: "-" if not x or not math.isfinite(x) else f"{x / 1e9:.1f}"        # noqa: E731
    last = str(pd.Timestamp(fund["period_end"].max()).date()) if fund is not None and len(fund) else "-"
    ccy = str(fund["currency"].iloc[-1]) if fund is not None and len(fund) else "-"
    eps = fund["eps_diluted"].dropna() if fund is not None and len(fund) else []
    return (f"{p:.2f} {bn(COL.market_value(b))} {bn(p * (meta.get('shares_on_file') or 0))} {bn(p * COL.shares_from_profit(fund))} "
            f"{meta.get('shares_per_receipt', 'none')} {ccy} {last} {eps.iloc[-1] if len(eps) else '-'}")


def main() -> int:
    http = Http()
    raw = http.get_json("https://www.sec.gov/files/company_tickers_exchange.json", max_age=86400)
    rows = pd.DataFrame(raw["data"], columns=raw["fields"])
    ok = set(rows.loc[rows["exchange"].isin(["Nasdaq", "NYSE"]), "cik"])
    left = rows[~rows["cik"].isin(ok)].head(80)
    print("SEC rows:", len(rows), "exchanges:", rows["exchange"].value_counts(dropna=False).to_dict())
    print("first companies without Nasdaq or NYSE:", [(int(k) + 1, r["ticker"], r["exchange"]) for k, r in left.iterrows()])
    print("asked for:", rows[rows["ticker"].isin(sys.argv[1:])].to_dict("records"))
    uni = build_universe(http, "phase1", ("US",))
    uni = uni[~uni["is_etf"]].reset_index(drop=True)
    bundles = {i: COL.load_bundle(i) for i in uni["id"]}
    have = [b for b in bundles.values() if b is not None and b.get("prices") is not None and len(b["prices"])]
    site = {b["meta"]["id"] for b in sorted(have, key=COL.rank_value, reverse=True)[: config.PHASE_SIZES["phase1"]["US"]]}
    print("place ticker price value on_file from_profit receipt currency newest eps site")
    for k, i in enumerate(uni["id"], 1):
        print(k, i[3:], row(bundles[i]), "site" if i in site else "MISSING")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
