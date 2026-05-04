"""Phase 2 — adaptive regime detection with honest look-ahead-free spec.

Two fixes vs original regime_switching.py:
  (1) shift(LAG_FWD_HORIZON + 1) on rolling IC, not shift(1) — ensures
      that state at time t only uses (signal_τ, ret_τ→τ+24) for τ ≤ t-25,
      so all return info is strictly in the past at the time the state
      is read.
  (2) Hyperparameter sensitivity grid — window ∈ {30, 60, 90, 120} days,
      |t|-threshold ∈ {1.0, 1.5, 2.0}. Same overall pattern across all
      cells = robust; specific cell winning = potential overfit.

Walk-forward 4-fold inside each cell to also test temporal robustness
under the honest spec.
"""
from __future__ import annotations

import sys

import numpy as np
import pandas as pd
from scipy import stats

from .. import manifest


LAG_FWD_HORIZON = 24  # forward-return horizon = 24h; lag rolling IC by horizon+1
TRADE_THRESHOLD_Z = 1.0
LARGE_CAP = {"BTC/USDT:USDT", "ETH/USDT:USDT", "SOL/USDT:USDT", "BNB/USDT:USDT", "XRP/USDT:USDT"}


def rolling_ic_states_honest(panel_one_symbol: pd.DataFrame, window_hours: int,
                              t_threshold: float, target_col: str = "ret_24h_fwd") -> pd.DataFrame:
    """Past-only rolling IC, properly lagged for the forward-return horizon.

    Key correction: shift by (forward_horizon + 1) so that at time t, the
    state estimate only uses (signal_τ, ret_τ→τ+24) for τ ≤ t-25, i.e. the
    last forward return contributing to the IC is fully observed by t.
    """
    df = panel_one_symbol.set_index("ts").sort_index().copy()
    df = df.dropna(subset=["signal_raw", target_col])
    if len(df) < window_hours + LAG_FWD_HORIZON + 50:
        return pd.DataFrame()

    s = df["signal_raw"].astype(float)
    f = df[target_col].astype(float)
    n = window_hours
    min_obs = max(window_hours // 6, 24)

    s_mean = s.rolling(n, min_periods=min_obs).mean()
    f_mean = f.rolling(n, min_periods=min_obs).mean()
    sf_mean = (s * f).rolling(n, min_periods=min_obs).mean()
    s2_mean = (s * s).rolling(n, min_periods=min_obs).mean()
    f2_mean = (f * f).rolling(n, min_periods=min_obs).mean()

    cov = sf_mean - s_mean * f_mean
    s_std = (s2_mean - s_mean ** 2).clip(lower=1e-12) ** 0.5
    f_std = (f2_mean - f_mean ** 2).clip(lower=1e-12) ** 0.5

    # KEY FIX: shift by forward horizon + 1 so the most-recent return entering
    # the rolling IC is fully observed by the time t state is read.
    rolling_ic = (cov / (s_std * f_std)).shift(LAG_FWD_HORIZON + 1)
    n_eff = (s.rolling(n, min_periods=min_obs).count() - 2).clip(lower=1)
    rolling_t = (rolling_ic * (n_eff ** 0.5) / (1 - rolling_ic ** 2).clip(lower=1e-12) ** 0.5)

    state = pd.Series("NEUTRAL", index=df.index, dtype=object)
    state[(rolling_ic < 0) & (rolling_t.abs() > t_threshold)] = "FOLLOW"
    state[(rolling_ic > 0) & (rolling_t.abs() > t_threshold)] = "FADE"

    return pd.DataFrame({
        "rolling_ic": rolling_ic,
        "rolling_t": rolling_t,
        "state": state,
    }).reset_index()


def _backtest(panel_one: pd.DataFrame, states: pd.DataFrame, target_col: str = "ret_24h_fwd") -> pd.DataFrame:
    p = panel_one.merge(states[["ts", "state", "rolling_ic"]], on="ts", how="left")
    p["abs_signal"] = p["signal_raw"].abs()
    p["active"] = (p["abs_signal"] > TRADE_THRESHOLD_Z) & p["state"].isin(["FOLLOW", "FADE"])
    p["trade_dir"] = np.where(
        p["active"] & (p["state"] == "FOLLOW"), -np.sign(p["signal_raw"]),
        np.where(p["active"] & (p["state"] == "FADE"), +np.sign(p["signal_raw"]), 0.0)
    )
    p["pos_pnl"] = p["trade_dir"] * p[target_col]
    return p


def _sharpe(ret: pd.Series, bpy: int = 365) -> float:
    r = ret.dropna()
    if len(r) < 5 or r.std() == 0:
        return 0.0
    return float(r.mean() / r.std() * np.sqrt(bpy))


def _aggregate_adaptive(panel: pd.DataFrame, window_hours: int, t_threshold: float) -> dict:
    """Run honest adaptive on full panel, return aggregate Sharpe + per-symbol."""
    all_pnl = []
    per_sym = {}
    for sym, sub in panel.groupby("symbol"):
        sub2 = sub.reset_index(drop=True)
        states = rolling_ic_states_honest(sub2, window_hours, t_threshold)
        if states.empty:
            continue
        bt = _backtest(sub2, states)
        port = bt.groupby("ts").apply(lambda g: g.loc[g["active"], "pos_pnl"].mean() if g["active"].any() else 0.0)
        per_sym[sym] = {"sharpe": _sharpe(port), "n_active_ts": int(port.notna().sum()),
                        "state_dist": states["state"].value_counts(normalize=True).to_dict()}
        bt["sym"] = sym
        all_pnl.append(bt[["ts", "sym", "active", "pos_pnl"]])

    if not all_pnl:
        return {"sharpe": 0.0, "n_active_ts": 0}

    df = pd.concat(all_pnl, ignore_index=True)
    df["pos_pnl_active"] = df["pos_pnl"].where(df["active"])
    port = df.dropna(subset=["pos_pnl_active"]).groupby("ts")["pos_pnl_active"].mean()
    return {
        "sharpe": _sharpe(port),
        "n_active_ts": int(port.notna().sum()),
        "per_symbol": per_sym,
    }


def main() -> int:
    panel_path = manifest.REPO_ROOT / "data" / "parquet" / "lt2_panel_stable9.parquet"
    p = pd.read_parquet(panel_path)
    p["ts"] = pd.to_datetime(p["ts"], utc=True)
    print(f"[honest] panel n_rows={len(p):,}, n_symbols={p['symbol'].nunique()}")

    # ───── Sensitivity grid ─────
    windows_days = [30, 60, 90, 120]
    thresholds = [1.0, 1.5, 2.0]

    print(f"\n[honest] hyperparameter sensitivity grid (rolling-window IC adaptive, lag=shift({LAG_FWD_HORIZON+1})):")
    print(f"{'window_d':>9} {'thresh':>7} {'sharpe':>9}  {'n_active_ts':>13}")
    grid_results = []
    for w_days in windows_days:
        for thr in thresholds:
            res = _aggregate_adaptive(p, window_hours=w_days * 24, t_threshold=thr)
            sh, na = res["sharpe"], res.get("n_active_ts", 0)
            print(f"{w_days:>9} {thr:>7.1f} {sh:>+9.2f}  {na:>13d}")
            grid_results.append({"window_days": w_days, "threshold": thr, "sharpe": sh, "n_active_ts": na})

    # Pick the original spec (60d, 1.5) for fair comparison vs original
    print(f"\n[honest] head-to-head with the original (look-ahead-biased) implementation:")
    print(f"{'spec':<30}  {'sharpe':>9}")
    print(f"{'original (shift(1), 60d, 1.5)':<30}  {'+1.35':>9}    [from prior run]")
    orig_match = next((r for r in grid_results if r["window_days"] == 60 and r["threshold"] == 1.5), None)
    if orig_match:
        print(f"{'honest (shift(25), 60d, 1.5)':<30}  {orig_match['sharpe']:>+9.2f}    [this run]")
        delta = orig_match["sharpe"] - 1.35
        print(f"{'Δ (honest - original)':<30}  {delta:>+9.2f}")
        if abs(delta) < 0.20:
            print(f"  → look-ahead bias was small (<0.20 Sharpe drag) — adaptive result holds")
        else:
            print(f"  → look-ahead bias was material — original Sharpe was inflated by {-delta:+.2f}")

    # ───── Adaptive walk-forward 4-fold under honest spec ─────
    print(f"\n[honest] walk-forward 4-fold under honest spec (60d, 1.5):")
    ts_sorted = sorted(p["ts"].unique())
    n_ts = len(ts_sorted)
    fold_size = n_ts // 4
    fold_results = []
    for i in range(4):
        start = i * fold_size
        end = (i + 1) * fold_size if i < 3 else n_ts
        ts_min, ts_max = ts_sorted[start], ts_sorted[end - 1]
        sub = p[(p["ts"] >= ts_min) & (p["ts"] <= ts_max)].copy()
        res = _aggregate_adaptive(sub, window_hours=60 * 24, t_threshold=1.5)
        sh = res["sharpe"]
        period = f"{ts_min.date()}..{ts_max.date()}"
        print(f"  fold {i+1}: {period}  honest_adaptive_sharpe={sh:+.2f}")
        fold_results.append({"fold": i + 1, "period": period, "sharpe": sh})

    n_pos = sum(1 for f in fold_results if f["sharpe"] > 0)
    mean_sh = np.mean([f["sharpe"] for f in fold_results])
    print(f"  positive folds: {n_pos}/4   mean fold Sharpe: {mean_sh:+.2f}")

    payload = {
        "lag_fwd_horizon_used": LAG_FWD_HORIZON,
        "trade_threshold_z": TRADE_THRESHOLD_Z,
        "sensitivity_grid": grid_results,
        "walk_forward_honest_60d_1p5": fold_results,
        "wf_n_positive": n_pos,
        "wf_mean_sharpe": float(mean_sh),
    }
    g = manifest.read_json("manifest_global") or {}
    g["day28_regime_honest"] = payload
    manifest.write_json("manifest_global", g)
    print("\n[honest] done")
    return 0


if __name__ == "__main__":
    sys.exit(main())
