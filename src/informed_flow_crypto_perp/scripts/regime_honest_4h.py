"""Phase 2 — adaptive regime detection at 4h horizon (honest, lookahead-free).

User question: 24h-horizon adaptive collapses to ~0 after look-ahead fix.
Does the *4h horizon* (the cost-aware sweet spot from Phase 1 Day 22)
also collapse, or does it survive?

For 4h forward return: lag = shift(4+1=5) — much smaller buffer than 24h
shift(25), so less rolling-IC mass is throwing away.
"""
from __future__ import annotations

import sys

import numpy as np
import pandas as pd
from scipy import stats

from .. import manifest


LAG_FWD_HORIZON = 4  # 4h forward return horizon
TRADE_THRESHOLD_Z = 1.0
LARGE_CAP = {"BTC/USDT:USDT", "ETH/USDT:USDT", "SOL/USDT:USDT", "BNB/USDT:USDT", "XRP/USDT:USDT"}
TARGET_COL = "ret_4h_fwd"
BPY = 2190  # 4h bars per year (8760/4)


def rolling_ic_states_4h(panel_one: pd.DataFrame, window_hours: int, t_threshold: float) -> pd.DataFrame:
    df = panel_one.set_index("ts").sort_index().copy()
    df = df.dropna(subset=["signal_raw", TARGET_COL])
    if len(df) < window_hours + LAG_FWD_HORIZON + 50:
        return pd.DataFrame()

    s = df["signal_raw"].astype(float)
    f = df[TARGET_COL].astype(float)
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
    rolling_ic = (cov / (s_std * f_std)).shift(LAG_FWD_HORIZON + 1)  # shift(5) for 4h horizon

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


def _backtest(panel_one: pd.DataFrame, states: pd.DataFrame) -> pd.DataFrame:
    p = panel_one.merge(states[["ts", "state", "rolling_ic"]], on="ts", how="left")
    p["abs_signal"] = p["signal_raw"].abs()
    p["active"] = (p["abs_signal"] > TRADE_THRESHOLD_Z) & p["state"].isin(["FOLLOW", "FADE"])
    p["trade_dir"] = np.where(
        p["active"] & (p["state"] == "FOLLOW"), -np.sign(p["signal_raw"]),
        np.where(p["active"] & (p["state"] == "FADE"), +np.sign(p["signal_raw"]), 0.0)
    )
    p["pos_pnl"] = p["trade_dir"] * p[TARGET_COL]
    return p


def _sharpe(ret: pd.Series) -> float:
    r = ret.dropna()
    if len(r) < 5 or r.std() == 0:
        return 0.0
    return float(r.mean() / r.std() * np.sqrt(BPY))


def _aggregate_adaptive(panel: pd.DataFrame, window_hours: int, t_threshold: float) -> dict:
    all_pnl = []
    for sym, sub in panel.groupby("symbol"):
        sub2 = sub.reset_index(drop=True)
        states = rolling_ic_states_4h(sub2, window_hours, t_threshold)
        if states.empty:
            continue
        bt = _backtest(sub2, states)
        bt["sym"] = sym
        all_pnl.append(bt[["ts", "sym", "active", "pos_pnl"]])
    if not all_pnl:
        return {"sharpe": 0.0, "n_active_ts": 0}
    df = pd.concat(all_pnl, ignore_index=True)
    df["pos_pnl_active"] = df["pos_pnl"].where(df["active"])
    port = df.dropna(subset=["pos_pnl_active"]).groupby("ts")["pos_pnl_active"].mean()
    return {"sharpe": _sharpe(port), "n_active_ts": int(port.notna().sum())}


def _xs_sort_sharpe(panel: pd.DataFrame, n_q: int = 5) -> float:
    """Cross-section quintile L/S at 4h horizon (no state estimation, lookahead-free by construction)."""
    p = panel.copy()
    if "ts" not in p.columns:
        p = p.reset_index()

    def _q_rank(s: pd.Series) -> pd.Series:
        if s.notna().sum() < n_q:
            return pd.Series([np.nan] * len(s), index=s.index)
        return pd.qcut(s.rank(method="first"), n_q, labels=False).astype("float") + 1

    p["q"] = p.groupby("ts", group_keys=False, sort=False)["signal_raw"].transform(_q_rank)
    daily_ls = p.dropna(subset=["q", TARGET_COL]).groupby(["ts", "q"])[TARGET_COL].mean().unstack("q")
    if n_q not in daily_ls.columns or 1 not in daily_ls.columns:
        return 0.0
    ret = (daily_ls[n_q] - daily_ls[1]).dropna()
    return _sharpe(ret)


