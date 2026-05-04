"""Phase 2 — complete the 4h cross-section sort honest measurements.

Already measured (regime_honest_4h.py output):
  - Aggregate Sharpe: +0.94
  - Walk-forward 4-fold: -1.29 / +0.85 / +0.86 / +2.84 (3/4 pos, mean +0.81)

Still missing (this script):
  - Newey-West HAC t-stat (lag=4)
  - OOS hold-out: train 2021-12 → 2024-12, OOS 2025-01 → 2026-05
  - Realistic-cost net Sharpe on multi-year (rotation × 30bp/rebal × 2190 rebal/yr)
  - Block-null permutation @4h (smaller n_perm for speed; cross-section
    sort has no state estimation so look-ahead bias is structurally absent)
"""
from __future__ import annotations

import sys
import time

import numpy as np
import pandas as pd
import statsmodels.api as sm
from scipy import stats

from .. import manifest


N_BLOCK_PERM = 100  # block-null perm count
RNG_SEED = 42
TARGET_COL = "ret_4h_fwd"
BPY = 2190
N_Q = 5
COST_BP_PER_REBAL = 30  # 6 slots × 50% rotation × 10bp RT


def _ls_returns(panel: pd.DataFrame) -> pd.Series:
    p = panel.copy()
    if "ts" not in p.columns:
        p = p.reset_index()

    def _q_rank(s: pd.Series) -> pd.Series:
        if s.notna().sum() < N_Q:
            return pd.Series([np.nan] * len(s), index=s.index)
        return pd.qcut(s.rank(method="first"), N_Q, labels=False).astype("float") + 1

    p["q"] = p.groupby("ts", group_keys=False, sort=False)["signal_raw"].transform(_q_rank)
    daily = p.dropna(subset=["q", TARGET_COL]).groupby(["ts", "q"])[TARGET_COL].mean().unstack("q")
    if N_Q not in daily.columns or 1 not in daily.columns:
        return pd.Series(dtype=float)
    s = (daily[N_Q] - daily[1]).dropna()
    s.index = pd.to_datetime(s.index, utc=True)
    return s


def _sharpe(ret: pd.Series) -> float:
    r = ret.dropna()
    if len(r) < 5 or r.std() == 0:
        return 0.0
    return float(r.mean() / r.std() * np.sqrt(BPY))


def _measure_turnover(panel: pd.DataFrame) -> float:
    """Average rotation rate of (Q1+Q5) symbol set per period."""
    p = panel.copy()
    if "ts" not in p.columns:
        p = p.reset_index()

    def _q_rank(s: pd.Series) -> pd.Series:
        if s.notna().sum() < N_Q:
            return pd.Series([np.nan] * len(s), index=s.index)
        return pd.qcut(s.rank(method="first"), N_Q, labels=False).astype("float") + 1

    p["q"] = p.groupby("ts", group_keys=False, sort=False)["signal_raw"].transform(_q_rank)
    long_short = p[p["q"].isin([1, N_Q])].dropna(subset=["q"])
    sets_per_ts = long_short.groupby("ts").apply(
        lambda g: frozenset(zip(g["symbol"], g["q"].astype(int)))
    ).sort_index()
    if len(sets_per_ts) < 2:
        return 1.0
    rotations = []
    prev = None
    for s in sets_per_ts:
        if prev is not None:
            n_total = len(prev | s)
            n_unchanged = len(prev & s)
            rotations.append(1 - (n_unchanged / max(n_total, 1)))
        prev = s
    return float(np.mean(rotations)) if rotations else 1.0


def _newey_west(ret: pd.Series, lag: int) -> dict:
    y = ret.dropna().values
    if len(y) < lag + 5:
        return {}
    X = np.ones_like(y).reshape(-1, 1)
    res = sm.OLS(y, X).fit(cov_type="HAC", cov_kwds={"maxlags": lag})
    return {"n": int(len(y)), "mean": float(res.params[0]),
            "se_hac": float(res.bse[0]), "t_hac": float(res.tvalues[0]),
            "p_hac": float(res.pvalues[0])}


def _block_perm(panel: pd.DataFrame, block_h: int = 4, n_perm: int = N_BLOCK_PERM) -> dict:
    rng = np.random.default_rng(RNG_SEED)
    p = panel.copy()
    if "ts" not in p.columns:
        p = p.reset_index()
    p = p.sort_values(["symbol", "ts"]).reset_index(drop=True)

    obs_sharpe = _sharpe(_ls_returns(p))
    nulls = []
    sym_groups = {sym: g.index.values for sym, g in p.groupby("symbol")}
    target_arr = p[TARGET_COL].values.copy()
    t0 = time.time()
    for k in range(n_perm):
        new_arr = target_arr.copy()
        for sym, idx in sym_groups.items():
            r = new_arr[idx]
            n = len(r)
            n_blocks = n // block_h
            if n_blocks < 2:
                continue
            full_len = n_blocks * block_h
            blocks = r[:full_len].reshape(n_blocks, block_h)
            order = rng.permutation(n_blocks)
            new_arr[idx[:full_len]] = blocks[order].flatten()
        p2 = p.copy()
        p2[TARGET_COL] = new_arr
        ls = _ls_returns(p2)
        if len(ls) > 5:
            nulls.append(_sharpe(ls))
        if (k + 1) % 25 == 0:
            print(f"    perm {k+1}/{n_perm}  elapsed={time.time()-t0:.0f}s  null_median={np.median(nulls):+.2f}")
    arr = np.array(nulls)
    return {
        "n_perm": len(nulls),
        "block_h": block_h,
        "obs_sharpe": float(obs_sharpe),
        "null_mean": float(arr.mean()) if len(arr) else np.nan,
        "null_std": float(arr.std()) if len(arr) else np.nan,
        "null_p95": float(np.quantile(arr, 0.95)) if len(arr) else np.nan,
        "p_one_sided_geq": float((arr >= obs_sharpe).mean()) if len(arr) else np.nan,
    }


