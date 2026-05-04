"""Phase 2 Day 28+ — Adaptive regime walk-forward decomposition.

User question: cross-section sort walk-forward shows fold 1 = -1.61
(loss). Does the *adaptive* regime detection survive the same fold-1
period, or does it also fail under that regime?

Decomposes the same 4-fold split as rigor_pass:
  fold 1: 2021-12-01 → 2023-09-06
  fold 2: 2023-09-06 → 2024-07-26
  fold 3: 2024-07-26 → 2025-06-14
  fold 4: 2025-06-14 → 2026-05-03

Per fold, computes:
  (a) cross-section sort Sharpe (Phase 1 baseline) — already known
  (b) static cohort Sharpe (large=FOLLOW, mid=FADE forever)
  (c) adaptive rolling-window-IC Sharpe (per-coin per-time state)

Comparison reveals whether GARCH-style adaptation actually helps survive
the bad regime in fold 1.
"""
from __future__ import annotations

import sys
import time

import numpy as np
import pandas as pd
from scipy import stats

from .. import manifest
from .regime_switching import (
    rolling_ic_states, _backtest_state_strategy, _portfolio_returns,
    _annualized_sharpe, ROLLING_WINDOW_HOURS, ROLLING_MIN_OBS,
    SIG_T_THRESHOLD, TRADE_THRESHOLD_Z, LARGE_CAP,
)


N_FOLDS = 4


def _ls_returns(panel: pd.DataFrame, target_col: str = "ret_24h_fwd", n_q: int = 5) -> pd.Series:
    p = panel.copy()
    if "ts" not in p.columns:
        p = p.reset_index()

    def _q_rank(s: pd.Series) -> pd.Series:
        if s.notna().sum() < n_q:
            return pd.Series([np.nan] * len(s), index=s.index)
        return pd.qcut(s.rank(method="first"), n_q, labels=False).astype("float") + 1

    p["q"] = p.groupby("ts", group_keys=False, sort=False)["signal_raw"].transform(_q_rank)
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


def _xs_sort_sharpe(panel: pd.DataFrame, target_col: str = "ret_24h_fwd", bpy: int = 365) -> float:
    """Cross-section quintile L/S Sharpe."""
    ls = _ls_returns(panel, target_col)
    return _annualized_sharpe(ls, bpy)


def _static_cohort_sharpe(panel: pd.DataFrame, target_col: str = "ret_24h_fwd", bpy: int = 365) -> float:
    """Per-coin static cohort label (large=FOLLOW, mid=FADE)."""
    rows = []
    for sym, sub in panel.groupby("symbol"):
        cohort_dir = -1 if sym in LARGE_CAP else +1
        sub2 = sub.copy()
        sub2["abs_signal"] = sub2["signal_raw"].abs()
        sub2["active"] = sub2["abs_signal"] > TRADE_THRESHOLD_Z
        sub2["trade_dir"] = np.where(sub2["active"], cohort_dir * np.sign(sub2["signal_raw"]), 0.0)
        sub2["pos_pnl"] = sub2["trade_dir"] * sub2[target_col]
        rows.append(sub2[["ts", "symbol", "active", "pos_pnl"]])
    df = pd.concat(rows, ignore_index=True)
    df["pos_pnl_active"] = df["pos_pnl"].where(df["active"])
    port = df.dropna(subset=["pos_pnl_active"]).groupby("ts")["pos_pnl_active"].mean()
    return _annualized_sharpe(port, bpy)


def _adaptive_sharpe(panel: pd.DataFrame, target_col: str = "ret_24h_fwd", bpy: int = 365) -> dict:
    """Adaptive rolling-window-IC state per coin, then aggregate equal-weight portfolio."""
    all_pnl = []
    state_distros = {}
    n_changes_total = 0
    for sym, sub in panel.groupby("symbol"):
        sub2 = sub.reset_index(drop=True).copy()
        states = rolling_ic_states(sub2, target_col=target_col)
        if states.empty:
            continue
        bt = _backtest_state_strategy(sub2, states, target_col=target_col)
        bt["sym"] = sym
        all_pnl.append(bt[["ts", "sym", "active", "pos_pnl"]])
        state_seq = states["state"].values
        state_distros[sym] = pd.Series(state_seq).value_counts(normalize=True).to_dict()
        n_changes_total += int((state_seq[1:] != state_seq[:-1]).sum())

    if not all_pnl:
        return {"sharpe": 0.0, "n_active_ts": 0}

    df = pd.concat(all_pnl, ignore_index=True)
    df["pos_pnl_active"] = df["pos_pnl"].where(df["active"])
    port = df.dropna(subset=["pos_pnl_active"]).groupby("ts")["pos_pnl_active"].mean()
    return {
        "sharpe": _annualized_sharpe(port, bpy),
        "n_active_ts": int(port.notna().sum()),
        "n_state_changes_total": n_changes_total,
        "avg_state_dist": (
            pd.DataFrame(state_distros).T.mean().to_dict()
            if state_distros else {}
        ),
    }