def main() -> int:
    panel_path = manifest.REPO_ROOT / "data" / "parquet" / "lt2_panel_stable9.parquet"
    p = pd.read_parquet(panel_path)
    p["ts"] = pd.to_datetime(p["ts"], utc=True)
    print(f"[honest_4h] panel n_rows={len(p):,}, n_symbols={p['symbol'].nunique()}")
    print(f"[honest_4h] horizon = 4h, lag = shift({LAG_FWD_HORIZON+1}) for past-only state estimation")

    # Sensitivity grid
    print(f"\n[honest_4h] hyperparameter sensitivity grid (rolling-window IC, lag=shift(5)):")
    print(f"{'window_d':>9} {'thresh':>7} {'sharpe':>9}  {'n_active':>10}")
    grid_results = []
    for w_days in [30, 60, 90, 120]:
        for thr in [1.0, 1.5, 2.0]:
            res = _aggregate_adaptive(p, window_hours=w_days * 24, t_threshold=thr)
            sh, na = res["sharpe"], res.get("n_active_ts", 0)
            print(f"{w_days:>9} {thr:>7.1f} {sh:>+9.2f}  {na:>10d}")
            grid_results.append({"window_days": w_days, "threshold": thr, "sharpe": sh, "n_active_ts": na})

    # Cross-section sort (lookahead-free by construction)
    xs_sh = _xs_sort_sharpe(p)
    print(f"\n[honest_4h] cross-section sort @4h Sharpe (lookahead-free by construction): {xs_sh:+.2f}")

    # Walk-forward 4-fold under honest spec (60d, 1.5)
    print(f"\n[honest_4h] walk-forward 4-fold under honest spec (60d, t=1.5):")
    ts_sorted = sorted(p["ts"].unique())
    n_ts = len(ts_sorted)
    fold_size = n_ts // 4
    fold_results = []
    for i in range(4):
        start = i * fold_size
        end = (i + 1) * fold_size if i < 3 else n_ts
        ts_min, ts_max = ts_sorted[start], ts_sorted[end - 1]
        sub = p[(p["ts"] >= ts_min) & (p["ts"] <= ts_max)].copy()
        adapt_sh = _aggregate_adaptive(sub, window_hours=60 * 24, t_threshold=1.5)["sharpe"]
        xs_sh_fold = _xs_sort_sharpe(sub)
        period = f"{ts_min.date()}..{ts_max.date()}"
        print(f"  fold {i+1}: {period}  XS={xs_sh_fold:+.2f}  ADAPTIVE={adapt_sh:+.2f}")
        fold_results.append({
            "fold": i + 1, "period": period,
            "xs_sort_sharpe": xs_sh_fold, "adaptive_sharpe": adapt_sh,
        })

    n_pos_xs = sum(1 for f in fold_results if f["xs_sort_sharpe"] > 0)
    n_pos_adapt = sum(1 for f in fold_results if f["adaptive_sharpe"] > 0)
    print(f"  XS positive folds: {n_pos_xs}/4  (mean: {np.mean([f['xs_sort_sharpe'] for f in fold_results]):+.2f})")
    print(f"  ADAPTIVE positive folds: {n_pos_adapt}/4  (mean: {np.mean([f['adaptive_sharpe'] for f in fold_results]):+.2f})")

    # Best honest cell vs cross-section sort vs static cohort
    best_cell = max(grid_results, key=lambda r: r["sharpe"])
    print(f"\n[honest_4h] head-to-head:")
    print(f"  Cross-section sort (no state):       {xs_sh:+.2f}")
    print(f"  Best honest adaptive cell ({best_cell['window_days']}d × {best_cell['threshold']}): {best_cell['sharpe']:+.2f}")
    print(f"  60d × 1.5 honest adaptive (orig spec):  {next(r['sharpe'] for r in grid_results if r['window_days']==60 and r['threshold']==1.5):+.2f}")

    payload = {
        "horizon": "4h",
        "lag_fwd_horizon": LAG_FWD_HORIZON,
        "sensitivity_grid": grid_results,
        "xs_sort_sharpe_4h": xs_sh,
        "walk_forward_honest_60d_1p5": fold_results,
        "best_cell": best_cell,
    }
    g = manifest.read_json("manifest_global") or {}
    g["day28_regime_honest_4h"] = payload
    manifest.write_json("manifest_global", g)
    print("\n[honest_4h] done")
    return 0


if __name__ == "__main__":
    sys.exit(main())
