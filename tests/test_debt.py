"""A company's debt, put together from the names it reports it under (engine/data/fundamentals.py, us_debt). The amounts are those of the companies' own
annual reports for 2025 (SEC, in millions)."""
import numpy as np
import pytest

from engine.data import fundamentals as F

LTD, CAP, INCL = "LongTermDebt", "LongTermDebtAndCapitalLeaseObligations", "LongTermDebtAndCapitalLeaseObligationsIncludingCurrentMaturities"
CASES = {
    # Fiserv: with the best-known names only, 1,239 of 28,997 were found (December 2026)
    "FISV": ({"DebtCurrent": 1239, CAP: 27758, CAP + "Current": 1239, "DebtAndCapitalLeaseObligations": 28997}, 28997),
    "CMCSA": ({"DebtCurrent": 5958, CAP: 92979, "DebtAndCapitalLeaseObligations": 98900}, 98937),
    "CVS": ({"CommercialPaper": 0, "ShortTermBorrowings": 0, CAP: 60502, CAP + "Current": 4068, "DebtAndCapitalLeaseObligations": 64570}, 64570),
    "short-term notes beside it (Walmart, Honeywell)": ({CAP: 27137, CAP + "Current": 1541, "ShortTermBorrowings": 5893, LTD: 28678, "DebtLongtermAndShorttermCombinedAmount": 28687}, 34571),
    "refinanced for longer (Chevron)": ({"CommercialPaper": 4642, "DebtCurrent": 10918, CAP: 39781, INCL: 39781, "LongTermDebtCurrent": 2345, "ShortTermBorrowings": 977}, 40758),
    "the part due within a year not counted twice (Boeing)": ({LTD: 54098, "LongTermDebtNoncurrent": 45890, "DebtCurrent": 8208}, 54098),
    "long-term debt without the part due (Tesla)": ({LTD: 6584, "DebtCurrent": 1569, "DebtInstrumentCarryingAmount": 8177}, 8153),
    "long-term debt with the part due (JD.com)": ({LTD: 41675, "LongTermDebtCurrent": 3197, "SeniorLongTermNotes": 20798, "SeniorNotesCurrent": 3511, "ShortTermBorrowings": 8014, "DebtInstrumentCarryingAmount": 49689}, 49689),
    "one amount under two names (Cenovus)": ({"LongtermBorrowings": 11032, "CurrentBorrowingsAndCurrentPortionOfNoncurrentBorrowings": 11032, "Borrowings": 11000}, 11032),
    "two equal halves (Old Dominion)": ({CAP: 20, "LongTermDebtNoncurrent": 20, "LongTermDebtCurrent": 20, "DebtAndCapitalLeaseObligations": 40}, 40),
    "bonds on their own line (TSMC)": ({"LongtermBorrowings": 31824, "NoncurrentPortionOfNoncurrentBondsIssued": 926604, "CurrentPortionOfLongtermBorrowings": 59858}, 1018286),
    "a stray small amount under a big name (Marriott)": ({LTD: 23, CAP: 14995, CAP + "Current": 1209, "DebtAndCapitalLeaseObligations": 16204}, 16204),
    "the parts incomplete (Rocket Lab)": ({LTD: 152, "LongTermDebtNoncurrent": 2, "LongTermDebtCurrent": 0}, 152),
    "only single kinds (Equinix)": ({"SeniorLongTermNotes": 16910, "LongTermLoansPayable": 686, "LongTermNotesAndLoans": 686, "LongTermDebtCurrent": 1299}, 18895),
    "convertible notes only (Datadog)": ({"ConvertibleLongTermNotesPayable": 983, "ConvertibleNotesPayableCurrent": 0}, 983),
    "kinds without a term (Digital Realty)": ({"LineOfCredit": 899, "SecuredDebt": 869, "SeniorNotes": 16194, "UnsecuredDebt": 440}, 18402),
    "a zero beside single kinds (TC Energy)": ({"LongTermDebtNoncurrent": 0, "OtherLongTermDebtNoncurrent": 45247, "LongTermDebtCurrent": 1545, "OtherShortTermBorrowings": 1200}, 47992),
    "no debt": ({LTD: 0}, 0),
}


@pytest.mark.parametrize("name", CASES)
def test_debt_is_put_together_from_all_its_names(name):
    t, want = CASES[name]
    got, long = F.us_debt(t, 0.04 * want, 3 * want)
    assert got == pytest.approx(want, abs=1) and long <= got + 1


def test_a_part_is_never_shown_as_the_whole_debt():
    due = {"DebtCurrent": 1239.0}
    assert all(np.isnan(F.us_debt(due, 1531, 80000)))                       # 1,531 of interest on 1,239 of debt: most of it is missing
    assert np.isnan(F.us_debt(due)[0])                                       # and without the interest nobody can tell
    assert F.us_debt({"ShortTermBorrowings": 200.0}, 7, 4184)[0] == 200      # Teradyne: a small loan, and interest that fits
    assert np.isnan(F.us_debt({"DebtCurrent": 15102.0, "SecuredDebt": 5503.0}, 2849, 105000)[0])
    assert np.isnan(F.us_debt({}, 100, 1000)[0])


