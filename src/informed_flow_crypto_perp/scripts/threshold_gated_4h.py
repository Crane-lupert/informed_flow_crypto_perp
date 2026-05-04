"""Phase 2 Day 28+ — threshold-gated cross-coin trading at 4h horizon.

User insight: instead of always-on cross-section sort (6 slots × 65%
rotation × 2190 rebal/yr = 856%/yr cost), only enter trades when signal
is *statistically extreme* (|z| > threshold). This dramatically cuts
turnover and brings costs into deployable range.

Strategy:
  At each ts (every 4h), evaluate each coin's signal_raw (= -zscore of
  log(LS_ratio), 24h rolling, past-only):
    - if |signal_raw| > threshold AND signal_raw < 0 (top traders LONG):
        SHORT the coin (mid-cap FADE convention) — negative z direction
    - if |signal_raw| > threshold AND signal_raw > 0 (top traders SHORT):
        LONG the coin
    - else: no position

Hold for 4h, then exit. Each entry-exit = 1 round trip @ 10 bp cost.

NOTE on direction convention: this uses the static "FADE" direction
(matching mid-cap multi-year cross-section finding). FOLLOW direction
would invert. We test both.

Sweep over threshold ∈ {1.0, 1.5, 2.0, 2.5, 3.0} and report:
  - Active period frequency
  - Active position count per period
  - Annual entry count → annual cost
  - Gross Sharpe (per-period among active entries)
  - Net Sharpe (gross − cost_per_RT_in_returns)
  - Win rate per active position
"""
from __future__ import annotations

import sys

import numpy as np
import pandas as pd

from .. import manifest


TARGET_COL = "ret_4h_fwd"
HOLDING_HOURS = 4
BPY = 2190
COST_BP_PER_RT = 10  # 5bp taker × 2 sides


def _resample_to_4h(panel: pd.DataFrame) -> pd.DataFrame:
    """Resample hourly panel to 4h cadence — non-overlapping returns."""
    p = panel.copy()
    if "ts" not in p.columns:
        p = p.reset_index()
    p["ts"] = pd.to_datetime(p["ts"], utc=True)

    # Keep only every 4th hourly bar per symbol (non-overlapping 4h cadence)
    p = p.sort_values(["symbol", "ts"])
    p["hour_in_day"] = p["ts"].dt.hour
    p["keep"] = (p["hour_in_day"] % 4 == 0)
    p = p[p["keep"]].drop(columns=["hour_in_day", "keep"]).reset_index(drop=True)
    return p


def _backtest_threshold(panel: pd.DataFrame, threshold: float, direction: str = "FADE") -> dict:
    """One pass of threshold-gated strategy.

    direction: "FADE" — long when signal>0 (top traders short), short when signal<0
               "FOLLOW" — long when signal<0 (top traders long), short when signal>0
    """
    p = panel.copy()
    p["abs_signal"] = p["signal_raw"].abs()
    p["active"] = p["abs_signal"] > threshold

    if direction == "FADE":
        p["trade_dir"] = np.where(p["active"], np.sign(p["signal_raw"]), 0.0)
    elif direction == "FOLLOW":
        p["trade_dir"] = np.where(p["active"], -np.sign(p["signal_raw"]), 0.0)
    else:
        raise ValueError(f"unknown direction {direction}")

    p["pos_pnl"] = p["trade_dir"] * p[TARGET_COL]

    active_df = p[p["active"]].dropna(subset=["pos_pnl"])
    if len(active_df) < 30:
        return {"n_active": int(len(active_df)), "sharpe": 0.0, "net_sharpe": 0.0}

    # Per-trade analysis
    n_active_total = len(active_df)
    n_long = int((active_df["trade_dir"] > 0).sum())
    n_short = int((active_df["trade_dir"] < 0).sum())
    win_rate = float((active_df["pos_pnl"] > 0).mean())
    mean_pnl = float(active_df["pos_pnl"].mean())
    std_pnl = float(active_df["pos_pnl"].std())

    # Per-period portfolio (equal-weight across active positions)
    def agg(g):
        a = g[g["active"]]
        if len(a) == 0:
            return 0.0
        return float(a["pos_pnl"].mean())
    portfolio = p.groupby("ts").apply(agg)
    portfolio_active = portfolio[portfolio != 0]

    n_active_periods = int((portfolio != 0).sum())
    n_total_periods = int(portfolio.notna().sum())
    active_freq = n_active_periods / n_total_periods if n_total_periods else 0.0

    # Annualised counts
    annual_periods = BPY  # 4h periods per year
    annual_active_periods = active_freq * annual_periods
    annual_entries = annual_active_periods * (n_long + n_short) / max(n_active_periods, 1)

    # Sharpe (only active periods, but annualised)
    if portfolio_active.std() == 0 or len(portfolio_active) < 5:
        gross_sharpe = 0.0
    else:
        # Use *only active periods* in mean/std (deployable view)
        gross_sharpe = float(portfolio_active.mean() / portfolio_active.std() * np.sqrt(annual_active_periods))

    # Cost per active entry: 1 RT × 10bp = 10bp / 1e4 fraction
    cost_per_entry = COST_BP_PER_RT / 1e4
    portfolio_active_net = portfolio_active - cost_per_entry  # subtract cost per active-period entry
    if portfolio_active_net.std() == 0 or len(portfolio_active_net) < 5:
        net_sharpe = 0.0
    else:
        net_sharpe = float(portfolio_active_net.mean() / portfolio_active_net.std() * np.sqrt(annual_active_periods))

    # Annual gross / net return (bp)
    gross_ann_bp = float(portfolio_active.mean() * annual_active_periods * 1e4)
    net_ann_bp = gross_ann_bp - annual_active_periods * COST_BP_PER_RT

    return {
        "threshold": threshold,
        "direction": direction,
        "n_active_entries": n_active_total,
        "n_long_entries": n_long,
        "n_short_entries": n_short,
        "n_active_periods": n_active_periods,
        "n_total_periods": n_total_periods,
        "active_period_frequency": active_freq,
        "win_rate_per_position": win_rate,
        "mean_pnl_per_position": mean_pnl,
        "std_pnl_per_position": std_pnl,
        "annual_active_periods": annual_active_periods,
        "annual_entries": annual_entries,
        "annual_cost_bp": annual_active_periods * COST_BP_PER_RT,
        "gross_ann_bp": gross_ann_bp,
        "net_ann_bp": net_ann_bp,
        "gross_sharpe_active_only": gross_sharpe,
        "net_sharpe_active_only": net_sharpe,
    }


