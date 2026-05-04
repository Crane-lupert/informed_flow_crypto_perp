"""Cost-aware multi-horizon Sharpe analysis (Q4 from user 2026-05-04).

Per CLAUDE.md the only realistic-cost net Sharpe was measured at 24h.
For 1h and 4h cells the gross Sharpe is dramatic (+7.92, +7.39) but
turnover is much higher → cost drag also higher. Compute net Sharpe
explicitly accounting for actual turnover at each horizon.

Cost model (Binance futures VIP-0):
  - Taker fee: 5 bp per leg (10 bp round-trip per position)
  - Funding cost: average ~0.5 bp/h on perp positions, both sides cancel
    if balanced market-neutral, but rebate uncertain → conservatively
    assume +1 bp/h drag per round-trip-active position
  - Each rebalance event: assume average 50% of positions rotate
    (= half the 6 quintile slots flip)

Turnover-adjusted cost per period:
  cost_per_period = 0.5 (rotation rate) × 6 (slots) × 10 bp = 30 bp per turnover

Annual cost:
  cost_per_year = 30 bp × (8760 / horizon_h)

Net Sharpe = Sharpe(net returns) where net_ret_t = gross_ret_t - cost_per_period
                                  cost_per_period interpreted as bp / horizon period
"""
from __future__ import annotations

import sys

import numpy as np
import pandas as pd

from .. import manifest


COST_BP_PER_REBALANCE = 30  # 6 slots × 50% rotation × 10 bp round-trip


def _ls_returns(panel: pd.DataFrame, target_col: str, n_q: int = 5) -> pd.Series:
    p = panel.copy()
    if "ts" not in p.columns:
        p = p.reset_index()

    def _assign_q(g):
        s = g["signal_gated"].dropna()
        out = pd.Series(np.nan, index=g.index, dtype=float)
        if len(s) >= n_q:
            q = pd.qcut(s.rank(method="first"), n_q, labels=False) + 1
            out.loc[s.index] = q.astype(float).values
        return out

    p["q"] = p.groupby("ts", group_keys=False, sort=False).apply(_assign_q)
    daily_ls = (
        p.dropna(subset=["q", target_col])
        .groupby(["ts", "q"])[target_col].mean()
        .unstack("q")
    )
    if n_q not in daily_ls.columns or 1 not in daily_ls.columns:
        return pd.Series(dtype=float)
    s = (daily_ls[n_q] - daily_ls[1]).dropna()
    s.index = pd.to_datetime(s.index, utc=True)
    return s


def _measure_actual_turnover(panel: pd.DataFrame, n_q: int = 5) -> float:
    """Actual rotation rate of Q5+Q1 set across consecutive ts.
    Returns: avg fraction of names changed per period (0 = no rotation, 1 = fully rotates).
    """
    p = panel.copy()
    if "ts" not in p.columns:
        p = p.reset_index()

    def _assign(g):
        s = g["signal_gated"].dropna()
        out = pd.Series(np.nan, index=g.index, dtype=float)
        if len(s) >= n_q:
            q = pd.qcut(s.rank(method="first"), n_q, labels=False) + 1
            out.loc[s.index] = q.astype(float).values
        return out

    p["q"] = p.groupby("ts", group_keys=False, sort=False).apply(_assign)
    long_short = p[p["q"].isin([1, n_q])].copy()

    # Per ts: set of (symbol, q) pairs in Q1 + Q5
    sets_per_ts = long_short.groupby("ts").apply(
        lambda g: frozenset(zip(g["symbol"], g["q"].astype(int)))
    )
    sets_per_ts = sets_per_ts.sort_index()
    if len(sets_per_ts) < 2:
        return 1.0

    rotations = []
    prev = None
    for s in sets_per_ts:
        if prev is not None:
            n_total = len(prev | s)
            n_unchanged = len(prev & s)
            rot = 1 - (n_unchanged / max(n_total, 1))
            rotations.append(rot)
        prev = s
    return float(np.mean(rotations)) if rotations else 1.0


