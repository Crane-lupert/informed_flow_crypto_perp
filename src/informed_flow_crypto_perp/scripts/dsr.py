"""Deflated Sharpe Ratio (Bailey-Lopez de Prado 2014) — Day 19-20 closing addition.

DSR adjusts the Sharpe ratio for:
  (i) non-normality of returns (skewness γ and kurtosis κ of return series)
  (ii) multiple-trials selection bias (Bonferroni-style across N candidate cells)

Formula (Bailey-Lopez de Prado 2014, Journal of Portfolio Management):

  DSR = Φ( (Sharpe - Sharpe_0) * sqrt(T-1) /
            sqrt(1 - γ*Sharpe + ((κ-1)/4)*Sharpe^2) )

  where Sharpe_0 = E[max Sharpe across N trials | true Sharpe = 0]
                ≈ sqrt(2*ln(N)) - (1 - γ_E) / sqrt(2*ln(N))   (Bailey approx)
        γ_E ≈ 0.5772 (Euler-Mascheroni), N = number of candidate trials, T = sample obs

Interpretation: DSR ∈ [0,1] is the probability that the *true* Sharpe is > 0
given the realised Sharpe, the trials searched, and the return-series moments.
DSR > 0.95 = strong evidence that the strategy's true Sharpe is positive.

For our case: 3 horizons tested (1h, 4h, 24h) → N=3 trials. T = effective n
varies by horizon (we use the L/S series length).
"""
from __future__ import annotations

import sys

import numpy as np
import pandas as pd
from scipy import stats

from .. import manifest


N_TRIALS = 3  # 1h, 4h, 24h — number of horizon cells we evaluated
EULER_MASCHERONI = 0.5772156649


def expected_max_sharpe_under_null(n_trials: int) -> float:
    """E[max Sharpe across N trials | true Sharpe = 0] — Bailey approximation."""
    if n_trials < 2:
        return 0.0
    log_n = np.log(n_trials)
    return float(np.sqrt(2 * log_n) - (1 - EULER_MASCHERONI) / np.sqrt(2 * log_n))


def deflated_sharpe(sharpe_ratio: float, returns: np.ndarray, n_trials: int) -> dict:
    """Compute DSR.

    Returns dict with components for transparency.
    """
    T = len(returns)
    if T < 30:
        return {"error": f"too few obs T={T}"}

    skew = float(stats.skew(returns, bias=False))
    kurt = float(stats.kurtosis(returns, fisher=False, bias=False))  # Pearson kurtosis (= 3 for normal)

    sharpe_0 = expected_max_sharpe_under_null(n_trials)

    # Adjustment factor for non-normality
    adj_factor_inner = 1 - skew * sharpe_ratio + ((kurt - 1) / 4) * sharpe_ratio ** 2
    if adj_factor_inner <= 0:
        # numerical edge case
        adj_factor_inner = 1e-8
    z_dsr = (sharpe_ratio - sharpe_0) * np.sqrt(T - 1) / np.sqrt(adj_factor_inner)
    dsr = float(stats.norm.cdf(z_dsr))

    return {
        "T": int(T),
        "n_trials": n_trials,
        "sharpe_observed": float(sharpe_ratio),
        "sharpe_threshold_under_null": sharpe_0,
        "skew": skew,
        "pearson_kurtosis": kurt,
        "non_normality_adj_inner": float(adj_factor_inner),
        "z_dsr": float(z_dsr),
        "deflated_sharpe_ratio": dsr,
        "interpretation": (
            "DSR > 0.95: strong evidence true Sharpe > 0; "
            "DSR > 0.99: very strong; DSR < 0.90: marginal."
        ),
    }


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
    daily_ls = p.dropna(subset=["q", target_col]).groupby(["ts", "q"])[target_col].mean().unstack("q")
    if n_q not in daily_ls.columns or 1 not in daily_ls.columns:
        return pd.Series(dtype=float)
    s = (daily_ls[n_q] - daily_ls[1]).dropna()
    s.index = pd.to_datetime(s.index, utc=True)
    return s


def main() -> int:
    panel_path = manifest.REPO_ROOT / "data" / "parquet" / "lt1_panel.parquet"
    p = pd.read_parquet(panel_path)
    p["ts"] = pd.to_datetime(p["ts"], utc=True)

    horizons = [
        ("1h", "ret_1h_fwd", 365 * 24),
        ("4h", "ret_4h_fwd", 365 * 6),
        ("24h", "ret_24h_fwd", 365),
    ]
    print(f"[dsr] Deflated Sharpe Ratio across {N_TRIALS} horizon trials")
    print(f"[dsr] expected max Sharpe under null with N={N_TRIALS}: {expected_max_sharpe_under_null(N_TRIALS):.4f}")

    out = {}
    print(f"\n{'horizon':<6}  {'T':>5}  {'Sharpe':>8}  {'skew':>7}  {'kurt':>7}  {'sharpe_0':>9}  {'DSR':>7}  {'verdict':>15}")
    for label, col, bpy in horizons:
        ls = _ls_returns(p, col)
        if len(ls) < 30:
            continue
        # Sharpe at the horizon's natural frequency (ratio of mean / std × sqrt(bars/yr))
        sharpe_annualized = float(ls.mean() / ls.std() * np.sqrt(bpy))
        d = deflated_sharpe(sharpe_annualized, ls.values, N_TRIALS)
        verdict = (
            "very strong" if d["deflated_sharpe_ratio"] > 0.99 else
            "strong" if d["deflated_sharpe_ratio"] > 0.95 else
            "marginal" if d["deflated_sharpe_ratio"] > 0.90 else
            "weak"
        )
        print(f"{label:<6}  {d['T']:>5}  {d['sharpe_observed']:>+8.2f}  {d['skew']:>+7.3f}  {d['pearson_kurtosis']:>7.2f}  "
              f"{d['sharpe_threshold_under_null']:>9.4f}  {d['deflated_sharpe_ratio']:>7.4f}  {verdict:>15}")
        out[label] = d

    g = manifest.read_json("manifest_global") or {}
    g["day19_dsr_multi_horizon"] = out
    manifest.write_json("manifest_global", g)
    return 0


if __name__ == "__main__":
    sys.exit(main())
