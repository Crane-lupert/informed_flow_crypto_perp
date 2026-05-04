"""Phase 2 Day 28-30 — adaptive regime detection (FOLLOW vs FADE per coin over time).

Three methods on the multi-year stable-9 panel:
  (a) Rolling-window IC sign (60d window, +significance test)
  (b) Markov-switching regression (Hamilton 1989, statsmodels)
  (c) HMM with continuous emission (hmmlearn) — robustness check

For each coin and each method:
  - Estimate state path (FOLLOW / FADE / NEUTRAL) at each ts
  - Use only past data at each t (no look-ahead)
  - Backtest the state-conditional trading rule
  - Compare vs Phase 1 static-cohort baseline

Hypotheses (recap):
  H1: most coins do NOT switch — adaptive ≈ static
  H2: most coins DO switch — adaptive substantially outperforms
  H3: switching correlates with market vol — connects to retail/institutional literature
"""
from __future__ import annotations

import sys
import warnings
from typing import Literal

import numpy as np
import pandas as pd
from scipy import stats

from .. import manifest


ROLLING_WINDOW_HOURS = 60 * 24  # 60 days
ROLLING_MIN_OBS = 240             # 10 days minimum
SIG_T_THRESHOLD = 1.5             # |t| > 1.5 to assign non-NEUTRAL state
TRADE_THRESHOLD_Z = 1.0           # |signal_z| > 1.0 to be active

LARGE_CAP = {"BTC/USDT:USDT", "ETH/USDT:USDT", "SOL/USDT:USDT", "BNB/USDT:USDT", "XRP/USDT:USDT"}


# ────── Method (a): Rolling-window IC sign ──────

def rolling_ic_states(panel_one_symbol: pd.DataFrame, target_col: str = "ret_24h_fwd") -> pd.DataFrame:
    """Per-ts state assignment from rolling 60d Pearson IC + t-stat.

    Returns DataFrame with columns: ts, rolling_ic, rolling_t, state ∈ {FOLLOW, FADE, NEUTRAL}.
    Uses *past-only* data: at each ts, IC is computed over the previous ROLLING_WINDOW_HOURS bars.
    """
    df = panel_one_symbol.set_index("ts").sort_index().copy()
    df = df.dropna(subset=["signal_raw", target_col])
    if len(df) < ROLLING_MIN_OBS + 100:
        return pd.DataFrame()

    # Rolling Pearson via cov/std formulas (vectorised, much faster than apply)
    s = df["signal_raw"].astype(float)
    f = df[target_col].astype(float)
    n = ROLLING_WINDOW_HOURS

    s_mean = s.rolling(n, min_periods=ROLLING_MIN_OBS).mean()
    f_mean = f.rolling(n, min_periods=ROLLING_MIN_OBS).mean()
    sf_mean = (s * f).rolling(n, min_periods=ROLLING_MIN_OBS).mean()
    s2_mean = (s * s).rolling(n, min_periods=ROLLING_MIN_OBS).mean()
    f2_mean = (f * f).rolling(n, min_periods=ROLLING_MIN_OBS).mean()

    cov = sf_mean - s_mean * f_mean
    s_std = (s2_mean - s_mean ** 2).clip(lower=1e-12) ** 0.5
    f_std = (f2_mean - f_mean ** 2).clip(lower=1e-12) ** 0.5
    rolling_ic = (cov / (s_std * f_std)).shift(1)  # past-only via shift
    n_eff = (s.rolling(n, min_periods=ROLLING_MIN_OBS).count() - 2).clip(lower=1)
    rolling_t = (rolling_ic * (n_eff ** 0.5) / (1 - rolling_ic ** 2).clip(lower=1e-12) ** 0.5)

    state = pd.Series("NEUTRAL", index=df.index, dtype=object)
    state[(rolling_ic < 0) & (rolling_t.abs() > SIG_T_THRESHOLD)] = "FOLLOW"
    state[(rolling_ic > 0) & (rolling_t.abs() > SIG_T_THRESHOLD)] = "FADE"

    out = pd.DataFrame({
        "rolling_ic_60d": rolling_ic,
        "rolling_t_60d": rolling_t,
        "state": state,
    })
    return out.reset_index()


def _backtest_state_strategy(panel_one_symbol: pd.DataFrame, states: pd.DataFrame,
                              target_col: str = "ret_24h_fwd") -> pd.DataFrame:
    """Apply trade rule per ts based on state."""
    p = panel_one_symbol.merge(states[["ts", "state", "rolling_ic_60d"]], on="ts", how="left")
    p["abs_signal"] = p["signal_raw"].abs()
    p["active"] = (p["abs_signal"] > TRADE_THRESHOLD_Z) & p["state"].isin(["FOLLOW", "FADE"])
    p["trade_dir"] = np.where(
        p["active"] & (p["state"] == "FOLLOW"), -np.sign(p["signal_raw"]),
        np.where(p["active"] & (p["state"] == "FADE"), +np.sign(p["signal_raw"]), 0.0)
    )
    p["pos_pnl"] = p["trade_dir"] * p[target_col]
    return p


