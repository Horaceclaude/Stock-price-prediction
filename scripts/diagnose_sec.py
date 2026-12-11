"""Print how SEC tags a few companies' profit and share figures (no secrets are printed).

Run by the "Diagnose data" workflow, which supplies the SEC contact setting:
    python scripts/diagnose_sec.py MA XOM AVGO ITW VRSN TD"""
import sys
from collections import Counter
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from engine.data import fundamentals as F  # noqa: E402
from engine.data.http import Http  # noqa: E402

http = Http()
tickers = {t.upper() for t in sys.argv[1:]}
m = http.get_json("https://www.sec.gov/files/company_tickers.json", max_age=86400) or {}
cik = {v["ticker"].upper(): int(v["cik_str"]) for v in m.values() if v.get("ticker", "").upper() in tickers}
for t in sorted(tickers):
    print(f"\n==== {t}  CIK {cik.get(t)}")
    if t not in cik:
        continue
    facts = F.sec_companyfacts(http, cik[t])
    if not facts:
        print("   companyfacts: NOT AVAILABLE (request failed or empty)")
        continue
    taxos = facts.get("facts", {})
    print("   taxonomies:", {k: len(v) for k, v in taxos.items()})
    for tx, concepts in taxos.items():
        for name, c in concepts.items():
            if any(w in name for w in ("NetIncome", "ProfitLoss", "SharesOutstanding", "Revenues")) and len(name) < 70:
                for unit, rows in c.get("units", {}).items():
                    fy = [r for r in rows if r.get("form") in F.ANNUAL_FORMS and "start" in r
                          and 350 <= (pd.Timestamp(r["end"]) - pd.Timestamp(r["start"])).days <= 380]
                    inst = [r for r in rows if r.get("form") in F.ANNUAL_FORMS and "start" not in r]
                    last = max((r["end"] for r in fy or inst), default="-")
                    forms = Counter(r.get("form") for r in rows)
                    print(f"   {tx}:{name} [{unit}] facts={len(rows)} annual-duration={len(fy)} annual-instant={len(inst)} latest={last} forms={dict(forms.most_common(4))}")
    df = F.sec_fundamentals(facts)
    fy = df[df["ptype"] == "FY"].tail(3) if len(df) else df
    print("   parsed FY rows:\n", fy[["period_end", "revenue", "net_income", "shares_outstanding"]].to_string() if len(fy) else "   none")
    dei = facts.get("facts", {}).get("dei", {}).get("EntityCommonStockSharesOutstanding", {}).get("units", {}).get("shares", [])
    print("   dei shares (last 4):", [(r["end"], r["val"], r.get("form")) for r in dei[-4:]])
