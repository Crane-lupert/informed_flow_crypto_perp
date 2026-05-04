"""Phase 2 Day 28+ — Multi-signal combination at 4h horizon.

User pivot (B option from prior): try combining LS-ratio with other
free signals already present in Binance Vision metrics:
  - sum_toptrader_long_short_ratio (LS_top, original signal)
  - count_toptrader_long_short_ratio (LS_top by ACCOUNT vs by POSITION)
  - count_long_short_ratio (whole-trader account ratio)
  - sum_taker_long_short_vol_ratio (order flow taker buy/sell)
  - open_interest dynamics (rolling % change)

For each signal, compute past-only z-score (-zscore by convention).
Then:
  1. Per-signal cross-section IC (multi-year, lookahead-free)
  2. Combined: equal-weight z-sum
  3. Combined: PCA first component
  4. Combined: OLS regression-fitted weights (in-sample fit, OOS test)
  5. Each at cost-aware net Sharpe
"""
from __future__ import annotations

import sys
import time

import numpy as np
import pandas as pd
import statsmodels.api as sm
from scipy import stats

from .. import manifest


STABLE_9 = (
    "BTCUSDT", "ETHUSDT", "SOLUSDT", "DOGEUSDT", "XRPUSDT",
    "ADAUSDT", "BNBUSDT", "ZECUSDT", "ENJUSDT",
)

SIGNAL_SOURCES = [
    ("LS_top_pos", "sum_toptrader_long_short_ratio", -1),  # -1 = invert (matches Phase 1 convention)
    ("LS_top_acc", "count_toptrader_long_short_ratio", -1),
    ("LS_all_acc", "count_long_short_ratio", -1),
    ("taker_buy_sell", "sum_taker_long_short_vol_ratio", -1),
    ("OI_change", "sum_open_interest", None),  # special: log-pct-change instead of LS-style
]
ROLLING_WINDOW = 24
MIN_OBS = 12

TARGET_COL = "ret_4h_fwd"
BPY = 2190
N_Q = 5
COST_BP_PER_RT = 10
ROTATION_DEFAULT = 0.31  # measured at 4h cell from xs_4h_complete


def _binance_to_ccxt(s):
    return s[:-4] + "/USDT:USDT"


def _build_signal(metrics_df: pd.DataFrame, col: str, sign: int | None) -> pd.Series:
    """If sign in {-1, +1}: -zscore of log(col). If sign is None: log-pct-change z-score."""
    s = metrics_df[col].astype(float)
    s = s[~s.index.duplicated(keep="first")].sort_index()

    if sign is None:
        # OI: use log-percent-change as the raw transform, then z-score
        x = np.log(s).diff()
    else:
        x = np.log(s.replace(0, np.nan))

    mean = x.rolling(ROLLING_WINDOW, min_periods=MIN_OBS).mean().shift(1)
    std = x.rolling(ROLLING_WINDOW, min_periods=MIN_OBS).std().shift(1)
    z = (x - mean) / std

    if sign is None:
        return z.rename("z")
    return (sign * z).rename("z")


def _build_multi_signal_panel(history_dir, klines_path) -> pd.DataFrame:
    """Build per-symbol multi-signal panel for stable-9 universe."""
    # Use existing lt2 panel for klines / forward returns
    klines_df = pd.read_parquet(klines_path)
    klines_df["ts"] = pd.to_datetime(klines_df["ts"], utc=True)

    rows = []
    for binance_sym in STABLE_9:
        ccxt_sym = _binance_to_ccxt(binance_sym)
        path = history_dir / f"{binance_sym}_metrics_1h_full.parquet"
        if not path.exists():
            continue
        m = pd.read_parquet(path).set_index("ts").sort_index()
        m.index = pd.to_datetime(m.index, utc=True)
        kdf = klines_df[klines_df["symbol"] == ccxt_sym].set_index("ts").sort_index()
        if kdf.empty:
            continue
        # Build all signals
        sigs = {}
        for label, col, sign in SIGNAL_SOURCES:
            if col not in m.columns:
                continue
            sigs[label] = _build_signal(m, col, sign)
        # Join
        sig_df = pd.concat(sigs, axis=1)
        sig_df = sig_df.join(kdf[["close", "ret_1h_fwd", "ret_4h_fwd", "ret_24h_fwd"]], how="inner")
        sig_df = sig_df.dropna(subset=["LS_top_pos", "ret_4h_fwd"])
        sig_df["symbol"] = ccxt_sym
        rows.append(sig_df.reset_index())
    panel = pd.concat(rows, ignore_index=True)
    panel["ts"] = pd.to_datetime(panel["ts"], utc=True)
    return panel


