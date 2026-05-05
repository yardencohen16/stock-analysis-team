"""
Latest close + market cap via yfinance fast_info.

fast_info uses a different (more reliable) Yahoo endpoint than the
income/balance/cashflow accessors, so it's stable even when those break.
Stooq required an API key as of 2026, so we don't use it here.
"""
from __future__ import annotations

import logging
import time
from pathlib import Path

import pandas as pd
import yfinance as yf

LOG = logging.getLogger(__name__)
DATA_DIR = Path(__file__).resolve().parent.parent / "data"


def fetch_one(ticker: str) -> tuple[float | None, float | None]:
    try:
        fi = yf.Ticker(ticker).fast_info
        last = fi.get("lastPrice")
        mc = fi.get("marketCap")
        return (float(last) if last else None, float(mc) if mc else None)
    except Exception as e:
        LOG.warning("fast_info failed for %s: %s", ticker, e)
        return (None, None)


def build(universe_df: pd.DataFrame, fundamentals_df: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for i, row in universe_df.iterrows():
        last, mc = fetch_one(row["ticker"])
        rows.append({"ticker": row["ticker"], "close": last, "marketCap": mc})
        time.sleep(0.05)
        if (i + 1) % 10 == 0:
            LOG.info("  prices %d/%d", i + 1, len(universe_df))
    prices = pd.DataFrame(rows)
    out = universe_df.merge(prices, on="ticker", how="left")
    path = DATA_DIR / "prices.parquet"
    out.to_parquet(path, index=False)
    LOG.info("Wrote %s (%d rows, %d w/ marketCap)", path, len(out), out["marketCap"].notna().sum())
    return out


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    u = pd.read_parquet(DATA_DIR / "universe.parquet")
    f = pd.read_parquet(DATA_DIR / "fundamentals.parquet")
    build(u, f)
