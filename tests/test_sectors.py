"""The estimated sector of a Hong Kong company (engine/data/sectors.py): words that stand in every results announcement must not
make it a bank. With the data of December 24, 2026, 37 makers, shops and software houses were labeled "Financials"."""
import pytest

from engine.data.sectors import hk_sector

# wording that every announcement has: its cash, its loans, its staff's insurance, the listing rules
EVERY = """HONG KONG EXCHANGES AND CLEARING LIMITED and The Stock Exchange of Hong Kong Limited take no responsibility for the contents of this
announcement. Cash at bank and bank balances. Bank deposits with a maturity of over three months. Bank borrowings and bank loans are secured by
bank acceptance notes. Unutilized banking facilities granted by banks. The Group bought wealth management products from commercial banks and
financial assets under asset management plans issued by securities companies. Social insurance and medical insurance of employees.
Purchase, sale or redemption of the Company's listed securities. Model Code for Securities Transactions by Directors. Securities and Futures
Ordinance. The Chief Executive Officer and the Chief Financial Officer; our head office and representative offices. Construction in progress.
A portion of the investment portfolio. The median. Marketing on social media. United States tariffs. Provider of financial services to the Group.
Interest income from bank deposits. Loan prime rate. The Board reiterated the proportion of the net proceeds. """ * 8
SHOPS = {
    "LI NING": "Revenue from footwear, apparel and equipment of the LI-NING sportswear brand grew. Same-store sales of footwear and apparel. Sportswear retail. ",
    "XPENG-W": "Deliveries of smart electric vehicles. Revenue from vehicles sales. Total deliveries of vehicles. The automobile industry. Automobiles. ",
    "CHOW SANG SANG": "Same-store sales of gold jewellery in Mainland China. Retail of jewellery. Jewellery stores. The luxury market. Luxury watches. ",
}
MONEY = {
    "HTSC": "Wealth management business and brokerage business. Margin financing and securities lending. Investment banking and underwriting. Fee and commission income. Assets under management. ",
    "FWD": "Annualized new premiums and new business value. Policyholders. Insurance contract liabilities. Reinsurance contracts. Solvency ratio. ",
    "CCB": "Net interest income and net interest margin. Loans and advances to customers. Deposits from customers. Non-performing loans. Capital adequacy ratio. ",
    "BRIGHT SMART": "Interest income from margin loans. Brokerage commission. Futures brokerage. Margin financing for initial public offerings. ",
}


@pytest.mark.parametrize("name", SHOPS)
def test_a_shop_or_a_maker_is_no_bank(name):
    assert hk_sector(name, EVERY + SHOPS[name] * 4)[0] == "Consumer Discretionary"
    assert hk_sector(name, EVERY)[0] in (None, "Mixed / unclear")                       # everyday words alone say nothing


@pytest.mark.parametrize("name", MONEY)
def test_banks_insurers_and_brokers_with_short_names_stay_financials(name):
    assert hk_sector(name, EVERY + MONEY[name] * 4)[0] == "Financials"
    assert hk_sector(name, EVERY + MONEY[name].replace(" ", "\n") * 4)[0] == "Financials"       # a line break inside a phrase


def test_names_count_as_whole_words():
    assert hk_sector("LIFETECH SCI")[0] is None and hk_sector("CHINA LIFE")[0] == "Financials"      # heart implants, life insurance
    assert hk_sector("GOLDWIND")[0] is None and hk_sector("SD GOLD")[0] == "Materials"               # wind turbines, a gold mine
    assert hk_sector("TECHTRONIC IND")[0] is None and hk_sector("AAC TECH")[0] == "Information Technology"
    for name in ("GF SEC", "PICC P&C", "BANKCOMM", "BANKOFZHENGZHOU", "HKEX", "SUNSHINE INS", "HSBC HOLDINGS BANK"):
        assert hk_sector(name)[0] == "Financials", name
    assert hk_sector("CHINA OILFIELD")[0] == "Energy" and hk_sector("LEADS BIOLABS-B")[0] == "Health Care"
    assert hk_sector("LINK REIT", EVERY, True) == ("Real Estate", 1.0)


def test_the_accounts_of_a_bank_or_insurer_decide():
    """Ping An's announcement speaks of hospitals and doctors, but its balance sheet is an insurer's (found on December 28, 2026)."""
    from engine.pipeline import analyze as A
    lender, maker = {"total_assets": 100.0, "total_liabilities": 90.0}, {"total_assets": 100.0, "total_liabilities": 60.0, "current_assets": 50.0}

    def sector(name, label, cur):
        meta = {"name": name, "market": "HK", "sector": label, "sector_source": "estimated from results announcement"}
        A.accounts_decide_sector(meta, cur)
        return meta["sector"]

    assert sector("PING AN", "Health Care", lender) == sector("MANULIFE-S", "Mixed / unclear", lender) == "Financials"
    assert sector("PING AN GOODDOC", "Health Care", maker) == "Health Care" and sector("CKH HOLDINGS", "Mixed / unclear", maker) == "Mixed / unclear"
    assert sector("SOME PROPERTY", "Real Estate", lender) == "Real Estate" and sector("HSBC HOLDINGS", "Financials", lender) == "Financials"