def _resample_4h(panel: pd.DataFrame) -> pd.DataFrame:
    p = panel.copy()
    p["hour_in_day"] = p["ts"].dt.hour
    p = p[p["hour_in_day"] % 4 == 0].drop(columns=["hour_in_day"]).reset_index(drop=True)
    return p


def _xs_ic(panel: pd.DataFrame, signal_col: str, target_col: str = TARGET_COL) -> dict:
    """Cross-sectional Pearson IC: at each ts, corr(signal, fwd_ret) across symbols, then time-mean."""
    p = panel.dropna(subset=[signal_col, target_col]).copy()
    def _ic(g):
        if len(g) < 5:
            return np.nan
        return float(stats.pearsonr(g[signal_col].astype(float).values,
                                     g[target_col].astype(float).values)[0])
    series = p.groupby("ts").apply(_ic).dropna()
    if len(series) < 30:
        return {"n_ts": len(series), "mean": np.nan, "t": np.nan, "p": np.nan}
    t, pv = stats.ttest_1samp(series.values, 0.0, alternative="two-sided")
    return {"n_ts": int(len(series)), "mean": float(series.mean()), "t": float(t), "p": float(pv)}


def _ls_returns(panel: pd.DataFrame, signal_col: str, target_col: str = TARGET_COL, n_q: int = N_Q) -> pd.Series:
    p = panel.copy()

    def _q_rank(s: pd.Series) -> pd.Series:
        if s.notna().sum() < n_q:
            return pd.Series([np.nan] * len(s), index=s.index)
        return pd.qcut(s.rank(method="first"), n_q, labels=False).astype("float") + 1

    p["q"] = p.groupby("ts", group_keys=False, sort=False)[signal_col].transform(_q_rank)
    daily = p.dropna(subset=["q", target_col]).groupby(["ts", "q"])[target_col].mean().unstack("q")
    if n_q not in daily.columns or 1 not in daily.columns:
        return pd.Series(dtype=float)
    s = (daily[n_q] - daily[1]).dropna()
    return s


def _sharpe(ret: pd.Series) -> float:
    r = ret.dropna()
    if len(r) < 5 or r.std() == 0:
        return 0.0
    return float(r.mean() / r.std() * np.sqrt(BPY))


def _net_sharpe(gross_ret: pd.Series, rotation: float = ROTATION_DEFAULT) -> float:
    cost_per_rebal_bp = 6 * COST_BP_PER_RT * rotation
    cost_per_period_frac = cost_per_rebal_bp / 1e4
    return _sharpe(gross_ret - cost_per_period_frac)


