"""
Buffett-Munger metrics from EDGAR fundamentals.

Per ticker we compute:
- roic_ttm: NetIncome / (StockholdersEquity + NetDebt)  [latest FY]
- roic_history: list of ROIC by year, count of years >=10%
- gross_margin_avg: GrossProfit / Revenues, mean over available years
- gross_margin_stdev_pp: stdev of gross margin in percentage points
- net_debt_ebitda: (LongTermDebt + ShortTermDebt - Cash) / EBITDA  [latest FY]
- interest_coverage: OperatingIncome / InterestExpense  [latest FY]
- fcf_ev_5y_avg: 5y avg of (OCF - CapEx) / EnterpriseValue
- share_count_change_10y: shares latest / shares 10y ago - 1 (negative = buybacks)

EBITDA = OperatingIncome + DepreciationAmortization
EnterpriseValue = MarketCap + LongTermDebt + ShortTermDebt - Cash
"""
from __future__ import annotations

import logging
from pathlib import Path

import numpy as np
import pandas as pd

LOG = logging.getLogger(__name__)
DATA_DIR = Path(__file__).resolve().parent.parent / "data"


def _wide(f: pd.DataFrame) -> pd.DataFrame:
    """Pivot fundamentals long -> wide: rows = (ticker, fy), cols = line."""
    return f.pivot_table(index=["ticker", "fy"], columns="line", values="value", aggfunc="last").reset_index()


def _safe_div(a, b):
    if b is None or pd.isna(b) or b == 0:
        return np.nan
    return a / b


def compute(fundamentals: pd.DataFrame, prices: pd.DataFrame) -> pd.DataFrame:
    w = _wide(fundamentals)
    # ensure expected columns exist
    for c in ["Revenues","GrossProfit","OperatingIncome","NetIncome","InterestExpense",
              "DepreciationAmortization","TotalAssets","StockholdersEquity","Cash",
              "LongTermDebt","ShortTermDebt","OperatingCashFlow","CapitalExpenditures",
              "SharesOutstanding"]:
        if c not in w.columns:
            w[c] = np.nan

    out_rows = []
    for ticker, g in w.groupby("ticker"):
        g = g.sort_values("fy")
        if g.empty:
            continue
        latest = g.iloc[-1]
        years_avail = len(g)

        # Net debt
        net_debt = (latest.get("LongTermDebt") or 0) + (latest.get("ShortTermDebt") or 0) - (latest.get("Cash") or 0)
        equity = latest.get("StockholdersEquity")
        invested_cap = (equity or 0) + max(net_debt, 0)
        roic_ttm = _safe_div(latest.get("NetIncome"), invested_cap)

        # ROIC history (per year)
        g = g.copy()
        g["net_debt"] = (g["LongTermDebt"].fillna(0) + g["ShortTermDebt"].fillna(0) - g["Cash"].fillna(0))
        g["invested_cap"] = g["StockholdersEquity"].fillna(0) + g["net_debt"].clip(lower=0)
        g["roic"] = g["NetIncome"] / g["invested_cap"].replace(0, np.nan)
        roic_years_pass = int((g["roic"] >= 0.10).sum())

        # Gross margin
        g["gm"] = g["GrossProfit"] / g["Revenues"]
        gm_avg = g["gm"].mean(skipna=True)
        gm_std_pp = g["gm"].std(skipna=True) * 100 if g["gm"].notna().sum() >= 2 else np.nan

        # Leverage
        ebitda = (latest.get("OperatingIncome") or 0) + (latest.get("DepreciationAmortization") or 0)
        nd_ebitda = _safe_div(net_debt, ebitda) if ebitda > 0 else np.nan
        int_cov = _safe_div(latest.get("OperatingIncome"), latest.get("InterestExpense"))

        # FCF / EV (5y avg)
        g["fcf"] = g["OperatingCashFlow"].fillna(0) - g["CapitalExpenditures"].fillna(0)
        fcf_5y_avg = g["fcf"].tail(5).mean()
        mc_row = prices[prices["ticker"] == ticker]
        market_cap = float(mc_row["marketCap"].iloc[0]) if len(mc_row) else np.nan
        ev = market_cap + net_debt if not pd.isna(market_cap) else np.nan
        fcf_ev_5y = _safe_div(fcf_5y_avg, ev) if not pd.isna(ev) and ev > 0 else np.nan

        # Share count change — last 3 years only, to dodge stock splits
        # which are NOT reflected in XBRL CommonStockSharesOutstanding.
        share_series = g["SharesOutstanding"].dropna()
        if len(share_series) >= 4:
            recent = share_series.tail(4)  # 4 points -> 3y change
            share_change = recent.iloc[-1] / recent.iloc[0] - 1
        elif len(share_series) >= 2:
            share_change = share_series.iloc[-1] / share_series.iloc[0] - 1
        else:
            share_change = np.nan
        # Sanity: any change >50% in 3y is almost certainly a split, drop it
        if not pd.isna(share_change) and abs(share_change) > 0.5:
            share_change = np.nan

        # Revenue CAGR (over available years)
        rev_series = g["Revenues"].dropna()
        if len(rev_series) >= 3 and rev_series.iloc[0] > 0:
            yrs = len(rev_series) - 1
            rev_cagr = (rev_series.iloc[-1] / rev_series.iloc[0]) ** (1 / yrs) - 1
        else:
            rev_cagr = np.nan

        out_rows.append({
            "ticker": ticker,
            "years_avail": years_avail,
            "roic_ttm": roic_ttm,
            "roic_years_pass_10pct": roic_years_pass,
            "gm_avg": gm_avg,
            "gm_stdev_pp": gm_std_pp,
            "net_debt_ebitda": nd_ebitda,
            "interest_coverage": int_cov,
            "fcf_ev_5y": fcf_ev_5y,
            "share_change": share_change,
            "rev_cagr": rev_cagr,
            "market_cap": market_cap,
        })

    df = pd.DataFrame(out_rows)
    out = DATA_DIR / "metrics.parquet"
    df.to_parquet(out, index=False)
    LOG.info("Wrote %s (%d rows)", out, len(df))
    return df


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    f = pd.read_parquet(DATA_DIR / "fundamentals.parquet")
    p = pd.read_parquet(DATA_DIR / "prices.parquet")
    compute(f, p)
