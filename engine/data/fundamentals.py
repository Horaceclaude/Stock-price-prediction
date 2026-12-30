"""Standardized fundamentals with point-in-time availability dates.

Sources, in order of preference:
  US: SEC EDGAR XBRL company facts (official; exact filing dates)  -> Yahoo fundamentals (fallback)
  HK: Yahoo fundamentals (structured)  + HKEX results announcements (exact release dates, older years
      parsed from the PDFs, accepted only where they agree with Yahoo within 3% on overlapping years)

Every row is one fiscal period with `available` = the first date the numbers were public.
"""
from __future__ import annotations

import logging
from datetime import timedelta

import numpy as np
import pandas as pd

from .http import Http, SecNotConfigured

log = logging.getLogger(__name__)

FIELDS = ["revenue", "cogs", "gross_profit", "sga", "operating_income", "interest_expense", "pretax_income",
          "income_tax", "net_income", "eps_diluted", "eps_basic", "da", "cfo", "capex", "dividends_paid", "buybacks",
          "total_assets", "current_assets", "current_liabilities", "total_liabilities", "equity", "retained_earnings",
          "cash", "receivables", "ppe", "total_debt", "shares_outstanding", "long_term_debt"]
FLOW_FIELDS = {"revenue", "cogs", "gross_profit", "sga", "operating_income", "interest_expense", "pretax_income",
               "income_tax", "net_income", "eps_diluted", "eps_basic", "da", "cfo", "capex", "dividends_paid", "buybacks"}

# ------------------------------------------------------------------ Yahoo
YAHOO_TYPES = {
    "TotalRevenue": "revenue", "CostOfRevenue": "cogs", "GrossProfit": "gross_profit",
    "SellingGeneralAndAdministration": "sga", "OperatingIncome": "operating_income", "InterestExpense": "interest_expense",
    "PretaxIncome": "pretax_income", "TaxProvision": "income_tax", "NetIncomeCommonStockholders": "net_income",
    "DilutedEPS": "eps_diluted", "BasicEPS": "eps_basic", "ReconciledDepreciation": "da",
    "OperatingCashFlow": "cfo", "CapitalExpenditure": "capex", "CashDividendsPaid": "dividends_paid",
    "RepurchaseOfCapitalStock": "buybacks", "TotalAssets": "total_assets", "CurrentAssets": "current_assets",
    "CurrentLiabilities": "current_liabilities", "TotalLiabilitiesNetMinorityInterest": "total_liabilities",
    "StockholdersEquity": "equity", "RetainedEarnings": "retained_earnings", "CashAndCashEquivalents": "cash",
    "AccountsReceivable": "receivables", "NetPPE": "ppe", "TotalDebt": "total_debt",
    "OrdinarySharesNumber": "shares_outstanding", "EBIT": "_ebit", "ShareIssued": "_shares_issued",
    "LongTermDebt": "long_term_debt",
    "OperatingRevenue": "_op_revenue",
    "CommonStockEquity": "_common_equity",
}
_DIAG: dict[str, int] = {}             # symbols logged as missing revenue, per market
POSITIVE_OUTFLOWS = {"capex", "dividends_paid", "buybacks", "interest_expense"}