def main() -> int:
    history_dir = manifest.REPO_ROOT / "data" / "parquet_history"
    klines_path = manifest.REPO_ROOT / "data" / "parquet" / "lt2_panel_stable9.parquet"

    print(f"[multi_sig] building multi-signal panel for {len(STABLE_9)} stable-9 symbols")
    panel = _build_multi_signal_panel(history_dir, klines_path)
    print(f"[multi_sig] panel shape: {panel.shape}, columns: {list(panel.columns)}")
    print(f"[multi_sig] window: {panel['ts'].min()} → {panel['ts'].max()}")

    panel_4h = _resample_4h(panel)
    print(f"[multi_sig] resampled to 4h: {panel_4h.shape}")

    # ───── 1. Per-signal cross-sectional IC ─────
    print(f"\n[1] Per-signal cross-sectional IC @ 4h (multi-year, lookahead-free):")
    print(f"{'signal':<18} {'n_ts':>8} {'xs_IC mean':>11} {'t-stat':>8} {'p-value':>11}")
    sig_results = {}
    for label, _, _ in SIGNAL_SOURCES:
        if label not in panel_4h.columns:
            continue
        ic = _xs_ic(panel_4h, label)
        sig_results[label] = ic
        print(f"{label:<18} {ic.get('n_ts',0):>8} {ic.get('mean', np.nan):>+11.4f} {ic.get('t', np.nan):>+8.2f} {ic.get('p', np.nan):>11.4g}")

    # ───── 2. L/S Sharpe per signal (independent) ─────
    print(f"\n[2] L/S Sharpe per signal @ 4h:")
    print(f"{'signal':<18} {'gross Sh':>9} {'net Sh (rot=0.31)':>18}")
    for label, _, _ in SIGNAL_SOURCES:
        if label not in panel_4h.columns:
            continue
        ls = _ls_returns(panel_4h, label)
        gross = _sharpe(ls)
        net = _net_sharpe(ls)
        print(f"{label:<18} {gross:>+9.2f} {net:>+18.2f}")

    # ───── 3. Combined signals ─────
    available_sigs = [label for label, _, _ in SIGNAL_SOURCES if label in panel_4h.columns]
    print(f"\n[3] Combined signal: equal-weight z-sum across {available_sigs}")
    panel_4h["combined_eqw"] = panel_4h[available_sigs].mean(axis=1)
    ic_eqw = _xs_ic(panel_4h, "combined_eqw")
    ls_eqw = _ls_returns(panel_4h, "combined_eqw")
    gross_eqw = _sharpe(ls_eqw)
    net_eqw = _net_sharpe(ls_eqw)
    print(f"  xs IC: mean={ic_eqw.get('mean', np.nan):+.4f}, t={ic_eqw.get('t', np.nan):+.2f}, p={ic_eqw.get('p', np.nan):.4g}")
    print(f"  L/S Sharpe (gross): {gross_eqw:+.2f}, NET (rot=0.31): {net_eqw:+.2f}")

    # ───── 4. OLS regression-fitted combined (train/OOS) ─────
    print(f"\n[4] OLS regression-fitted combined signal (train 2021-12 → 2024-12, OOS 2025+):")
    oos_start = pd.Timestamp("2025-01-01", tz="UTC")
    train = panel_4h[panel_4h["ts"] < oos_start].dropna(subset=available_sigs + [TARGET_COL])
    oos = panel_4h[panel_4h["ts"] >= oos_start].dropna(subset=available_sigs + [TARGET_COL])
    print(f"  train n={len(train):,}  oos n={len(oos):,}")

    if len(train) > 100:
        X_train = sm.add_constant(train[available_sigs].astype(float).values)
        y_train = train[TARGET_COL].astype(float).values
        ols = sm.OLS(y_train, X_train).fit()
        print(f"  OLS coefficients (constant + signals):")
        for nm, coef in zip(["const"] + available_sigs, ols.params):
            print(f"    {nm:<18} {coef:+.6f}")

        # Apply weights to full panel (use the *fitted* weights)
        for df_label, df in [("train", train), ("oos", oos)]:
            X_df = df[available_sigs].astype(float).values
            df = df.copy()
            df["combined_ols"] = X_df @ ols.params[1:]  # exclude constant
            ls = _ls_returns(df, "combined_ols")
            gross = _sharpe(ls)
            net = _net_sharpe(ls)
            print(f"  {df_label}:  Sharpe gross={gross:+.2f}, net={net:+.2f}")

    # ───── 5. Pairwise correlation among signals ─────
    print(f"\n[5] Pairwise Pearson correlation among signals:")
    corr = panel_4h[available_sigs].corr()
    print(corr.round(2).to_string())

    payload = {
        "available_signals": available_sigs,
        "per_signal_xs_ic": sig_results,
        "combined_eqw": {
            "xs_ic": ic_eqw,
            "gross_sharpe": gross_eqw,
            "net_sharpe": net_eqw,
        },
    }
    g = manifest.read_json("manifest_global") or {}
    g["day28_multi_signal_4h"] = payload
    manifest.write_json("manifest_global", g)
    print("\n[multi_sig] done")
    return 0


if __name__ == "__main__":
    sys.exit(main())