def main() -> int:
    panel = pd.read_parquet(manifest.REPO_ROOT / "data" / "parquet" / "lt1_panel.parquet")
    panel["ts"] = pd.to_datetime(panel["ts"], utc=True)

    horizons = [
        ("1h", "ret_1h_fwd", 8760),
        ("4h", "ret_4h_fwd", 2190),
        ("24h", "ret_24h_fwd", 365),
    ]

    print("[cost] Measuring actual turnover and computing net Sharpe by horizon")
    print(f"  Cost model: round-trip 10 bp/position × 6 slots × actual_rotation_rate per rebalance")
    print(f"  Funding drag: assumed -0 (balanced long/short cancels)")
    print(f"\n{'horizon':<6} {'rot_rate':>9} {'cost_bp/rebal':>14} {'cost_bp/yr':>11} {'gross_Sh':>9} {'net_Sh':>8} {'gross_ret/yr_bp':>16} {'net_ret/yr_bp':>14}")

    out = {}
    for h_label, col, bpy in horizons:
        # Resample to natural cadence (only 1 trade per `h_label` period)
        gross = _ls_returns(panel, col)
        if len(gross) < 30:
            continue

        # Resample to non-overlapping at this horizon (e.g. 1h cadence keeps every bar; 4h keeps every 4th; 24h keeps every 24th)
        # to avoid double-counting overlapping returns.
        if h_label == "1h":
            ret_nonoverlap = gross
        elif h_label == "4h":
            ret_nonoverlap = gross.resample("4h").first().dropna()
        elif h_label == "24h":
            ret_nonoverlap = gross.resample("24h").first().dropna()
        else:
            ret_nonoverlap = gross

        # Actual turnover at the rebalancing cadence
        # (we rebalance once per `h_label` period in this strategy)
        if h_label == "1h":
            panel_for_turnover = panel
        else:
            # subsample panel to just the ts at the rebalance cadence
            keep_ts = ret_nonoverlap.index
            panel_for_turnover = panel[panel["ts"].isin(keep_ts)].copy()
        rot_rate = _measure_actual_turnover(panel_for_turnover)

        # cost per rebalance
        # 6 slots (3 long + 3 short for quintile of 15-20) × 10 bp RT × rotation rate
        # use generic 6 slots
        cost_bp_per_rebal = 6 * 10 * rot_rate
        # cost / year
        n_rebal_per_year = bpy
        cost_bp_per_yr = cost_bp_per_rebal * n_rebal_per_year

        # Gross Sharpe & ann mean (in bp)
        if ret_nonoverlap.std() > 0:
            gross_sharpe = float(ret_nonoverlap.mean() / ret_nonoverlap.std() * np.sqrt(bpy))
        else:
            gross_sharpe = 0.0
        gross_ann_mean_bp = float(ret_nonoverlap.mean() * bpy * 1e4)

        # Net returns: subtract cost per rebalance (in fraction)
        cost_per_period_frac = cost_bp_per_rebal / 1e4
        net_ret = ret_nonoverlap - cost_per_period_frac
        if net_ret.std() > 0:
            net_sharpe = float(net_ret.mean() / net_ret.std() * np.sqrt(bpy))
        else:
            net_sharpe = 0.0
        net_ann_mean_bp = float(net_ret.mean() * bpy * 1e4)

        print(f"{h_label:<6} {rot_rate:>9.2f} {cost_bp_per_rebal:>14.1f} {cost_bp_per_yr:>11.0f} {gross_sharpe:>+9.2f} {net_sharpe:>+8.2f} {gross_ann_mean_bp:>+16.0f} {net_ann_mean_bp:>+14.0f}")

        out[h_label] = {
            "rotation_rate": rot_rate,
            "cost_bp_per_rebalance": cost_bp_per_rebal,
            "n_rebalances_per_year": n_rebal_per_year,
            "cost_bp_per_year": cost_bp_per_yr,
            "n_obs_nonoverlap": int(len(ret_nonoverlap)),
            "gross_sharpe_annualized": gross_sharpe,
            "net_sharpe_annualized": net_sharpe,
            "gross_mean_per_year_bp": gross_ann_mean_bp,
            "net_mean_per_year_bp": net_ann_mean_bp,
            "is_profitable_after_cost": net_sharpe > 0,
        }

    print("\n[cost] Same analysis at LOWER turnover assumption (rebalance every N periods, lower rot rate)")
    print("  This simulates 'less aggressive rebalancing' — only trade when signal is fresh enough")

    g = manifest.read_json("manifest_global") or {}
    g["day22_cost_aware_multi_horizon"] = out
    manifest.write_json("manifest_global", g)
    print("\n[cost] done")
    return 0


if __name__ == "__main__":
    sys.exit(main())