def yahoo_fundamentals(http: Http, symbol: str, market: str) -> pd.DataFrame:
    """Annual + interim statements from Yahoo's fundamentals-timeseries endpoint (no key, no token)."""
    frames = []
    for prefix, ptype in [("annual", "FY"), ("quarterly", "I")]:
        types = ",".join(prefix + t for t in YAHOO_TYPES)
        url = f"https://query2.finance.yahoo.com/ws/fundamentals-timeseries/v1/finance/timeseries/{symbol}"
        params = {"type": types, "period1": "946684800", "period2": "4102444800"}  # fixed end date: stable cache key
        j = http.get_json(url, params, max_age=6 * 86400)
        rows = {}
        results = ((j or {}).get("timeseries", {}) or {}).get("result", []) or []
        got = {(res.get("meta", {}).get("type") or [""])[0] for res in results if res.get((res.get("meta", {}).get("type") or [""])[0])}
        if not got:
            # an answer with no figures at all (Yahoo has sent these for Hong Kong symbols): count it, and don't let the
            # cache serve it for the next 6 days
            _DIAG[f"{market}_{prefix}_empty"] = _DIAG.get(f"{market}_{prefix}_empty", 0) + 1
            http.forget(url, params)
        if prefix == "annual" and results and prefix + "TotalRevenue" not in got and _DIAG.get(market, 0) < 3:
            _DIAG[market] = _DIAG.get(market, 0) + 1
            log.info("Yahoo %s (%s): no annual total revenue; %d of %d types returned: %s", symbol, market, len(got),
                     len(YAHOO_TYPES), ",".join(sorted(t[len(prefix):] for t in got))[:400])
        for res in results:
            t = res.get("meta", {}).get("type", [""])[0]
            field = YAHOO_TYPES.get(t[len(prefix):])
            if not field:
                continue
            for v in res.get(t) or []:
                if not v or "reportedValue" not in v:
                    continue
                key = (v["asOfDate"], v.get("periodType", ""))
                r = rows.setdefault(key, {"period_end": v["asOfDate"], "months": v.get("periodType", ""),
                                          "currency": v.get("currencyCode")})
                r[field] = float(v["reportedValue"]["raw"])
        for r in rows.values():
            r["ptype"] = ptype
            frames.append(r)
    if not frames:
        return pd.DataFrame()
    df = pd.DataFrame(frames)
    df["period_end"] = pd.to_datetime(df["period_end"])
    for f in FIELDS:
        if f not in df:
            df[f] = np.nan
    df["operating_income"] = df["operating_income"].fillna(df.get("_ebit"))
    # revenue fallbacks: Yahoo's "operating revenue", then gross profit + cost of sales
    if "_op_revenue" in df:
        df["revenue"] = df["revenue"].fillna(df["_op_revenue"])
    df["revenue"] = df["revenue"].fillna(df["gross_profit"] + df["cogs"].abs())
    df["shares_outstanding"] = df["shares_outstanding"].fillna(df.get("_shares_issued"))
    # book value belongs to ordinary shareholders only: preference shares and perpetual bonds (large at many Chinese
    # banks, counted in total equity) are left out when Yahoo reports common equity
    if "_common_equity" in df:
        ce = df["_common_equity"].where((df["_common_equity"] > 0)
                                        & (df["equity"].isna() | (df["_common_equity"] <= df["equity"] * 1.0001)))
        df["equity"] = ce.fillna(df["equity"])
    for f in POSITIVE_OUTFLOWS:
        df[f] = df[f].abs()
    # conservative availability lags (HK listing rules: annual results within 3 months, interim within 2;
    # US large filers: 10-K within 60-90 days, 10-Q within 40-45 days)
    lag = {("HK", "FY"): 90, ("HK", "I"): 60, ("US", "FY"): 90, ("US", "I"): 45}
    df["available"] = df.apply(lambda r: r["period_end"] + timedelta(days=lag[(market, r["ptype"])]), axis=1)
    df["source"] = "Yahoo Finance"
    return df[["period_end", "ptype", "months", "available", "currency", "source"] + FIELDS].sort_values("period_end")