def main() -> int:
    panel_path = manifest.REPO_ROOT / "data" / "parquet" / "lt2_panel_stable9.parquet"
    p = pd.read_parquet(panel_path)
    p["ts"] = pd.to_datetime(p["ts"], utc=True)
    print(f"[xs_4h] panel n_rows={len(p):,}, n_symbols={p['symbol'].nunique()}")
    print(f"[xs_4h] horizon = 4h, BPY = {BPY}")

    ls = _ls_returns(p)
    sharpe = _sharpe(ls)
    print(f"\n[xs_4h] aggregate cross-section sort Sharpe @4h: {sharpe:+.3f}  (n_obs={len(ls):,})")

    # Newey-West HAC
    nw = _newey_west(ls, lag=4)
    print(f"[xs_4h] Newey-West HAC (lag=4): t={nw['t_hac']:+.2f}, p={nw['p_hac']:.4g}, n={nw['n']:,}")

    # OOS hold-out
    print(f"\n[xs_4h] OOS hold-out (train 2021-12 → 2024-12; OOS 2025-01 → 2026-05):")
    oos_start = pd.Timestamp("2025-01-01", tz="UTC")
    train = p[p["ts"] < oos_start]
    oos = p[p["ts"] >= oos_start]
    train_sh = _sharpe(_ls_returns(train))
    oos_sh = _sharpe(_ls_returns(oos))
    print(f"  train: n_rows={len(train):,}  Sharpe={train_sh:+.2f}")
    print(f"  OOS:   n_rows={len(oos):,}  Sharpe={oos_sh:+.2f}")
    print(f"  ratio (OOS/train): {oos_sh/train_sh if abs(train_sh) > 0.01 else float('nan'):+.2f}")

    # Realistic-cost net Sharpe
    print(f"\n[xs_4h] cost-aware analysis (multi-year):")
    rot = _measure_turnover(p)
    cost_per_rebal_bp = 6 * 10 * rot  # 6 slots × 10bp RT × rotation
    cost_per_yr_bp = cost_per_rebal_bp * BPY
    cost_per_period_frac = cost_per_rebal_bp / 1e4
    ls_net = ls - cost_per_period_frac
    net_sh = _sharpe(ls_net)
    gross_ann_bp = float(ls.mean() * BPY * 1e4)
    net_ann_bp = float(ls_net.mean() * BPY * 1e4)
    print(f"  rotation rate: {rot:.3f}")
    print(f"  cost per rebal: {cost_per_rebal_bp:.1f} bp")
    print(f"  cost per year: {cost_per_yr_bp:.0f} bp ({cost_per_yr_bp/100:.1f}%)")
    print(f"  gross ann return: {gross_ann_bp:+.0f} bp ({gross_ann_bp/100:+.1f}%)")
    print(f"  net ann return:   {net_ann_bp:+.0f} bp ({net_ann_bp/100:+.1f}%)")
    print(f"  gross Sharpe: {sharpe:+.2f}")
    print(f"  NET Sharpe:   {net_sh:+.2f}")

    # Block-null permutation
    print(f"\n[xs_4h] block-null permutation (block=4h, {N_BLOCK_PERM} perm)...")
    bp = _block_perm(p)
    print(f"  obs={bp['obs_sharpe']:+.2f}  null mean={bp['null_mean']:+.2f}  null std={bp['null_std']:.2f}  null p95={bp['null_p95']:+.2f}")
    print(f"  block-null p (one-sided ≥): {bp['p_one_sided_geq']:.4g}  -> {'PASS' if bp['p_one_sided_geq'] < 0.05 else 'FAIL'}")

    payload = {
        "horizon": "4h",
        "aggregate_sharpe": sharpe,
        "newey_west": nw,
        "oos_holdout": {"train_sharpe": train_sh, "oos_sharpe": oos_sh},
        "cost_aware": {
            "rotation_rate": rot,
            "cost_per_rebal_bp": cost_per_rebal_bp,
            "cost_per_yr_bp": cost_per_yr_bp,
            "gross_sharpe": sharpe,
            "net_sharpe": net_sh,
            "gross_ann_bp": gross_ann_bp,
            "net_ann_bp": net_ann_bp,
        },
        "block_null": bp,
    }
    g = manifest.read_json("manifest_global") or {}
    g["day24_xs_4h_complete"] = payload
    manifest.write_json("manifest_global", g)
    print("\n[xs_4h] done")
    return 0


if __name__ == "__main__":
    sys.exit(main())
