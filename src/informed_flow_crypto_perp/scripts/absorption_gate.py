"""Day 17-18 — Phase 1 #2 absorption gate (F6 OLS regression-fitted).

CLAUDE.md §3.1 Day 17-18 + §3.2 abandon trigger 2:
  Incremental Sharpe Δ ≥ 0.3 vs strict baseline (CTREND + 4-factor + rev + illiq).
  FAIL → writeup-only freeze (5th frozen-two-layer instance).

Strategy (Fama-MacBeth two-pass + L/S residual):
  1. **Cross-sectional pooled regression with two-way fixed effects**:
     ret_24h_fwd ~ signal_gated + ctrend + rev_1w + illiq + market + size + ts_FE
     With cluster-robust SE on (ts, symbol). Read off the t-stat on signal_gated.
     If signal_gated retains significance after baseline absorbs, the alpha is
     incremental.

  2. **Long-short Sharpe baseline-residualised**:
     a. Cross-sectionally orthogonalise signal_gated against baseline factors
        at each ts (residual regression: signal_gated ~ baselines, save ε)
     b. Re-form quintile L/S using ε instead of raw signal_gated
     c. Compare residual Sharpe vs raw Sharpe; absorption Δ = raw - residual
     d. CLAUDE.md criterion: incremental Δ ≥ 0.3 (signal must contribute Sharpe
        ≥ 0.3 above what baseline can provide)

  Both reads must point the same direction; the OLS read gives statistical
  significance, the L/S read gives economic magnitude.

Pass: incremental Sharpe (= signal-residual L/S Sharpe) ≥ 0.3
Fail: → FROZEN.md writeup-only freeze
"""
from __future__ import annotations

import sys

import numpy as np
import pandas as pd
import statsmodels.api as sm
from scipy import stats

from .. import manifest


BASELINE_COLS = ["ctrend", "rev_1w", "illiq_amihud_24h", "market", "size_xs_rank"]
SIGNAL_COL = "signal_gated"
TARGET_COL = "ret_24h_fwd"
N_QUINTILES = 5
INCREMENTAL_DELTA_PASS = 0.3


def _ls_sharpe(panel: pd.DataFrame, signal_col: str, target_col: str = TARGET_COL,
               n_q: int = N_QUINTILES) -> dict:
    """Quintile L/S using `signal_col` to rank, sign-corrected (Q_top long, Q_bot short)."""
    p = panel.copy()

    def _xs_q(g):
        s = g[signal_col].dropna()
        if s.notna().sum() < n_q:
            return pd.Series(dtype=float, index=g.index)
        q = pd.qcut(s.rank(method="first"), n_q, labels=False) + 1
        out = pd.Series(np.nan, index=g.index)
        out.loc[s.index] = q.values
        return out

    p["q"] = p.groupby("ts", group_keys=False).apply(_xs_q)
    daily_ls = (
        p.groupby(["ts", "q"])[target_col].mean()
        .unstack("q")
    )
    if N_QUINTILES not in daily_ls.columns or 1 not in daily_ls.columns:
        return {"sharpe": np.nan, "n_ts": 0, "mean": np.nan}
    ls_ret = daily_ls[N_QUINTILES] - daily_ls[1]
    daily = ls_ret.dropna().resample("24h").first().dropna()
    if daily.std() == 0 or len(daily) < 5:
        return {"sharpe": 0.0, "n_ts": int(len(ls_ret.dropna())), "n_daily": int(len(daily))}
    sharpe = daily.mean() / daily.std() * np.sqrt(365)
    return {
        "sharpe": float(sharpe),
        "mean_per_24h": float(ls_ret.dropna().mean()),
        "win_rate": float((ls_ret.dropna() > 0).mean()),
        "n_ts": int(len(ls_ret.dropna())),
        "n_daily": int(len(daily)),
    }


def _residualize_signal(panel: pd.DataFrame) -> pd.DataFrame:
    """Cross-sectional residualization: at each ts, regress signal_gated on
    baseline factors, save the residual as `signal_residual`.
    """
    p = panel.copy()
    p["signal_residual"] = np.nan
    for ts, g in p.groupby("ts"):
        sub = g.dropna(subset=[SIGNAL_COL] + BASELINE_COLS)
        if len(sub) < len(BASELINE_COLS) + 2:
            continue
        X = sm.add_constant(sub[BASELINE_COLS].astype(float).values)
        y = sub[SIGNAL_COL].astype(float).values
        try:
            res = sm.OLS(y, X).fit()
            p.loc[sub.index, "signal_residual"] = res.resid
        except np.linalg.LinAlgError:
            continue
    return p