# ------------------------------------------------------------------ SEC
SEC_CONCEPTS = {
    "revenue": ["Revenues", "RevenueFromContractWithCustomerExcludingAssessedTax", "SalesRevenueNet",
                "RevenueFromContractWithCustomerIncludingAssessedTax", "RevenuesNetOfInterestExpense", "Revenue",
                # industry-specific totals (utilities, real estate, goods/services sellers, hospitals)
                "RegulatedAndUnregulatedOperatingRevenue", "ElectricUtilityRevenue", "SalesRevenueGoodsNet",
                "SalesRevenueServicesNet", "RealEstateRevenueNet", "OperatingLeasesIncomeStatementLeaseRevenue",
                "HealthCareOrganizationRevenue"],
    # foreign companies without the total "Revenue": customers' contracts (Nokia, Suncor), then goods sold (Novartis, Sanofi)
    "_sales": ["RevenueFromContractsWithCustomers", "RevenueFromSaleOfGoods"],
    "cogs": ["CostOfRevenue", "CostOfGoodsAndServicesSold", "CostOfGoodsSold", "CostOfSales"],
    "gross_profit": ["GrossProfit"],
    "sga": ["SellingGeneralAndAdministrativeExpense"],
    "operating_income": ["OperatingIncomeLoss", "ProfitLossFromOperatingActivities"],
    "interest_expense": ["InterestExpense", "InterestExpenseNonoperating", "InterestExpenseDebt", "FinanceCosts"],
    "pretax_income": ["IncomeLossFromContinuingOperationsBeforeIncomeTaxesExtraordinaryItemsNoncontrollingInterest",
                      "IncomeLossFromContinuingOperationsBeforeIncomeTaxesMinorityInterestAndIncomeLossFromEquityMethodInvestments",
                      "ProfitLossBeforeTax"],
    "income_tax": ["IncomeTaxExpenseBenefit", "IncomeTaxExpenseContinuingOperations"],
    "net_income": ["NetIncomeLoss", "NetIncomeLossAvailableToCommonStockholdersBasic", "ProfitLossAttributableToOwnersOfParent",
                   "ProfitLossAttributableToOrdinaryEquityHoldersOfParentEntity"],
    # many filers (Mastercard since 2014, Illinois Tool Works, Broadcom from FY2025, Canadian IFRS filers) tag only the
    # consolidated profit; minus the minority holders' share it is the shareholders' net income
    "_profit_loss": ["ProfitLoss"],
    "_nci": ["NetIncomeLossAttributableToNoncontrollingInterest", "ProfitLossAttributableToNoncontrollingInterests"],
    # share counts when the cover-page figure is missing (Mastercard reports it per share class, which is not kept)
    "_shares_bs": ["CommonStockSharesOutstanding", "NumberOfSharesOutstanding"],
    "_preferred": ["PreferredStockValue", "PreferredStockValueOutstanding", "PreferredStockIncludingAdditionalPaidInCapital"],
    "_shares_wavg": ["WeightedAverageNumberOfDilutedSharesOutstanding", "WeightedAverageNumberOfSharesOutstandingBasic"],
    "eps_diluted": ["EarningsPerShareDiluted", "DilutedEarningsLossPerShare"],
    "eps_basic": ["EarningsPerShareBasic", "BasicEarningsLossPerShare"],
    "cfo": ["NetCashProvidedByUsedInOperatingActivities", "NetCashProvidedByUsedInOperatingActivitiesContinuingOperations",
            "CashFlowsFromUsedInOperatingActivities"],
    "capex": ["PaymentsToAcquirePropertyPlantAndEquipment", "PaymentsToAcquireProductiveAssets",
              "PurchaseOfPropertyPlantAndEquipmentClassifiedAsInvestingActivities", "PaymentsToAcquireOilAndGasPropertyAndEquipment",
              "PaymentsToAcquireOtherPropertyPlantAndEquipment", "PaymentsToAcquireOtherProductiveAssets", "PaymentsForCapitalImprovements"],
    "dividends_paid": ["PaymentsOfDividends", "PaymentsOfDividendsCommonStock", "DividendsPaidClassifiedAsFinancingActivities"],
    "buybacks": ["PaymentsForRepurchaseOfCommonStock"],
    "total_assets": ["Assets"],
    "current_assets": ["AssetsCurrent", "CurrentAssets"],
    "current_liabilities": ["LiabilitiesCurrent", "CurrentLiabilities"],
    "total_liabilities": ["Liabilities"],
    "equity": ["StockholdersEquity", "EquityAttributableToOwnersOfParent"],
    # many report equity only together with the outside owners of their subsidiaries (Johnson & Johnson, Verizon): their part is taken off
    "_equity_all": ["StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest", "Equity"],
    "_minority": ["MinorityInterest", "NoncontrollingInterests"],
    "retained_earnings": ["RetainedEarningsAccumulatedDeficit", "RetainedEarnings"],
    "cash": ["CashAndCashEquivalentsAtCarryingValue", "CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents",
             "CashAndCashEquivalents"],
    "receivables": ["AccountsReceivableNetCurrent", "TradeAndOtherCurrentReceivables"],
    "ppe": ["PropertyPlantAndEquipmentNet", "PropertyPlantAndEquipment"],
}

# Debt. Companies report it under many names: Fiserv's long-term debt is "long-term debt and capital lease obligations", and with only the
# best-known names 1.2 of its 29.0 billion were found. So every name is read, and us_debt() puts them together. The first of each list counts
# where the names of a list mean the same thing in different words and only one of them can be the right one; otherwise the largest.
DEBT = {
    "long": ["LongTermDebtNoncurrent", "LongTermDebtAndCapitalLeaseObligations", "LongtermBorrowings"],              # due after a year
    "due": ["LongTermDebtCurrent", "LongTermDebtAndCapitalLeaseObligationsCurrent", "CurrentPortionOfLongtermBorrowings"],   # the part of it due within a year
    "due2": ["ConvertibleDebtCurrent", "ConvertibleNotesPayableCurrent", "SeniorNotesCurrent", "NotesPayableCurrent"],
    "short": ["ShortTermBorrowings", "ShorttermBorrowings", "CommercialPaper", "OtherShortTermBorrowings"],          # borrowed for less than a year
    "current": ["DebtCurrent", "CurrentBorrowingsAndCurrentPortionOfNoncurrentBorrowings"],                          # due + short
    "whole": ["LongTermDebt", "LongTermDebtAndCapitalLeaseObligationsIncludingCurrentMaturities"],                   # long + due
    "all": ["DebtLongtermAndShorttermCombinedAmount", "DebtAndCapitalLeaseObligations", "Borrowings"],               # everything
    # single kinds of long-term debt, added up when none of the names above is there
    "kinds": ["SeniorLongTermNotes", "LongTermNotesPayable", "LongTermLoansPayable", "OtherLongTermDebtNoncurrent", "UnsecuredLongTermDebt",
              "SecuredLongTermDebt", "LongTermLineOfCredit", "ConvertibleDebtNoncurrent", "ConvertibleLongTermNotesPayable",
              "NoncurrentPortionOfNoncurrentBondsIssued", "NoncurrentPortionOfNoncurrentLoansReceived"],
    # the same without a word on when they are due
    "kinds2": ["SeniorNotes", "NotesPayable", "LoansPayable", "UnsecuredDebt", "SecuredDebt", "LineOfCredit", "ConvertibleNotesPayable", "OtherNotesPayable",
               "SubordinatedDebt"],
    "group": ["LongTermNotesAndLoans"],                                                                              # all notes and loans together
    "listed": ["DebtInstrumentCarryingAmount"],                                                                      # the notes' own table; only to choose
}
# Depreciation and amortization: one amount, or two that belong together (Broadcom: 0.7 billion of depreciation and 7.9 of amortization)
DA = {
    "both": ["DepreciationDepletionAndAmortization", "DepreciationAndAmortization", "DepreciationAmortizationAndAccretionNet", "DepreciationAndAmortisationExpense",
             "AdjustmentsForDepreciationAndAmortisationExpense"],
    "wear": ["Depreciation", "DepreciationExpense", "AdjustmentsForDepreciationExpense", "DepreciationPropertyPlantAndEquipment"],
    "rights": ["AmortizationOfIntangibleAssets", "AdjustmentsForAmortisationExpense"],
    # with write-downs in it: only when there is nothing else
    "more": ["AdjustmentsForDepreciationAndAmortisationExpenseAndImpairmentLossReversalOfImpairmentLossRecognisedInProfitOrLoss",
             "DepreciationAmortisationAndImpairmentLossReversalOfImpairmentLossRecognisedInProfitOrLoss"],
}
SEC_CONCEPTS.update({f"_debt:{n}": [n] for names in DEBT.values() for n in names})
SEC_CONCEPTS.update({f"_da:{n}": [n] for names in DA.values() for n in names})