def main() -> int:
    panel_path = manifest.REPO_ROOT / "data" / "parquet" / "lt2_panel_stable9.parquet"
    p = pd.read_parquet(panel_path)
    p["ts"] = pd.to_datetime(p["ts"], utc=True)
    print(f"[thr_4h] panel n_rows={len(p):,}, n_symbols={p['symbol'].nunique()}")

    p_4h = _resample_to_4h(p)
    print(f"[thr_4h] resampled to 4h: n_rows={len(p_4h):,}, n_ts={p_4h['ts'].nunique():,}")

    print(f"\n[thr_4h] threshold sweep, FADE direction (=long signal>0, short signal<0):")
    print(f"{'thr':>5} {'n_active':>9} {'active_pct':>10} {'win_rate':>9} {'gross_Sh':>9} {'net_Sh':>8} {'cost_bp/yr':>11} {'gross/yr_bp':>13} {'net/yr_bp':>11}")
    fade_results = []
    for thr in [1.0, 1.5, 2.0, 2.5, 3.0]:
        res = _backtest_threshold(p_4h, threshold=thr, direction="FADE")
        fade_results.append(res)
        print(f"{thr:>5.1f} {res['n_active_entries']:>9} {res['active_period_frequency']*100:>9.1f}% "
              f"{res['win_rate_per_position']*100:>8.1f}% {res['gross_sharpe_active_only']:>+9.2f} "
              f"{res['net_sharpe_active_only']:>+8.2f} {res['annual_cost_bp']:>11.0f} "
              f"{res['gross_ann_bp']:>+13.0f} {res['net_ann_bp']:>+11.0f}")

    print(f"\n[thr_4h] threshold sweep, FOLLOW direction (=long signal<0, short signal>0):")
    print(f"{'thr':>5} {'n_active':>9} {'active_pct':>10} {'win_rate':>9} {'gross_Sh':>9} {'net_Sh':>8} {'cost_bp/yr':>11} {'gross/yr_bp':>13} {'net/yr_bp':>11}")
    follow_results = []
    for thr in [1.0, 1.5, 2.0, 2.5, 3.0]:
        res = _backtest_threshold(p_4h, threshold=thr, direction="FOLLOW")
        follow_results.append(res)
        print(f"{thr:>5.1f} {res['n_active_entries']:>9} {res['active_period_frequency']*100:>9.1f}% "
              f"{res['win_rate_per_position']*100:>8.1f}% {res['gross_sharpe_active_only']:>+9.2f} "
              f"{res['net_sharpe_active_only']:>+8.2f} {res['annual_cost_bp']:>11.0f} "
              f"{res['gross_ann_bp']:>+13.0f} {res['net_ann_bp']:>+11.0f}")

    # Best cell
    all_results = fade_results + follow_results
    best = max(all_results, key=lambda r: r["net_sharpe_active_only"])
    print(f"\n[thr_4h] best by net Sharpe: threshold={best['threshold']}, direction={best['direction']}")
    print(f"  net Sharpe = {best['net_sharpe_active_only']:+.2f}")
    print(f"  net annual return = {best['net_ann_bp']:+.0f} bp ({best['net_ann_bp']/100:+.1f}%)")

    payload = {
        "horizon": "4h",
        "holding_hours": HOLDING_HOURS,
        "cost_bp_per_rt": COST_BP_PER_RT,
        "fade_results": fade_results,
        "follow_results": follow_results,
        "best_cell": best,
    }
    g = manifest.read_json("manifest_global") or {}
    g["day28_threshold_gated_4h"] = payload
    manifest.write_json("manifest_global", g)
    print("\n[thr_4h] done")
    return 0


if __name__ == "__main__":
    sys.exit(main())