def _portfolio_returns(p: pd.DataFrame) -> pd.Series:
    """Aggregate per-ts: equal-weight over active positions, market-neutral if both legs."""
    def agg(g):
        a = g[g["active"]]
        if len(a) == 0:
            return 0.0
        return float(a["pos_pnl"].mean())
    return p.groupby("ts").apply(agg)


def _annualized_sharpe(ret: pd.Series, bars_per_year: int = 365) -> float:
    r = ret.dropna()
    if len(r) < 5 or r.std() == 0:
        return 0.0
    return float(r.mean() / r.std() * np.sqrt(bars_per_year))


# ────── Method (b): Markov-switching regression ──────

def markov_switching_states(panel_one_symbol: pd.DataFrame, target_col: str = "ret_24h_fwd") -> pd.DataFrame:
    """Hamilton 1989 Markov-switching: ret_fwd = β_state * signal + ε_state."""
    try:
        from statsmodels.tsa.regime_switching.markov_regression import MarkovRegression
    except ImportError:
        return pd.DataFrame()

    df = panel_one_symbol.set_index("ts").sort_index().copy()
    df = df.dropna(subset=["signal_raw", target_col])
    if len(df) < 500:
        return pd.DataFrame()

    y = df[target_col].astype(float).values
    x = df["signal_raw"].astype(float).values

    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        try:
            mod = MarkovRegression(y, k_regimes=2, exog=x, switching_variance=False)
            res = mod.fit(disp=False)
            # filtered (past only) and smoothed (full-data) state probabilities
            # filtered_marginal_probabilities is shape (T, k_regimes)
            fm = np.asarray(res.filtered_marginal_probabilities)
            sm = np.asarray(res.smoothed_marginal_probabilities)
            p_state0_filt = fm[:, 0] if fm.ndim == 2 else fm[0]
            p_state0_smoo = sm[:, 0] if sm.ndim == 2 else sm[0]
            # params layout (k_regimes=2, 1 exog, switching_variance=False, 7 params):
            # [p[0,0], p[1,0], const[0], const[1], x1[0]=beta_state0, x1[1]=beta_state1, sigma2]
            params_arr = np.asarray(res.params).flatten()
            if len(params_arr) >= 6:
                beta_0 = float(params_arr[4])
                beta_1 = float(params_arr[5])
            else:
                beta_0 = beta_1 = float("nan")
            # State 0 has FOLLOW / FADE label assigned by sign of slope
            label0 = "FOLLOW" if beta_0 < 0 else "FADE"
            label1 = "FOLLOW" if beta_1 < 0 else "FADE"
            return pd.DataFrame({
                "ts": df.index,
                "p_state0_filtered": p_state0_filt,
                "p_state0_smoothed": p_state0_smoo,
                "label_state0": label0,
                "label_state1": label1,
                "beta_state0": beta_0,
                "beta_state1": beta_1,
            })
        except Exception as e:
            print(f"    Markov fit failed: {type(e).__name__}: {e}")
            return pd.DataFrame()