def us_da(t: dict) -> float:
    """depreciation and amortization of one year from the names a company reports them under. NaN: not known"""
    top = lambda k: max((abs(t[n]) for n in DA[k] if n in t), default=None)  # noqa: E731
    both, wear, rights = top("both"), top("wear"), top("rights")
    if both is not None and rights is not None and both < rights:            # smaller than the amortization alone: it is the depreciation (Cisco)
        both, wear = None, max(both, wear or 0)
    if wear is None:
        return next((x for x in (both, top("more")) if x is not None), np.nan)
    s = wear + (rights or 0)
    return s if both is None or s > 1.1 * both else both                     # the same with other rounding: the company's own sum


def us_debt(t: dict, interest: float = np.nan, assets: float = np.nan) -> tuple[float, float]:
    """(all debt, long-term debt) of one balance sheet from the names a company reports its debt under (t: name -> amount). NaN: not known,
    also when only the part due within a year is there and the interest paid says that there must be more."""
    of = lambda k: [t[n] for n in DEBT[k] if n in t]                         # noqa: E731
    top, first = (lambda k: max(of(k), default=None)), (lambda k: (of(k) or [None])[0])
    long, due, short, cur, whole, every, listed = top("long"), top("due"), first("short"), top("current"), top("whole"), top("all"), first("listed")
    due = first("due2") if due is None else due
    bonds = t.get("NoncurrentPortionOfNoncurrentBondsIssued", 0)
    if long and bonds > long:                                                # bonds on a line of their own beside the bank loans (TSMC)
        long += bonds
    if long and due and t.get("LongTermDebtAndCapitalLeaseObligationsIncludingCurrentMaturities") == long:
        due = 0.0                                                            # refinanced for longer: nothing of it is due within the year (Chevron)
    parts = None if due is None and short is None else (due or 0) + (0 if short == due else short or 0)     # one amount under two names counts once
    if cur is None or (due is not None and short is not None and 0 < parts < cur):
        cur = parts
    elif due is not None and cur < due:
        cur = due
    twice = short if short is not None and short == due else (due or 0) if short is not None and short == t.get("DebtCurrent") else 0
    whole_all = None if whole is None else whole + (short or 0) - twice      # "short" can already hold the part of the long debt due within a year
    if whole is not None and long is None and cur and listed:                # does "long-term debt" include the part due within a year? the notes' table says it
        whole_all = min((whole_all, whole + cur), key=lambda x: abs(x - listed))
    total = max([x for x in (whole_all, every) if x is not None], default=None)
    if long is not None:
        s = long + (cur or 0)
        if cur and cur == long and (total is None or total < 1.5 * long):    # one amount under both names (Cenovus)
            s = long
        if total is not None and (cur is None or total > 3 * s):             # the parts are incomplete (Rocket Lab's convertible notes)
            s = max(s, total)
        if long or total is not None or not any(of("kinds")):              # a zero beside a kind of long-term debt is no answer (TC Energy)
            return s, long
    elif total is not None:
        return max(total, cur or 0), whole if whole is not None else np.nan
    # what is left is only a part of the debt when the interest paid is more than 8% of it (Deere)
    too_little = lambda x: np.isfinite(interest) and interest > 0.08 * x + 0.001 * (assets if np.isfinite(assets) else 0)        # noqa: E731
    for k in ("kinds", "kinds2"):
        some = [x for x in (first("group") if k == "kinds" else None, sum(set(of(k))) if of(k) else None) if x is not None]
        if some and not too_little(max(some) + (cur or 0)):
            return max(some) + (cur or 0), max(some)
    return (np.nan if cur is None or not np.isfinite(interest) or too_little(cur) else cur), np.nan
