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


def test_the_statements_use_it_and_notes_add_no_years():
    fact = lambda v, end="2025-12-31", **k: {"end": end, "val": v * 1e6, "form": "10-K", "filed": "2026-02-20", **k}      # noqa: E731
    year = {"start": "2025-01-01"}
    one = lambda *f: {"units": {"USD": list(f)}}                                                                          # noqa: E731
    gaap = {"Revenues": one(fact(21193, **year)), "NetIncomeLoss": one(fact(3480, **year)), "InterestExpense": one(fact(1531, **year)), "Assets": one(fact(80116)),
            "StockholdersEquity": one(fact(25792)), "DebtCurrent": one(fact(1239)), CAP: one(fact(27758), fact(2000, "2026-01-15")), CAP + "Current": one(fact(1239))}
    df = F.sec_fundamentals({"facts": {"us-gaap": gaap}})
    assert len(df) == 1 and df["total_debt"].iloc[0] == 28997e6 and df["long_term_debt"].iloc[0] == 27758e6
