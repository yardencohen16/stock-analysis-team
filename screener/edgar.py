"""
SEC EDGAR companyfacts client.

Pulls /api/xbrl/companyfacts/CIK{cik}.json per ticker, extracts the
us-gaap tags we need, normalizes to one row per (ticker, line, period_end, value).

Tag mapping uses fallbacks because companies use different XBRL tags:
e.g. some report Revenues, others RevenueFromContractWithCustomerExcludingAssessedTax.

We pull annual (10-K, fp=FY) values only for the lens.
"""
from __future__ import annotations

import json
import logging
import time
from pathlib import Path
from typing import Iterable

import pandas as pd
import requests

LOG = logging.getLogger(__name__)

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
DATA_DIR.mkdir(exist_ok=True)
CACHE_DIR = DATA_DIR / "edgar_cache"
CACHE_DIR.mkdir(exist_ok=True)

USER_AGENT = "stock-analysis-team yardencohen@gmail.com"
BASE = "https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json"

# Logical line item -> ordered list of XBRL tags to try (first hit wins per filing)
TAG_MAP: dict[str, list[str]] = {
    "Revenues": [
        "RevenueFromContractWithCustomerExcludingAssessedTax",
        "RevenueFromContractWithCustomerIncludingAssessedTax",
        "Revenues",
        "SalesRevenueNet",
        "SalesRevenueGoodsNet",
    ],
    "GrossProfit": ["GrossProfit"],
    "OperatingIncome": [
        "OperatingIncomeLoss",
    ],
    "NetIncome": [
        "NetIncomeLoss",
        "ProfitLoss",
    ],
    "InterestExpense": [
        "InterestExpense",
        "InterestExpenseDebt",
    ],
    "DepreciationAmortization": [
        "DepreciationAmortizationAndAccretionNet",
        "DepreciationDepletionAndAmortization",
        "DepreciationAndAmortization",
        "Depreciation",
    ],
    "TotalAssets": ["Assets"],
    "TotalLiabilities": ["Liabilities"],
    "StockholdersEquity": [
        "StockholdersEquity",
        "StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest",
    ],
    "Cash": [
        "CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents",
        "CashAndCashEquivalentsAtCarryingValue",
        "Cash",
    ],
    "LongTermDebt": [
        "LongTermDebt",
        "LongTermDebtNoncurrent",
    ],
    "ShortTermDebt": [
        "ShortTermBorrowings",
        "DebtCurrent",
        "LongTermDebtCurrent",
    ],
    "OperatingCashFlow": [
        "NetCashProvidedByUsedInOperatingActivities",
        "NetCashProvidedByUsedInOperatingActivitiesContinuingOperations",
    ],
    "CapitalExpenditures": [
        "PaymentsToAcquirePropertyPlantAndEquipment",
        "PaymentsForCapitalImprovements",
    ],
    "SharesOutstanding": [
        "CommonStockSharesOutstanding",
        "EntityCommonStockSharesOutstanding",
    ],
}


def _fetch(cik: str) -> dict | None:
    """Cached GET of companyfacts JSON."""
    cache = CACHE_DIR / f"CIK{cik}.json"
    if cache.exists():
        try:
            return json.loads(cache.read_text())
        except Exception:
            cache.unlink()
    url = BASE.format(cik=cik)
    try:
        r = requests.get(url, headers={"User-Agent": USER_AGENT}, timeout=30)
        if r.status_code != 200:
            LOG.warning("EDGAR %s -> %s", cik, r.status_code)
            return None
        cache.write_text(r.text)
        return r.json()
    except Exception as e:
        LOG.warning("EDGAR %s fetch failed: %s", cik, e)
        return None


def _extract_annuals(facts: dict, tags: list[str], unit_pref: list[str]) -> dict[int, float]:
    """Return {fiscal_year: value} merged across tag fallbacks.

    Companies switch XBRL tags over time (e.g. SalesRevenueNet ->
    RevenueFromContractWithCustomerExcludingAssessedTax in 2018). We walk
    tags in priority order and fill in any FY not yet covered.
    """
    us_gaap = facts.get("facts", {}).get("us-gaap", {})
    dei = facts.get("facts", {}).get("dei", {})
    annuals: dict[int, float] = {}
    for tag in tags:
        node = us_gaap.get(tag) or dei.get(tag)
        if not node:
            continue
        units = node.get("units", {})
        unit_key = next((u for u in unit_pref if u in units), None)
        if unit_key is None:
            continue
        for v in units[unit_key]:
            if v.get("fp") != "FY":
                continue
            form = (v.get("form") or "")
            if not (form.startswith("10-K") or form.startswith("20-F") or form.startswith("40-F")):
                continue
            fy = v.get("fy")
            val = v.get("val")
            if fy is None or val is None:
                continue
            if fy not in annuals:
                annuals[fy] = float(val)
    return annuals


def pull_ticker(ticker: str, cik: str) -> pd.DataFrame:
    facts = _fetch(cik)
    if not facts:
        return pd.DataFrame()
    rows = []
    for line, tags in TAG_MAP.items():
        if line == "SharesOutstanding":
            unit_pref = ["shares"]
        else:
            unit_pref = ["USD"]
        annuals = _extract_annuals(facts, tags, unit_pref)
        for fy, val in annuals.items():
            rows.append({"ticker": ticker, "line": line, "fy": fy, "value": val})
    df = pd.DataFrame(rows)
    return df


def build(universe_df: pd.DataFrame) -> pd.DataFrame:
    chunks = []
    for i, row in universe_df.iterrows():
        chunk = pull_ticker(row["ticker"], row["cik"])
        if not chunk.empty:
            chunks.append(chunk)
        else:
            LOG.warning("no facts for %s", row["ticker"])
        # SEC: max 10 req/sec, be polite
        time.sleep(0.12)
        if (i + 1) % 10 == 0:
            LOG.info("  edgar %d/%d", i + 1, len(universe_df))
    if not chunks:
        return pd.DataFrame(columns=["ticker", "line", "fy", "value"])
    out = pd.concat(chunks, ignore_index=True)
    path = DATA_DIR / "fundamentals.parquet"
    out.to_parquet(path, index=False)
    LOG.info("Wrote %s (%d rows, %d tickers)", path, len(out), out["ticker"].nunique())
    return out


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    from screener.universe import load
    u = load()
    build(u)