def main() -> int:
    panel_path = manifest.REPO_ROOT / "data" / "parquet" / "lt2_panel_stable9.parquet"
    p = pd.read_parquet(panel_path)
    p["ts"] = pd.to_datetime(p["ts"], utc=True)
    print(f"[adaptive_wf] panel n_rows={len(p):,} n_ts={p['ts'].nunique():,} n_symbols={p['symbol'].nunique()}")
    print(f"[adaptive_wf] window: {p['ts'].min()} → {p['ts'].max()}")

    # 4-fold time-based split — same as rigor_pass walk-forward
    ts_sorted = sorted(p["ts"].unique())
    n_ts = len(ts_sorted)
    fold_size = n_ts // N_FOLDS
    folds = []
    for i in range(N_FOLDS):
        start = i * fold_size
        end = (i + 1) * fold_size if i < N_FOLDS - 1 else n_ts
        ts_min, ts_max = ts_sorted[start], ts_sorted[end - 1]
        folds.append((i + 1, ts_min, ts_max))

    print(f"\n[adaptive_wf] 4 folds at 24h horizon:")
    print(f"  {'fold':>4}  {'period':<35}  {'XS sort':>9}  {'Static':>8}  {'Adaptive':>10}  {'Δ adapt-static':>15}  {'state changes':>14}")

    fold_results = []
    for i, ts_min, ts_max in folds:
        sub = p[(p["ts"] >= ts_min) & (p["ts"] <= ts_max)].copy()
        if len(sub) < 100:
            continue
        xs_sh = _xs_sort_sharpe(sub)
        static_sh = _static_cohort_sharpe(sub)
        adapt = _adaptive_sharpe(sub)
        adapt_sh = adapt["sharpe"]
        delta = adapt_sh - static_sh
        period = f"{ts_min.date()}..{ts_max.date()}"
        print(f"  {i:>4}  {period:<35}  {xs_sh:>+9.2f}  {static_sh:>+8.2f}  {adapt_sh:>+10.2f}  {delta:>+15.2f}  {adapt['n_state_changes_total']:>14d}")
        fold_results.append({
            "fold": i, "ts_min": str(ts_min), "ts_max": str(ts_max),
            "xs_sort_sharpe": xs_sh,
            "static_cohort_sharpe": static_sh,
            "adaptive_sharpe": adapt_sh,
            "adaptive_n_active_ts": adapt["n_active_ts"],
            "adaptive_n_state_changes": adapt["n_state_changes_total"],
            "delta_adaptive_minus_static": delta,
        })

    # Summary
    print(f"\n[adaptive_wf] head-to-head summary:")
    df = pd.DataFrame(fold_results)
    print(f"  XS sort positive folds:    {(df['xs_sort_sharpe'] > 0).sum()}/4")
    print(f"  Static cohort positive folds: {(df['static_cohort_sharpe'] > 0).sum()}/4")
    print(f"  Adaptive positive folds:    {(df['adaptive_sharpe'] > 0).sum()}/4")
    print(f"  XS sort mean fold Sharpe:    {df['xs_sort_sharpe'].mean():+.2f}")
    print(f"  Static cohort mean fold Sharpe: {df['static_cohort_sharpe'].mean():+.2f}")
    print(f"  Adaptive mean fold Sharpe:    {df['adaptive_sharpe'].mean():+.2f}")

    payload = {
        "n_folds": N_FOLDS,
        "rolling_window_hours": ROLLING_WINDOW_HOURS,
        "fold_results": fold_results,
        "summary": {
            "xs_sort_n_positive": int((df['xs_sort_sharpe'] > 0).sum()),
            "static_cohort_n_positive": int((df['static_cohort_sharpe'] > 0).sum()),
            "adaptive_n_positive": int((df['adaptive_sharpe'] > 0).sum()),
            "xs_sort_mean_fold_sharpe": float(df['xs_sort_sharpe'].mean()),
            "static_cohort_mean_fold_sharpe": float(df['static_cohort_sharpe'].mean()),
            "adaptive_mean_fold_sharpe": float(df['adaptive_sharpe'].mean()),
        },
    }
    g = manifest.read_json("manifest_global") or {}
    g["day28_adaptive_walkforward"] = payload
    manifest.write_json("manifest_global", g)
    print("\n[adaptive_wf] done")
    return 0


if __name__ == "__main__":
    sys.exit(main())