def test_depreciation_and_amortization():
    D, A, DA = "Depreciation", "AmortizationOfIntangibleAssets", "DepreciationDepletionAndAmortization"
    assert F.us_da({D: 669, A: 7948}) == 8617                                # Broadcom 2026: 669 alone was counted
    assert F.us_da({D: 8700, A: 4900, DA: 13423}) == 13423                   # Apple: its own sum
    assert F.us_da({D: 23, DA: 23, A: 169}) == 192                           # MSCI: the depreciation under both names
    assert F.us_da({DA: 700, A: 916}) == 1616                                # Cisco
    assert F.us_da({"DepreciationAndAmortization": 1403, A: 105}) == 1403    # Visa
    assert F.us_da({"AdjustmentsForDepreciationExpense": 771, "AdjustmentsForAmortisationExpense": 152}) == 923        # Coca-Cola Europacific
    assert F.us_da({F.DA["more"][0]: 13847}) == 13847 and F.us_da({D: 5}) == 5
    assert np.isnan(F.us_da({A: 31})) and np.isnan(F.us_da({}))              # amortization alone is not the whole


def test_sales_of_foreign_companies():
    f = lambda v, **k: {"units": {"EUR": [{"start": "2025-01-01", "end": "2025-12-31", "val": v, "form": "20-F", "filed": "2026-03-01", **k}]}}         # noqa: E731
    sales = lambda g: F.sec_fundamentals({"facts": {"ifrs-full": {"ProfitLossAttributableToOwnersOfParent": f(651), **g}}}).iloc[0]["revenue"]         # noqa: E731
    assert sales({"RevenueFromContractsWithCustomers": f(19889), "RevenueFromSaleOfGoods": f(15000)}) == 19889         # Nokia 2025
    assert sales({"RevenueFromSaleOfGoods": f(43626)}) == 43626              # Sanofi 2025
    assert sales({"Revenue": f(50000), "RevenueFromContractsWithCustomers": f(49000), "RevenueFromSaleOfGoods": f(43626)}) == 50000        # its own total first
    assert np.isnan(sales({"RevenueFromContractsWithCustomers": f(11110), "InterestExpense": f(21688)}))         # Barclays: only the fees of a bank


def test_equity_with_outside_owners():
    f = lambda v, **k: {"units": {"USD": [{"end": "2025-12-31", "val": v, "form": "10-K", "filed": "2026-02-20", **k}]}}         # noqa: E731
    g = {"Revenues": f(138000, start="2025-01-01"), "Assets": f(404258), "StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest": f(105741), "MinorityInterest": f(1281)}
    d = F.sec_fundamentals({"facts": {"us-gaap": g}}).iloc[0]
    assert d["equity"] == 104460 and d["total_liabilities"] == 404258 - 104460          # Verizon 2025
    d = F.sec_fundamentals({"facts": {"us-gaap": {**g, "StockholdersEquity": f(104400)}}}).iloc[0]
    assert d["equity"] == 104400                                             # the company's own figure comes first


def test_the_statements_use_it_and_notes_add_no_years():
    fact = lambda v, end="2025-12-31", **k: {"end": end, "val": v * 1e6, "form": "10-K", "filed": "2026-02-20", **k}      # noqa: E731
    year = {"start": "2025-01-01"}
    one = lambda *f: {"units": {"USD": list(f)}}                                                                          # noqa: E731
    gaap = {"Revenues": one(fact(21193, **year)), "NetIncomeLoss": one(fact(3480, **year)), "InterestExpense": one(fact(1531, **year)), "Assets": one(fact(80116)),
            "StockholdersEquity": one(fact(25792)), "DebtCurrent": one(fact(1239)), CAP: one(fact(27758), fact(2000, "2026-01-15")), CAP + "Current": one(fact(1239))}
    df = F.sec_fundamentals({"facts": {"us-gaap": gaap}})
    assert len(df) == 1 and df["total_debt"].iloc[0] == 28997e6 and df["long_term_debt"].iloc[0] == 27758e6
    # the long-term debt at the year's end stands only in the next quarterly report
    gaap[CAP] = one({**fact(265), "form": "10-Q", "filed": "2026-05-01"})
    del gaap[CAP + "Current"]
    gaap["Assets"]["units"]["USD"].append({**fact(80116), "form": "10-Q", "filed": "2026-05-01"})       # the quarterly report repeats the year's end
    df = F.sec_fundamentals({"facts": {"us-gaap": gaap}})
    assert df[df["ptype"] == "FY"]["total_debt"].tolist() == [(265 + 1239) * 1e6]
