"""
Buffett-Munger screen + composite ranker + deterministic notes.

Thresholds (per May 4 design, adapted to available years):
- ROIC TTM >= 12%
- ROIC >= 10% in >= ceil(0.8 * years_avail) years (proxy for 8-of-10y)
- Gross margin avg >= 30% AND stdev <= 5pp
- Net debt / EBITDA <= 2.5x  (negative = net cash, passes)
- Interest coverage >= 6x  (or N/A if no debt -> passes)
- 5y avg FCF / EV >= 5%
- Revenue CAGR (avail years) >= 5%
- Share count flat or down (share_change <= 0.05 to allow tiny dilution)

Composite score = weighted z-scores within passing set:
- ROIC: 35%
- FCF/EV: 25%
- Gross margin: 15%
- Inv leverage (lower = better): 10%
- Buybacks (more negative share_change = better): 10%
- Rev CAGR: 5%

Notes: deterministic, lists 2-4 strongest contributors + any borderline metric.
"""
from __future__ import annotations

import logging
import math
from pathlib import Path

import numpy as np
import pandas as pd

LOG = logging.getLogger(__name__)
DATA_DIR = Path(__file__).resolve().parent.parent / "data"


def _passes(row) -> tuple[bool, list[str]]:
    """Return (pass_all, list_of_failing_filters)."""
    fails = []
    yrs = row["years_avail"] or 0
    need_pass_yrs = max(1, math.ceil(0.8 * yrs))

    if pd.isna(row["roic_ttm"]) or row["roic_ttm"] < 0.12:
        fails.append("roic_ttm")
    if (row["roic_years_pass_10pct"] or 0) < need_pass_yrs:
        fails.append("roic_history")
    if pd.isna(row["gm_avg"]) or row["gm_avg"] < 0.30:
        fails.append("gross_margin")
    if not pd.isna(row["gm_stdev_pp"]) and row["gm_stdev_pp"] > 5:
        fails.append("gm_stability")
    nd = row["net_debt_ebitda"]
    if not pd.isna(nd) and nd > 2.5:
        fails.append("leverage")
    ic = row["interest_coverage"]
    # if int_cov is NaN it might mean no interest expense (good); accept
    if not pd.isna(ic) and ic >= 0 and ic < 6:
        fails.append("interest_cov")
    if pd.isna(row["fcf_ev_5y"]) or row["fcf_ev_5y"] < 0.05:
        fails.append("fcf_yield")
    if pd.isna(row["rev_cagr"]) or row["rev_cagr"] < 0.05:
        fails.append("rev_growth")
    sc = row["share_change"]
    if not pd.isna(sc) and sc > 0.05:
        fails.append("dilution")
    return (len(fails) == 0, fails)


def _zscore(s: pd.Series) -> pd.Series:
    s = s.astype(float)
    mu = s.mean(skipna=True)
    sd = s.std(skipna=True)
    if sd == 0 or pd.isna(sd):
        return pd.Series(0.0, index=s.index)
    return (s - mu) / sd


def _make_note(row, passing: pd.DataFrame) -> str:
    parts = []
    # standout positives
    roic = row["roic_ttm"]
    if not pd.isna(roic):
        if passing["roic_ttm"].notna().any() and roic >= passing["roic_ttm"].quantile(0.9):
            parts.append(f"ROIC {roic*100:.0f}% (top decile)")
        else:
            parts.append(f"ROIC {roic*100:.0f}%")
    gm = row["gm_avg"]; gm_std = row["gm_stdev_pp"]
    if not pd.isna(gm):
        stab = ""
        if not pd.isna(gm_std):
            stab = f" stable (stdev {gm_std:.1f}pp)" if gm_std <= 3 else f" (stdev {gm_std:.1f}pp)"
        parts.append(f"GM {gm*100:.0f}%{stab}")
    nd = row["net_debt_ebitda"]
    if pd.isna(nd) or nd <= 0:
        parts.append("net cash")
    elif nd <= 1.0:
        parts.append(f"low leverage {nd:.1f}x")
    elif nd <= 2.0:
        parts.append(f"leverage {nd:.1f}x")
    else:
        parts.append(f"leverage {nd:.1f}x (borderline)")
    fe = row["fcf_ev_5y"]
    if not pd.isna(fe):
        if fe >= 0.08:
            parts.append(f"FCF/EV {fe*100:.1f}% (strong)")
        elif fe < 0.055:
            parts.append(f"FCF/EV {fe*100:.1f}% (just above floor)")
        else:
            parts.append(f"FCF/EV {fe*100:.1f}%")
    sc = row["share_change"]
    if not pd.isna(sc):
        if sc < -0.10:
            parts.append(f"buybacks {sc*100:.0f}%")
        elif sc > 0.0:
            parts.append(f"shares +{sc*100:.0f}%")
    return ", ".join(parts)


def screen(metrics: pd.DataFrame, universe: pd.DataFrame, watchlist_mode: bool = True) -> pd.DataFrame:
    """Apply Buffett-Munger filter, score, rank.

    watchlist_mode=True: rank ALL names by composite score even if they
    don't pass the hard filters. The 'passes' boolean still flags real
    pass/fail. Useful for small universes where nothing passes — gives
    user something to look at while we expand the universe.
    """
    df = metrics.merge(universe, on="ticker", how="left")
    pass_flags = df.apply(_passes, axis=1)
    df["passes"] = [p[0] for p in pass_flags]
    df["fails"] = [",".join(p[1]) for p in pass_flags]

    rank_set = df if watchlist_mode else df[df["passes"]].copy()
    if rank_set.empty:
        LOG.warning("Nothing to rank")
        df["score"] = np.nan
        df["rank"] = np.nan
        df["notes"] = ""
        return df

    # Composite score on the rank_set
    rs = rank_set.copy()
    z_roic = _zscore(rs["roic_ttm"])
    z_fcfe = _zscore(rs["fcf_ev_5y"])
    z_gm = _zscore(rs["gm_avg"])
    z_lev = -_zscore(rs["net_debt_ebitda"].fillna(rs["net_debt_ebitda"].median()))
    z_buy = -_zscore(rs["share_change"].fillna(0))
    z_rev = _zscore(rs["rev_cagr"])
    rs["score"] = (
        0.35 * z_roic.fillna(0) + 0.25 * z_fcfe.fillna(0) + 0.15 * z_gm.fillna(0)
        + 0.10 * z_lev.fillna(0) + 0.10 * z_buy.fillna(0) + 0.05 * z_rev.fillna(0)
    )
    rs = rs.sort_values("score", ascending=False).reset_index(drop=True)
    rs["rank"] = rs.index + 1
    rs["notes"] = rs.apply(lambda r: _make_note(r, rs), axis=1)

    out_cols = ["ticker", "score", "rank", "notes"]
    df = df.merge(rs[out_cols], on="ticker", how="left")
    out_path = DATA_DIR / "shortlist.parquet"
    rs.to_parquet(out_path, index=False)
    n_pass = df["passes"].sum()
    LOG.info("Wrote %s (%d ranked, %d truly pass)", out_path, len(rs), n_pass)
    return df


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    m = pd.read_parquet(DATA_DIR / "metrics.parquet")
    u = pd.read_parquet(DATA_DIR / "universe.parquet")
    out = screen(m, u)
    p = out[out["passes"]].sort_values("rank")
    print(p[["rank","ticker","name","roic_ttm","gm_avg","net_debt_ebitda","fcf_ev_5y","score","notes"]].to_string(index=False))