ANNUAL_FORMS = {"10-K", "10-K/A", "20-F", "20-F/A", "40-F", "40-F/A", "10-KT"}
QUARTER_FORMS = {"10-Q", "10-Q/A"}


# Companies that re-registered with the SEC under a new number keep their annual history under the old one
# (Exxon Mobil's 2026 holding-company reorganization: only quarterly reports exist under the new number so far).
PREDECESSOR_CIK = {2115436: 34088}


def sec_companyfacts(http: Http, cik: int) -> dict | None:
    try:
        facts = http.get_json(f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik:010d}.json", max_age=5 * 86400)
        old = PREDECESSOR_CIK.get(cik)
        if old:
            prev = http.get_json(f"https://data.sec.gov/api/xbrl/companyfacts/CIK{old:010d}.json", max_age=5 * 86400)
            facts = _merge_facts(prev, facts)
        return facts
    except SecNotConfigured:
        return None


def _merge_facts(old: dict | None, new: dict | None) -> dict | None:
    """The new registration's facts plus the predecessor's: every fact is kept (sec_fundamentals picks per period)."""
    if not old:
        return new
    if not new:
        return old
    out = {"facts": {}}
    for src in (old, new):
        for tx, concepts in (src.get("facts") or {}).items():
            dst = out["facts"].setdefault(tx, {})
            for name, c in concepts.items():
                d = dst.setdefault(name, {"units": {}})
                for unit, rows in (c.get("units") or {}).items():
                    d["units"].setdefault(unit, []).extend(rows)
    return out


def _unit_facts(concept: dict, per_share: bool, shares: bool = False, currency: str | None = None):
    """The facts of one concept in one unit. With `currency` (the company's latest reporting currency) only that
    currency is used, so a company that switched currency (Diageo: pounds until 2023, dollars since) never mixes
    the two in one table."""
    units = concept.get("units", {})
    if shares:
        keys = [k for k in units if k == "shares"]
    elif per_share:
        keys = [k for k in units if "/shares" in k]
    else:
        keys = [k for k in units if "/" not in k and k != "shares" and k != "pure"]
    if currency and not shares:
        keys = [k for k in keys if k.split("/")[0] == currency]
    if not keys:
        return None, []
    key = max(keys, key=lambda k: len(units[k]))
    return key.split("/")[0], units[key]


def _reporting_currency(taxos: dict) -> str | None:
    """The currency of the company's most recent annual sales or profit figures (ties: the one with more facts)."""
    best = None
    for field in ("revenue", "net_income", "_profit_loss", "total_assets"):
        for cname in SEC_CONCEPTS.get(field, []):
            for tx in taxos.values():
                for unit, facts in ((tx.get(cname) or {}).get("units") or {}).items():
                    if "/" in unit or unit in ("shares", "pure"):
                        continue
                    ends = [f.get("end", "") for f in facts if f.get("form") in ANNUAL_FORMS]
                    if ends:
                        cand = (max(ends), len(facts), unit)
                        best = cand if best is None or cand > best else best
    return best[2] if best else None


