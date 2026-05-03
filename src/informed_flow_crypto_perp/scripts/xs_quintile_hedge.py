"""Day 13 — cross-section quintile rank + market-neutral hedge.

Strategy:
  At each ts, rank symbols by signal_gated value (most-negative = top
  short candidate; most-positive = top long candidate — but recall the
  signal convention in ls_ratio.py is `-zscore`, with negative IC =
  follow-the-crowd works, so we trade `-sign(signal)` = `sign(-signal)`).

  Quintile portfolio:
    Q5 (highest signal_gated)  -> SHORT  (because signal points wrong way)
    Q1 (lowest signal_gated)   -> LONG
  Each ts must have ≥ 5 symbols with signal_gated to form a quintile.

  Market-neutral hedge:
    L/S leg: Q1 long − Q5 short, equal-weighted.
    Optional BTC-dominance overlay or universe-wide market-mean subtract.
    We compute *both* (a) raw L/S (already xs-neutral by construction)
    and (b) hedged-against-universe-mean (subtract `market` factor).

Output: data/parquet/xs_returns.parquet
  - ts, n_eligible, q1_long_ret, q5_short_ret, ls_ret, ls_ret_hedged
"""
from __future__ import annotations

import sys

import numpy as np
import pandas as pd

from .. import manifest


N_QUINTILES = 5


def _quintile_rank(s: pd.Series) -> pd.Series:
    """Equal-frequency quintile (1..5). NaN when too few obs."""
    if s.notna().sum() < N_QUINTILES:
        return pd.Series([np.nan] * len(s), index=s.index)
    return pd.qcut(s.rank(method="first"), N_QUINTILES, labels=False) + 1


def main() -> int:
    panel_path = manifest.REPO_ROOT / "data" / "parquet" / "lt1_panel.parquet"
    p = pd.read_parquet(panel_path)
    p["ts"] = pd.to_datetime(p["ts"], utc=True)

    # Quintile rank within each ts
    p["xs_quintile"] = p.groupby("ts", group_keys=False)["signal_gated"].transform(_quintile_rank)

    # Drop ts where < 5 symbols
    n_per_ts = p.groupby("ts").size()
    valid_ts = n_per_ts[n_per_ts >= N_QUINTILES].index
    p = p[p["ts"].isin(valid_ts)].copy()
    print(f"[xs] {len(valid_ts)} timestamps with ≥ {N_QUINTILES} eligible symbols")

    # Per-ts portfolio returns at 24h horizon
    # SIGN CORRECTION (post user-feedback 2026-05-03): cross-sectional alpha
    # has POSITIVE IC under -zscore convention, opposite of BTC TS IC.
    # Same fade-the-crowd mechanism manifests inversely cross-section.
    # Therefore: Q5 (signal HIGH = top-traders SHORT) → LONG (that asset
    # outperforms cross-sectionally); Q1 (signal LOW = top-traders LONG) → SHORT.
    def _portfolio(g: pd.DataFrame) -> pd.Series:
        q5_long = g.loc[g["xs_quintile"] == N_QUINTILES, "ret_24h_fwd"]
        q1_short = g.loc[g["xs_quintile"] == 1, "ret_24h_fwd"]
        market = g["ret_24h_fwd"].mean()
        return pd.Series({
            "n_eligible": len(g),
            "q5_long_ret": q5_long.mean() if len(q5_long) else np.nan,
            "q1_short_ret": q1_short.mean() if len(q1_short) else np.nan,
            "market_ret": market,
        })

    xs = p.groupby("ts").apply(_portfolio).reset_index()
    # Long-short returns: long Q5, short Q1 (sign-corrected per cross-sectional convention)
    xs["ls_ret"] = xs["q5_long_ret"] - xs["q1_short_ret"]
    xs["ls_ret_hedged"] = xs["ls_ret"] - 0  # L-S is already market-mean-neutral
    # BTC-dominance overlay would be another column if we want a separate hedge; skip in dry-run

    out_path = manifest.REPO_ROOT / "data" / "parquet" / "xs_returns.parquet"
    xs.to_parquet(out_path, index=False)
    print(f"[xs] wrote {out_path.name}, n={len(xs)} timestamps")

    # Summary stats — Sharpe ratio, mean, win rate
    valid = xs.dropna(subset=["ls_ret"])
    if len(valid) < 30:
        print(f"[xs] too few valid returns ({len(valid)}) for stats")
        return 1

    bars_per_year = 365 * 24  # if returns are 24h fwd, annualize by sqrt(N) where N = bars/year/24
    # ret_24h_fwd is one return per hour — overlapping. For headline Sharpe we
    # use the non-overlapping resample (one return per day = 24h apart).
    daily = valid.set_index("ts").resample("24h").first().dropna(subset=["ls_ret"])
    daily_mean = daily["ls_ret"].mean()
    daily_std = daily["ls_ret"].std()
    annualized_sharpe = (daily_mean / daily_std) * np.sqrt(365) if daily_std > 0 else 0.0

    summary = {
        "n_ts_total": int(len(xs)),
        "n_ts_valid": int(len(valid)),
        "n_daily_resampled": int(len(daily)),
        "ls_ret_mean_per_24h": float(valid["ls_ret"].mean()),
        "ls_ret_std_per_24h": float(valid["ls_ret"].std()),
        "ls_daily_resample_mean": float(daily_mean),
        "ls_daily_resample_std": float(daily_std),
        "ls_annualized_sharpe_daily_resample": float(annualized_sharpe),
        "ls_win_rate_24h_overlap": float((valid["ls_ret"] > 0).mean()),
        "ls_win_rate_daily_resample": float((daily["ls_ret"] > 0).mean()),
        "q5_long_mean_24h_overlap": float(valid["q5_long_ret"].mean()),
        "q1_short_mean_24h_overlap": float(valid["q1_short_ret"].mean()),
        "market_mean_24h_overlap": float(valid["market_ret"].mean()),
        "sign_convention": "Q5 (signal HIGH = top-trader SHORT) LONG, Q1 (signal LOW = top-trader LONG) SHORT — cross-sectional fade-the-crowd",
    }
    print("\n[xs] L/S portfolio summary:")
    for k, v in summary.items():
        print(f"  {k}: {v}")

    g = manifest.read_json("manifest_global") or {}
    g["day13_xs_summary"] = summary
    manifest.write_json("manifest_global", g)
    manifest.mark_task_done("day13_xs_quintile_hedge")
    return 0


if __name__ == "__main__":
    sys.exit(main())
