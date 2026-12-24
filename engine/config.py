"""Project-wide settings. Everything can be overridden with environment variables."""
from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(os.environ.get("SPP_ROOT", Path(__file__).resolve().parents[1]))
CACHE = Path(os.environ.get("SPP_CACHE", ROOT / "cache"))   # re-downloadable data (GitHub Actions cache)
STORE = Path(os.environ.get("SPP_STORE", ROOT / "store"))   # irreplaceable archives (git branch "data")
BUILD = Path(os.environ.get("SPP_BUILD", ROOT / "build"))   # generated website
SITE_SRC = ROOT / "site"

REPO_URL = "https://github.com/Horaceclaude/Stock-price-prediction"      # where the pages find the live prices; not told to other servers
# How the programs introduce themselves: honest (a program, not a browser) and general, without the site's address or its owner.
# Only the SEC asks for a contact and gets one (below).
USER_AGENT = "stock-price-reader/1.0"

# The SEC requires automated clients to declare a real contact email in the User-Agent.
# Set it as a GitHub repository secret named SEC_CONTACT_EMAIL (a secret is hidden in the job logs, a variable is not).
# Without it, SEC is not called.
SEC_CONTACT_EMAIL = os.environ.get("SEC_CONTACT_EMAIL", "").strip()

HORIZON_DAYS = 252          # 1-year forecast
MC_PATHS = int(os.environ.get("SPP_MC_PATHS", "20000"))

# Universe size per market. "phase1" = largest stocks only, "all" = every listed common stock.
PHASE = os.environ.get("SPP_PHASE", "phase1")
PHASE_SIZES = {"phase1": {"US": 500, "HK": 500}, "all": {"US": 100000, "HK": 100000},
               "test": {"US": 25, "HK": 25}}
# ETFs per market (US: from the curated list in engine/data/universe.py; HK: the most traded HKD products)
ETF_SIZES = {"phase1": {"US": 100, "HK": 60}, "all": {"US": 100, "HK": 300}, "test": {"US": 6, "HK": 6}}

# Polite request pacing (seconds between requests to the same host)
HOST_INTERVAL = {
    "data.sec.gov": 0.15, "www.sec.gov": 0.15,                  # SEC fair access: <= 10 requests/second
    "query1.finance.yahoo.com": 1.2, "query2.finance.yahoo.com": 1.2,
    "www1.hkexnews.hk": 0.5, "www.hkexnews.hk": 0.5, "www.hkex.com.hk": 0.5, "di.hkex.com.hk": 0.5,
    "qt.gtimg.cn": 1.0,                                          # the backup price source: 10 requests a market
    "www.youtube.com": 1.5,                                      # public channel feeds, ~15 requests a night
}
DEFAULT_INTERVAL = 0.5

STATUTORY_TAX = {"US": 0.21, "HK": 0.165}
TERMINAL_GROWTH_CAP = 0.03   # long-run nominal growth used in DCF terminal values