def sec_fundamentals(facts: dict) -> pd.DataFrame:
    """Annual (10-K/20-F) and quarterly (10-Q) values as first reported, with their filing dates."""
    if not facts:
        return pd.DataFrame()
    # both taxonomies: a company can move from US GAAP to IFRS (Agnico Eagle, Banco de Chile) and use the same tag
    # name in both, the old one ending years ago; each version is a candidate, chosen period by period below
    taxos = {k: v for k, v in facts.get("facts", {}).items() if k in ("us-gaap", "ifrs-full")}
    main_ccy = _reporting_currency(taxos)
    rows: dict = {}
    currency = None
    for field, concepts in SEC_CONCEPTS.items():                             # the names of debt and depreciation come last and add no periods of their own
        # Concepts are tried in priority order and the best one is chosen PERIOD BY PERIOD: companies switch
        # tags over time (e.g. "SalesRevenueNet" until 2017, "RevenueFromContractWithCustomer..." from 2018),
        # so stopping at the first tag with any data would leave recent years empty.
        cands = [(pri, tx[cname]) for pri, cname in enumerate(concepts) for tx in taxos.values() if cname in tx]
        for pri, c in cands:
            ccy, facts_list = _unit_facts(c, per_share=field.startswith("eps"), shares=field.startswith("_shares"),
                                          currency=main_ccy)
            if not facts_list:
                continue
            if not field.startswith("eps") and not field.startswith("_shares") and ccy:
                currency = currency or ccy
            for f in facts_list:
                form = f.get("form", "")
                end = f.get("end")
                if not end:
                    continue
                if "start" in f:  # flow: keep ~annual and ~quarterly durations
                    days = (pd.Timestamp(end) - pd.Timestamp(f["start"])).days
                    if form in ANNUAL_FORMS and 350 <= days <= 380:
                        ptype = "FY"
                    elif form in QUARTER_FORMS and 80 <= days <= 100:
                        ptype = "Q"
                    else:
                        continue
                else:
                    ptype = "FY" if form in ANNUAL_FORMS else ("Q" if form in QUARTER_FORMS else None)
                    if ptype is None:
                        continue
                key = (end, ptype)
                if field.startswith(("_debt:", "_da:")):
                    if ptype == "Q" and "start" not in f and (end, "FY") in rows:
                        key = (end, "FY")                                    # the year's end as the next quarterly report shows it (GE Vernova)
                    if key not in rows:
                        continue
                r = rows.setdefault(key, {"period_end": end, "ptype": ptype, "available": f["filed"]})
                have = r.get(field + "__pri")
                if have is not None and have < pri:
                    continue  # a higher-priority tag already gives this period
                prev = r.get(field + "__filed") if have == pri else None
                if prev is None or f["filed"] < prev:  # first-reported value = point-in-time
                    r[field] = float(f["val"])
                    r[field + "__filed"] = f["filed"]
                    r[field + "__pri"] = pri
                    r["available"] = min(r["available"], f["filed"])
    if not rows:
        return pd.DataFrame()
    df = pd.DataFrame(rows.values())
    df = df[[c for c in df.columns if not (c.endswith("__filed") or c.endswith("__pri"))]]
    for f in FIELDS + ["_sales", "_equity_all", "_minority", "_profit_loss", "_nci", "_shares_bs", "_shares_wavg", "_preferred"]:
        if f not in df:
            df[f] = np.nan
    df["net_income"] = df["net_income"].fillna(df["_profit_loss"] - df["_nci"].fillna(0))
    # last resort (Deutsche Bank tags no profit line for recent years): profit before tax minus tax and minorities
    df["net_income"] = df["net_income"].fillna(df["pretax_income"] - df["income_tax"] - df["_nci"].fillna(0))
    df["da"] = [us_da({c[4:]: r[c] for c in df if c.startswith("_da:") and np.isfinite(r[c])}) for _, r in df.iterrows()]
    # not for banks, whose customer contracts are only their fees (Barclays: 11 billion beside 22 of interest)
    df["revenue"] = df["revenue"].fillna(df["_sales"].where(~(df["interest_expense"] > df["_sales"] / 2)))
    df["equity"] = df["equity"].fillna(df["_equity_all"] - df["_minority"].fillna(0.0))
    names = [c for c in df if c.startswith("_debt:")]
    debt = [us_debt({c[6:]: r[c] for c in names if np.isfinite(r[c])}, r["interest_expense"], r["total_assets"]) for _, r in df.iterrows()]
    df["total_debt"], df["long_term_debt"] = [x[0] for x in debt], [x[1] for x in debt]      # Piotroski's leverage test and Beneish's LVGI use long-term debt only
    df["period_end"] = pd.to_datetime(df["period_end"], errors="coerce")
    df["available"] = pd.to_datetime(df["available"], errors="coerce")
    # drop mistyped XBRL dates (e.g. year "0025") instead of letting one bad fact break the company
    ok = df["period_end"].between("1990-01-01", pd.Timestamp.today() + pd.Timedelta(days=400))
    df = df[ok & df["available"].notna()].copy()
    # shares outstanding: cover-page figure (dei) closest after period end
    dei = facts.get("facts", {}).get("dei", {}).get("EntityCommonStockSharesOutstanding", {}).get("units", {}).get("shares", [])
    if dei:
        sh = pd.DataFrame(dei)[["end", "val", "filed"]]
        sh["end"] = pd.to_datetime(sh["end"])
        for i, r in df.iterrows():
            cand = sh[(sh["end"] >= r["period_end"]) & (sh["end"] <= r["period_end"] + timedelta(days=120))]
            if len(cand):
                df.at[i, "shares_outstanding"] = float(cand.sort_values("end")["val"].iloc[0])
    # no cover-page figure for the period: the balance-sheet count, then the diluted average count of the period
    df["shares_outstanding"] = df["shares_outstanding"].fillna(df["_shares_bs"]).fillna(df["_shares_wavg"])
    for f in POSITIVE_OUTFLOWS:
        df[f] = df[f].abs()
    df["currency"] = currency or "USD"
    df["months"] = np.where(df["ptype"] == "FY", "12M", "3M")
    df["ptype"] = df["ptype"].replace({"Q": "I"})
    df["source"] = "SEC EDGAR"
    # many filers never tag total liabilities: assets minus shareholders' equity is the same figure
    # (it then includes minority interests, a small difference for most companies)
    df["total_liabilities"] = df["total_liabilities"].fillna(df["total_assets"] - df["equity"])
    df.loc[df["total_liabilities"] <= 0, "total_liabilities"] = np.nan
    # book value belongs to ordinary shareholders only: preferred stock (large at US banks) is left out
    pref = df["_preferred"].where((df["_preferred"] > 0) & (df["_preferred"] < 0.5 * df["equity"]))
    df["equity"] = df["equity"] - pref.fillna(0.0)
    df = df.dropna(subset=["revenue", "net_income", "total_assets"], how="all")
    return df[["period_end", "ptype", "months", "available", "currency", "source"] + FIELDS].sort_values("period_end")


