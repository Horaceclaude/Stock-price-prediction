"""Under which names do US companies report their debt to the SEC, and which numbers of their statements does the website miss?   python scripts/diagnose_debt.py   (needs the nightly job's cache)

Reads only the SEC files the last full update has downloaded, and asks the SEC for none of them again. One line per company:
ticker | last year end | last quarter end | what the website counts as debt | liabilities | equity | interest paid | every debt name with its value at
the year end / at the quarter end. In millions of the currency of the reports. A second line for those whose debt isn't known, or whose interest is
more than a tenth of it: every amount of the balance sheet above 2% of the assets."""
import re
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from engine.data import fundamentals as F  # noqa: E402
from engine.data.http import Http  # noqa: E402

WORD = re.compile(r"Debt|Borrowing|NotesPayable|NotesAndLoans|LoansPayable|CommercialPaper|LineOfCredit|LeaseObligation|FinanceLeaseLiabilit|SeniorNotes|SeniorLongTermNotes|ConvertibleNotes|BondsIssued|LoansReceived|FederalHomeLoan")
NOT = re.compile(r"FairValue|Maturit(?!ies$)|Proceeds|Repay|Unamort|Discount|FaceAmount|Interest|Available|Capacity|Securities|Percent|Rate|Gain|Loss|Expense|Payments|Issuance|Covenant|Undiscounted|Deferred|Extinguish|Increase|Cost|Receivable|Weighted|Asset|Equity|Due(In|After|Next)|Term$|Remaining|Pledged|Collateral|Swap|Hedg|Unused|Conversion|Average|MaximumAmount|Guarant")


def at(taxos: dict, name: str, day: str, ccy: str | None):
    """the newest value of an amount on a day, in millions"""
    best = None
    for tx in taxos.values():
        _, facts = F._unit_facts(tx.get(name) or {}, per_share=False, currency=ccy)
        for f in facts:
            if f.get("end") == day and "start" not in f and (best is None or f["filed"] >= best[0]):
                best = (f["filed"], f["val"])
    return None if best is None else round(best[1] / 1e6)


FLOW = re.compile(r"^(Revenue|SalesRevenue|GrossProfit$|CostOfSales$|CostOfRevenue$|ProfitLoss$|NetIncomeLoss|InterestIncomeExpenseNet$|NoninterestIncome$|PurchaseOfProperty|PurchaseOfIntangible|AdditionsTo|Depreciat|Amortization|CostOfGoodsAndServicesSoldDep|OtherDepreciation|AdjustmentsForDepr|AdjustmentsForAmort|DepreciationExpense|InterestExpense|InterestPaid|InterestAndDebt|InterestCosts|FinanceCosts|PaymentsTo(Acquire|Develop|Explore)|PaymentsForCapital|PurchaseOf|PaymentsForRepurchase|PaymentsOfDividend|DividendsPaid|DividendsCommon|ProfitLoss|NetIncomeLoss|IncomeLossFromContinuing|OperatingIncomeLoss|ProfitLossFromOperating|CapitalExpend)")
STOCK = re.compile(r"^(StockholdersEquity|Equity|MinorityInterest|NoncontrollingInterest|RedeemableNoncontrolling|PartnersCapital|MembersEquity|Liabilities$|LiabilitiesAnd|LiabilitiesNoncurrent$|Assets$)")


def of_year(taxos: dict, day: str, ccy: str | None) -> str:
    """amounts of the year that ended on a day (and equity on that day), in millions, by name; the newest report counts"""
    out = {}
    for tx in taxos.values():
        for name in tx:
            if not (FLOW.match(name) or STOCK.match(name)):
                continue
            best = None
            for f in F._unit_facts(tx[name], per_share=False, currency=ccy)[1]:
                if f.get("end") != day or f.get("form") not in F.ANNUAL_FORMS or ("start" in f) != bool(FLOW.match(name)):
                    continue
                if "start" in f and not 350 <= (pd.Timestamp(day) - pd.Timestamp(f["start"])).days <= 380:
                    continue
                if best is None or f["filed"] >= best[0]:
                    best = (f["filed"], f["val"])
            if best and best[1]:
                out[name] = round(best[1] / 1e6)
    return " ".join(f"{k}={v}" for k, v in sorted(out.items()))


def main() -> int:
    http = Http()
    raw = http.get_json("https://www.sec.gov/files/company_tickers_exchange.json", max_age=5 * 86400)
    rows, seen = pd.DataFrame(raw["data"], columns=raw["fields"]), set()
    n = 0
    for _, r in rows.iterrows():
        url = f"https://data.sec.gov/api/xbrl/companyfacts/CIK{int(r['cik']):010d}.json"
        if r["cik"] in seen or not http._key(url, None).exists():
            continue
        seen.add(r["cik"])
        facts = http.get_json(url, max_age=None)
        fund = F.sec_fundamentals(facts) if facts else None
        if fund is None or not len(fund):
            continue
        taxos, year, qu = {k: v for k, v in facts["facts"].items() if k in ("us-gaap", "ifrs-full")}, fund[fund["ptype"] == "FY"], fund[fund["ptype"] == "I"]
        if not len(year):
            continue
        y, ccy = year.sort_values("period_end").iloc[-1], F._reporting_currency(taxos)
        d1 = str(y["period_end"].date())
        d2 = str(qu["period_end"].max().date()) if len(qu) else "-"
        names = sorted({k for tx in taxos.values() for k in tx if WORD.search(k) and not NOT.search(k)})
        vals = [(k, at(taxos, k, d1, ccy), at(taxos, k, d2, ccy)) for k in names]
        mn = lambda x: "-" if pd.isna(x) else round(float(x) / 1e6)      # noqa: E731
        print(f"DEBT|{r['ticker']}|{d1}|{d2}|{mn(y['total_debt'])}|{mn(y['total_liabilities'])}|{mn(y['equity'])}|{mn(y.get('interest_expense'))}|"
              + " ".join(f"{k}={'-' if a is None else a}/{'-' if b is None else b}" for k, a, b in vals if a is not None or b is not None))
        print(f"YEARS|{r['ticker']}|" + " ".join(f"{str(x['period_end'].date())}={mn(x['total_debt'])}/{mn(x['long_term_debt'])}" for _, x in year.sort_values("period_end").tail(6).iterrows()))
        two = [x for _, x in year.sort_values("period_end").tail(2).iterrows()][::-1]
        print(f"ALL|{r['ticker']}|{ccy}|" + " ".join(f"{k}=" + "/".join("-" if pd.isna(x[k]) else f"{x[k] / (1 if k.startswith('eps') else 1e6):.4g}" for x in two) for k in F.FIELDS))
        print(f"FLOW|{r['ticker']}|" + of_year(taxos, d1, ccy))
        if not y["total_debt"] >= 10 * (y["interest_expense"] if y["interest_expense"] > 0 else 0):
            big = [(k, at(taxos, k, d1, ccy)) for k in sorted({k for tx in taxos.values() for k in tx})]
            print(f"BIG|{r['ticker']}|{mn(y['total_assets'])}|" + " ".join(f"{k}={v}" for k, v in big if v is not None and abs(v) > 0.02 * y["total_assets"] / 1e6 and "FairValue" not in k))
        n += 1
    print("companies:", n)
    return 0


if __name__ == "__main__":
    sys.exit(main())