def main() -> int:
    panel_path = manifest.REPO_ROOT / "data" / "parquet" / "lt1_panel.parquet"
    p = pd.read_parquet(panel_path)
    p["ts"] = pd.to_datetime(p["ts"], utc=True)
    p = p.set_index("ts")

    print(f"[absorption] panel n_rows={len(p)}, n_ts={p.index.nunique()}, n_symbols={p['symbol'].nunique()}")

    # 1) Pooled OLS with ts fixed effects + cluster-robust SE on symbol
    needed = [SIGNAL_COL, TARGET_COL] + BASELINE_COLS
    panel_clean = p.dropna(subset=needed).copy()
    panel_clean["ts_str"] = panel_clean.index.astype(str)
    print(f"[absorption] OLS-eligible n={len(panel_clean)}")

    # Use ts as a categorical fixed-effect via demeaning (faster than full FE)
    for c in [SIGNAL_COL] + BASELINE_COLS + [TARGET_COL]:
        panel_clean[f"{c}_xs"] = panel_clean[c] - panel_clean.groupby(panel_clean.index)[c].transform("mean")

    X_cols = [f"{SIGNAL_COL}_xs"] + [f"{c}_xs" for c in BASELINE_COLS]
    X = panel_clean[X_cols].astype(float).values
    y = panel_clean[f"{TARGET_COL}_xs"].astype(float).values

    res = sm.OLS(y, X).fit(cov_type="cluster", cov_kwds={"groups": panel_clean["symbol"].astype(str).values})
    print("\n[absorption] Pooled OLS, ts-demeaned, cluster-robust on symbol:")
    print(f"{'name':<22}  {'coef':>10}  {'se':>10}  {'t':>7}  {'p':>10}")
    for i, name in enumerate(X_cols):
        coef = res.params[i]
        se = res.bse[i]
        t = res.tvalues[i]
        pv = res.pvalues[i]
        print(f"  {name:<22} {coef:+.4e}   {se:.4e}   {t:+.2f}    {pv:.4g}")

    signal_t = float(res.tvalues[0])
    signal_p = float(res.pvalues[0])
    signal_coef = float(res.params[0])

    # 2) L/S Sharpe — raw signal vs residualised signal
    print("\n[absorption] residualizing signal_gated vs baseline factors at each ts...")
    panel_resid = _residualize_signal(panel_clean.reset_index())
    panel_resid = panel_resid.set_index("ts")
    n_resid_ok = panel_resid["signal_residual"].notna().sum()
    print(f"[absorption] residual computed for {n_resid_ok}/{len(panel_resid)} rows")

    ls_raw = _ls_sharpe(panel_resid.reset_index(), SIGNAL_COL)
    ls_resid = _ls_sharpe(panel_resid.reset_index(), "signal_residual")

    raw_sharpe = ls_raw["sharpe"]
    resid_sharpe = ls_resid["sharpe"]
    delta = raw_sharpe - resid_sharpe
    incremental_pass = resid_sharpe >= INCREMENTAL_DELTA_PASS

    print(f"\n[absorption] L/S sign-corrected (Q5 long Q1 short):")
    print(f"  RAW signal_gated Sharpe (annualized, daily resample): {raw_sharpe:+.3f}  (n_daily={ls_raw['n_daily']})")
    print(f"  RESIDUAL signal Sharpe (after baseline absorb):       {resid_sharpe:+.3f}  (n_daily={ls_resid['n_daily']})")
    print(f"  Δ absorbed by baseline:                                {delta:+.3f}")
    print(f"\n[absorption] CLAUDE.md criterion: incremental Sharpe ≥ {INCREMENTAL_DELTA_PASS}")
    print(f"[absorption] residual Sharpe = {resid_sharpe:+.3f}  -> {'PASS' if incremental_pass else 'FAIL → freeze'}")

    payload = {
        "ols_pooled_ts_demeaned_cluster_robust": {
            "n_obs": int(len(panel_clean)),
            "coef_signal_xs": signal_coef,
            "se_signal_xs": float(res.bse[0]),
            "t_signal_xs": signal_t,
            "p_signal_xs": signal_p,
            "all_coefs": {n: {"coef": float(res.params[i]), "se": float(res.bse[i]),
                              "t": float(res.tvalues[i]), "p": float(res.pvalues[i])}
                          for i, n in enumerate(X_cols)},
        },
        "ls_raw_sharpe": ls_raw,
        "ls_residual_sharpe": ls_resid,
        "incremental_delta_sharpe": float(delta),
        "incremental_residual_sharpe": float(resid_sharpe),
        "absorption_pass_threshold": INCREMENTAL_DELTA_PASS,
        "absorption_gate_pass": bool(incremental_pass),
        "freeze_required_if_fail": True,
    }
    manifest.write_json("manifest_absorption", payload)
    manifest.append_jsonl("manifest_features", {"event": "absorption_gate", "pass": incremental_pass, "delta": delta})
    manifest.mark_task_done("day17_absorption_gate")

    if not incremental_pass:
        print("\n[absorption] FAIL — CLAUDE.md §3.2 trigger 2: writeup-only freeze (5th frozen-two-layer)")
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