def sec_profile(http: Http, cik: int) -> dict:
    try:
        j = http.get_json(f"https://data.sec.gov/submissions/CIK{cik:010d}.json", max_age=20 * 86400)
    except SecNotConfigured:
        return {}
    if not j:
        return {}
    biz = (j.get("addresses") or {}).get("business") or {}
    return {"sic": j.get("sic"), "sic_description": j.get("sicDescription"), "name": j.get("name"),
            "country": biz.get("stateOrCountryDescription") or biz.get("stateOrCountry"),
            "filings": j.get("filings", {}).get("recent", {})}


def _num(x):
    try:
        x = float(x)
    except (TypeError, ValueError):
        return None
    return x if np.isfinite(x) else None


# ------------------------------------------------------------------ HK interim results
# What a half year adds: its sales and profit lines. Balance-sheet lines are left out on purpose: an interim report's
# comparison column for them is the last year end, not the same half year a year earlier.
INTERIM_FIELDS = ["revenue", "cogs", "gross_profit", "operating_income", "interest_expense", "pretax_income",
                  "income_tax", "net_income", "eps_basic", "eps_diluted"]
INTERIM_SOURCE = "HKEX interim results announcement (parsed)"


def _half_year_plausible(r: dict, fy: pd.DataFrame) -> bool | None:
    """True if the half year's revenue (or, without revenue, its profit) is a believable share of the full year
    nearest to it: 10-150% for revenue (a half year is about half; growth or decline moves it), 5-200% for a profit
    of the same sign. Catches figures read in the wrong unit (thousands vs millions) or from the wrong line.
    None when there is no full year to compare with."""
    if fy is None or not len(fy):
        return None
    pe = pd.Timestamp(r["period_end"])
    near = fy.iloc[(fy["period_end"] - pe).abs().argsort()]
    near = near[(near["period_end"] - pe).abs() <= timedelta(days=400)]
    for _, y in near.iterrows():
        a, b = _num(r.get("revenue")), _num(y.get("revenue"))
        if a is not None and b is not None and b > 0:
            return 0.10 <= a / b <= 1.50
        a, b = _num(r.get("net_income")), _num(y.get("net_income"))
        if a is not None and b is not None and b != 0 and (a > 0) == (b > 0):
            return 0.05 <= a / b <= 2.0
    return None


def merge_hk_interims(fund: pd.DataFrame, rows: list[dict]) -> tuple[pd.DataFrame, dict]:
    """Half-year sales and profit from HKEX interim results announcements, which print the half year and the same
    half year a year earlier. Yahoo's interim series for half-year reporters often holds balance sheets only, so
    year-on-year sales and profit growth were missing. A parsed half year is used only if its currency is the one the
    company reports in, it agrees within 3% with any figure Yahoo already has for that half year, and it is a
    believable share of a full year (_half_year_plausible). Each half year is taken from its own announcement first
    (`which` = "current"); the comparison column of the next year's announcement only fills what is still missing.
    Empty fields of Yahoo's row for that period are filled; a half year Yahoo doesn't have is added."""
    info = {"interims_parsed": 0, "interim_periods_filled": 0, "interim_periods_added": 0, "interims_rejected": 0}
    if not rows:
        return fund, info
    fund = fund.copy() if fund is not None and len(fund) else pd.DataFrame(
        columns=["period_end", "ptype", "months", "available", "currency", "source"] + FIELDS)
    fund["period_end"] = pd.to_datetime(fund["period_end"])
    fy = fund[fund["ptype"] == "FY"]
    fy_ccy = fy["currency"].dropna() if "currency" in fy else pd.Series(dtype=object)
    ccy = fy_ccy.iloc[-1] if len(fy_ccy) else None
    order = sorted(rows, key=lambda x: (x.get("which") != "current", pd.Timestamp(x["period_end"])))
    for r in order:
        info["interims_parsed"] += r.get("which") == "current"
        vals = {k: _num(r.get(k)) for k in INTERIM_FIELDS}
        vals = {k: v for k, v in vals.items() if v is not None}
        if "revenue" not in vals and "net_income" not in vals:
            continue
        pe = pd.Timestamp(r["period_end"])
        if ccy and r.get("currency") and r["currency"] != ccy:
            info["interims_rejected"] += 1
            continue
        at = fund.index[(fund["ptype"] == "I") & ((fund["period_end"] - pe).abs() <= timedelta(days=10))]
        # agreement with what Yahoo already has for this half year (any income line in common)
        common = [(vals[k], _num(fund.at[i, k])) for i in at for k in vals if k in fund and _num(fund.at[i, k]) not in (None, 0)]
        if common and not all(abs(a / b - 1) <= 0.03 for a, b in common):
            info["interims_rejected"] += 1
            continue
        plaus = _half_year_plausible({**vals, "period_end": pe}, fy)
        if plaus is False or (plaus is None and not common):
            info["interims_rejected"] += 1
            continue
        if len(at):
            i = at[0]
            had_income = any(_num(fund.at[i, k]) is not None for k in ("revenue", "net_income") if k in fund)
            filled = 0
            for k, v in vals.items():
                if _num(fund.at[i, k]) is None:
                    fund.at[i, k] = v
                    filled += 1
            if filled and not had_income:
                fund.at[i, "months"] = "6M"      # these are now six months' figures, like the rows they're compared with
            info["interim_periods_filled"] += bool(filled)
        else:
            new = {"period_end": pe, "ptype": "I", "months": "6M", "available": pd.Timestamp(r["available"]),
                   "currency": r.get("currency") or ccy, "source": INTERIM_SOURCE, **{f: np.nan for f in FIELDS}, **vals}
            fund = pd.concat([fund, pd.DataFrame([new])], ignore_index=True)
            info["interim_periods_added"] += 1
    return fund.sort_values("period_end").reset_index(drop=True), info