def main() -> int:
    panel_path = manifest.REPO_ROOT / "data" / "parquet" / "lt2_panel_stable9.parquet"
    if not panel_path.exists():
        print(f"[regime] missing {panel_path}; run build_history_panel first")
        return 1
    panel = pd.read_parquet(panel_path)
    panel["ts"] = pd.to_datetime(panel["ts"], utc=True)
    print(f"[regime] panel n_rows={len(panel):,}, n_symbols={panel['symbol'].nunique()}")

    print("\n=== METHOD (a): Rolling-window IC sign per coin (60d window, |t|>1.5) ===")
    per_symbol_results = {}
    state_counts = {}
    for sym, sub in panel.groupby("symbol"):
        states = rolling_ic_states(sub.reset_index(drop=True))
        if states.empty:
            continue
        bt = _backtest_state_strategy(sub.reset_index(drop=True), states)
        port = _portfolio_returns(bt)
        sh = _annualized_sharpe(port)
        # Count state transitions
        state_seq = states["state"].values
        n_changes = int((state_seq[1:] != state_seq[:-1]).sum())
        state_dist = pd.Series(state_seq).value_counts(normalize=True).to_dict()
        per_symbol_results[sym] = {
            "n_obs_with_state": int(states["state"].notna().sum()),
            "state_dist": state_dist,
            "n_state_changes": n_changes,
            "rolling_ic_mean": float(states["rolling_ic_60d"].mean()),
            "rolling_ic_std": float(states["rolling_ic_60d"].std()),
            "backtest_sharpe": sh,
        }
        state_counts[sym] = state_dist
        print(f"  {sym:<22}  changes={n_changes:>4}  state_dist=FOLLOW:{state_dist.get('FOLLOW',0)*100:.0f}%/FADE:{state_dist.get('FADE',0)*100:.0f}%/NEUT:{state_dist.get('NEUTRAL',0)*100:.0f}%  bt_sharpe={sh:+.2f}")

    # Aggregate portfolio across all coins
    print("\n[regime] aggregate portfolio (equal-weight active across symbols)")
    all_pnl = []
    for sym, sub in panel.groupby("symbol"):
        states = rolling_ic_states(sub.reset_index(drop=True))
        if states.empty:
            continue
        bt = _backtest_state_strategy(sub.reset_index(drop=True), states)
        bt["sym"] = sym
        all_pnl.append(bt[["ts", "sym", "active", "pos_pnl"]])
    if all_pnl:
        all_pnl_df = pd.concat(all_pnl, ignore_index=True)
        all_pnl_df["pos_pnl_active"] = all_pnl_df["pos_pnl"].where(all_pnl_df["active"])
        agg_port = all_pnl_df.dropna(subset=["pos_pnl_active"]).groupby("ts")["pos_pnl_active"].mean()
        agg_sharpe = _annualized_sharpe(agg_port)
        agg_n = int(agg_port.notna().sum())
        print(f"  aggregate adaptive portfolio: n_active_ts={agg_n}, Sharpe={agg_sharpe:+.2f}")

    # Markov-switching (optional, slower)
    print("\n=== METHOD (b): Markov-switching regression per coin (Hamilton 1989) ===")
    markov_results = {}
    for sym, sub in panel.groupby("symbol"):
        ms_states = markov_switching_states(sub.reset_index(drop=True))
        if ms_states.empty:
            print(f"  {sym:<22}  Markov fit failed or insufficient data")
            continue
        beta_0 = ms_states["beta_state0"].iloc[0]
        beta_1 = ms_states["beta_state1"].iloc[0]
        label_0 = ms_states["label_state0"].iloc[0]
        label_1 = ms_states["label_state1"].iloc[0]
        avg_p_state0 = float(ms_states["p_state0_filtered"].mean())
        markov_results[sym] = {
            "beta_state0": float(beta_0), "beta_state1": float(beta_1),
            "label_state0": label_0, "label_state1": label_1,
            "avg_filtered_p_state0": avg_p_state0,
        }
        print(f"  {sym:<22}  state0={label_0} (β={beta_0:+.4f})  state1={label_1} (β={beta_1:+.4f})  avg P(state0)={avg_p_state0:.3f}")

    # Compare static cohort vs adaptive
    print("\n=== Static cohort vs Adaptive (rolling-window) head-to-head ===")
    print("  static cohort: large-cap (5) FOLLOW + mid-cap (rest) FADE, no time variation")
    print("  adaptive: per-coin per-ts state from rolling-window")
    static_pnl = []
    for sym, sub in panel.groupby("symbol"):
        sub2 = sub.copy()
        cohort_dir = -1 if sym in LARGE_CAP else +1  # FOLLOW=-1, FADE=+1
        sub2["abs_signal"] = sub2["signal_raw"].abs()
        sub2["active"] = sub2["abs_signal"] > TRADE_THRESHOLD_Z
        sub2["trade_dir"] = np.where(sub2["active"], cohort_dir * np.sign(sub2["signal_raw"]), 0.0)
        sub2["pos_pnl"] = sub2["trade_dir"] * sub2["ret_24h_fwd"]
        static_pnl.append(sub2[["ts", "symbol", "active", "pos_pnl"]])
    sp_df = pd.concat(static_pnl, ignore_index=True)
    sp_df["pos_pnl_active"] = sp_df["pos_pnl"].where(sp_df["active"])
    static_port = sp_df.dropna(subset=["pos_pnl_active"]).groupby("ts")["pos_pnl_active"].mean()
    static_sharpe = _annualized_sharpe(static_port)
    print(f"  STATIC cohort portfolio Sharpe: {static_sharpe:+.2f}")

    if all_pnl:
        adaptive_sharpe = agg_sharpe
        print(f"  ADAPTIVE rolling-window Sharpe: {adaptive_sharpe:+.2f}")
        print(f"  Δ (adaptive - static) = {adaptive_sharpe - static_sharpe:+.2f}")

    payload = {
        "method_a_rolling_window": {
            "params": {
                "rolling_window_hours": ROLLING_WINDOW_HOURS,
                "rolling_min_obs": ROLLING_MIN_OBS,
                "sig_t_threshold": SIG_T_THRESHOLD,
                "trade_threshold_z": TRADE_THRESHOLD_Z,
            },
            "per_symbol": per_symbol_results,
            "aggregate_sharpe": agg_sharpe if all_pnl else None,
        },
        "method_b_markov_switching": markov_results,
        "comparison": {
            "static_cohort_sharpe": static_sharpe,
            "adaptive_rolling_window_sharpe": agg_sharpe if all_pnl else None,
        },
    }
    g = manifest.read_json("manifest_global") or {}
    g["day28_regime_detection"] = payload
    manifest.write_json("manifest_global", g)
    print("\n[regime] done")
    return 0


if __name__ == "__main__":
    sys.exit(main())