# ------------------------------------------------------------------ HK PDF history
def merge_hk_pdf_history(yahoo: pd.DataFrame, pdf_rows: list[dict]) -> tuple[pd.DataFrame, dict]:
    """Use fiscal years parsed from results announcements. A year that overlaps Yahoo fills the fields Yahoo is
    missing (often revenue) only if the parser agrees with Yahoo within 3% on that year's revenue / net income /
    total assets. Older years Yahoo doesn't have are added only if the parser agreed on every overlapping year."""
    info = {"pdf_years_checked": 0, "pdf_years_matched": 0, "pdf_years_added": 0, "accepted": False,
            "pdf_values_filled": 0}
    if not pdf_rows:
        return yahoo, info
    pdf = pd.DataFrame(pdf_rows).drop_duplicates("period_end", keep="last")
    pdf["period_end"] = pd.to_datetime(pdf["period_end"])
    fy = yahoo[yahoo["ptype"] == "FY"] if len(yahoo) else yahoo
    if len(fy) and "source" in fy:
        fy = fy[fy["source"] != "HKEX results announcement (parsed)"]
    matched_rows = []
    checked = 0
    for _, r in pdf.iterrows():
        y = fy[(fy["period_end"] - r["period_end"]).abs() <= timedelta(days=10)] if len(fy) else fy
        if len(y) == 0:
            continue
        y = y.iloc[0]
        checks = [(_num(r.get(k)), _num(y.get(k))) for k in ("revenue", "net_income", "total_assets")]
        checks = [(a, b) for a, b in checks if a is not None and b is not None and b != 0]
        if not checks:
            continue
        checked += 1
        if all(abs(a / b - 1) <= 0.03 for a, b in checks):
            matched_rows.append(r)
    info.update(pdf_years_checked=checked, pdf_years_matched=len(matched_rows))
    yahoo = yahoo.copy()
    filled = 0
    for r in matched_rows:              # only years where the parser and Yahoo agree
        idx = yahoo.index[(yahoo["ptype"] == "FY") & ((yahoo["period_end"] - r["period_end"]).abs() <= timedelta(days=10))]
        for i in idx:
            for k in FIELDS:
                if k not in yahoo:
                    continue
                v, cur = _num(r.get(k)), _num(yahoo.at[i, k])
                if v is not None and cur is None:
                    yahoo.at[i, k] = v
                    filled += 1
    info["pdf_values_filled"] = filled
    if checked == 0 or len(matched_rows) < checked:
        return yahoo, info
    info["accepted"] = True
    fy = yahoo[yahoo["ptype"] == "FY"]
    have = set(fy["period_end"].dt.normalize()) if len(fy) else set()
    add = pdf[~pdf["period_end"].dt.normalize().isin(have)].copy()
    if add.empty:
        return yahoo, info
    add["ptype"] = "FY"
    add["months"] = "12M"
    add["source"] = "HKEX results announcement (parsed)"
    for f in FIELDS:
        if f not in add:
            add[f] = np.nan
    info["pdf_years_added"] = int(len(add))
    cols = ["period_end", "ptype", "months", "available", "currency", "source"] + FIELDS
    return pd.concat([yahoo, add[cols]], ignore_index=True).sort_values("period_end"), info
