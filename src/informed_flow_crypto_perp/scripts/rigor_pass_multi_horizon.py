"""Day 19-20 (재측정) — multi-horizon rigor pass.

User correction (2026-05-03): I locked Day 13+ measurements to 24h horizon
unilaterally; personal_bot_crypto promotion doc actually shows the 4h cell
clearing block-null at p=0.003 (Bonferroni-clear) while the 24h cell is
borderline (p=0.011). The 30d × 24h overlapping-return rigor pass has
~22 effective independent obs; 30d × 4h overlapping has ~180. Power is
~ √8 ≈ 2.8× better at 4h.

Re-run rigor pass at 4h and 1h horizons in addition to 24h, using the
correct sign-corrected cross-sectional convention (Q5 long, Q1 short).

For each horizon:
  - L/S Sharpe (annualized, daily-resampled)
  - L/S Sharpe (annualized at horizon-frequency)
  - Newey-West HAC t-stat
  - Block-null permutation (block_hours = horizon)
  - Walk-forward 4-fold

Outputs to manifest_features.jsonl + manifest_block_null.json (multi-horizon).
"""
from __future__ import annotations

import sys
import time
from typing import Any

import numpy as np
import pandas as pd
import statsmodels.api as sm

from .. import manifest


N_PERMUTATIONS = 500
RNG_SEED = 42

HORIZONS = {
    "1h":  {"target_col": "ret_1h_fwd",  "block_hours": 1,  "bars_per_year": 365 * 24},
    "4h":  {"target_col": "ret_4h_fwd",  "block_hours": 4,  "bars_per_year": 365 * 6},
    "24h": {"target_col": "ret_24h_fwd", "block_hours": 24, "bars_per_year": 365},
}


def _ls_returns(panel: pd.DataFrame, target_col: str, signal_col: str = "signal_gated", n_q: int = 5) -> pd.Series:
    p = panel.copy()
    if "ts" not in p.columns:
        p = p.reset_index()

    def _assign_q(g):
        s = g[signal_col].dropna()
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


def _sharpe_at_freq(ret: pd.Series, bars_per_year: int) -> float:
    if len(ret) < 5 or ret.std() == 0:
        return 0.0
    return float(ret.mean() / ret.std() * np.sqrt(bars_per_year))


def _newey_west(ret: pd.Series, lag: int) -> dict:
    y = ret.dropna().values
    if len(y) < lag + 5:
        return {"n": int(len(y)), "t_hac": np.nan, "p_hac": np.nan}
    X = np.ones_like(y).reshape(-1, 1)
    res = sm.OLS(y, X).fit(cov_type="HAC", cov_kwds={"maxlags": lag})
    return {
        "n": int(len(y)),
        "mean": float(res.params[0]),
        "se_hac": float(res.bse[0]),
        "t_hac": float(res.tvalues[0]),
        "p_hac": float(res.pvalues[0]),
    }


def _block_perm(panel: pd.DataFrame, target_col: str, block_hours: int, bars_per_year: int, n_perm: int) -> dict:
    rng = np.random.default_rng(RNG_SEED)
    p = panel.copy().reset_index() if "ts" not in panel.columns else panel.copy()
    p = p.sort_values(["symbol", "ts"]).reset_index(drop=True)

    obs_ls = _ls_returns(p, target_col)
    obs_sharpe = _sharpe_at_freq(obs_ls, bars_per_year)

    nulls = []
    t0 = time.time()
    for k in range(n_perm):
        p2 = p.copy()
        for sym, g in p2.groupby("symbol"):
            r = g[target_col].values
            n = len(r)
            n_blocks = n // block_hours
            if n_blocks < 2:
                continue
            full_len = n_blocks * block_hours
            blocks = r[:full_len].reshape(n_blocks, block_hours)
            order = rng.permutation(n_blocks)
            shuffled = blocks[order].flatten()
            new_r = r.copy()
            new_r[:full_len] = shuffled
            p2.loc[g.index, target_col] = new_r
        ls = _ls_returns(p2, target_col)
        if len(ls) > 5:
            nulls.append(_sharpe_at_freq(ls, bars_per_year))
        if (k + 1) % 100 == 0:
            print(f"    perm {k+1}/{n_perm}  elapsed={time.time()-t0:.0f}s  null_median={np.median(nulls):+.2f}")

    arr = np.array(nulls)
    return {
        "n_perm": len(nulls),
        "block_hours": block_hours,
        "obs_sharpe": float(obs_sharpe),
        "null_mean": float(arr.mean()) if len(arr) else np.nan,
        "null_std": float(arr.std()) if len(arr) else np.nan,
        "null_p95": float(np.quantile(arr, 0.95)) if len(arr) else np.nan,
        "block_p_one_sided_geq": float((arr >= obs_sharpe).mean()) if len(arr) else np.nan,
    }


def _walk_forward(panel: pd.DataFrame, target_col: str, bars_per_year: int) -> dict:
    ls = _ls_returns(panel, target_col)
    n = len(ls)
    fold_size = n // 4
    if fold_size < 5:
        return {"error": f"too few obs ({n}) for 4-fold split", "folds": []}
    folds = []
    for i in range(4):
        start = i * fold_size
        end = (i + 1) * fold_size if i < 3 else n
        chunk = ls.iloc[start:end]
        if len(chunk) < 3:
            continue
        m = float(chunk.mean())
        s = float(chunk.std(ddof=1)) if chunk.std() > 0 else 0.0
        sh = m / s * np.sqrt(bars_per_year) if s > 0 else 0.0
        folds.append({
            "fold": i + 1, "n": int(len(chunk)),
            "mean": m, "sharpe_annual": sh,
            "sign": "+" if m > 0 else ("-" if m < 0 else "0"),
            "ts_min": str(chunk.index.min()),
            "ts_max": str(chunk.index.max()),
        })
    n_pos = sum(1 for f in folds if f["sign"] == "+")
    return {"n_obs": n, "fold_size": fold_size, "folds": folds, "n_positive": n_pos}


def main() -> int:
    panel_path = manifest.REPO_ROOT / "data" / "parquet" / "lt1_panel.parquet"
    p = pd.read_parquet(panel_path)
    p["ts"] = pd.to_datetime(p["ts"], utc=True)
    print(f"[multi_h] panel n_rows={len(p)}, n_ts={p['ts'].nunique()}")

    results = {}
    for h_label, cfg in HORIZONS.items():
        print(f"\n========== HORIZON: {h_label} ==========")
        print(f"  target_col={cfg['target_col']}, block_hours={cfg['block_hours']}, bars/yr={cfg['bars_per_year']}")

        # L/S returns at this horizon
        ls = _ls_returns(p, cfg["target_col"])
        if len(ls) < 30:
            print(f"  too few L/S obs ({len(ls)}); skip")
            continue
        sharpe = _sharpe_at_freq(ls, cfg["bars_per_year"])
        print(f"  L/S Sharpe (annualized at {h_label} bars): {sharpe:+.3f}")
        print(f"  L/S n_obs = {len(ls)}, mean = {ls.mean():+.5f}, std = {ls.std():.5f}, win_rate = {(ls > 0).mean()*100:.1f}%")

        # Newey-West HAC at horizon-appropriate lag
        nw = _newey_west(ls, lag=max(cfg["block_hours"], 1))
        print(f"  Newey-West HAC: t={nw['t_hac']:+.2f}, p={nw['p_hac']:.4g}, n={nw['n']}")

        # Walk-forward 4-fold
        wf = _walk_forward(p, cfg["target_col"], cfg["bars_per_year"])
        if "folds" in wf:
            for f in wf["folds"]:
                print(f"  fold {f['fold']}: n={f['n']}, sharpe={f['sharpe_annual']:+.2f}, sign={f['sign']}")
            print(f"  n_positive_folds = {wf['n_positive']}/4")

        # Block-null permutation
        print(f"  block-null permutation (block={cfg['block_hours']}h, {N_PERMUTATIONS} perm)...")
        bp = _block_perm(p, cfg["target_col"], cfg["block_hours"], cfg["bars_per_year"], N_PERMUTATIONS)
        print(f"  obs Sharpe={bp['obs_sharpe']:+.2f} | null mean={bp['null_mean']:+.2f} std={bp['null_std']:.2f} p95={bp['null_p95']:+.2f}")
        print(f"  block-null p (one-sided ≥): {bp['block_p_one_sided_geq']:.4g}  -> {'PASS' if bp['block_p_one_sided_geq'] < 0.05 else 'FAIL'}")

        results[h_label] = {
            "ls_sharpe_annualized": sharpe,
            "ls_n_obs": int(len(ls)),
            "ls_mean": float(ls.mean()),
            "ls_std": float(ls.std()),
            "ls_win_rate": float((ls > 0).mean()),
            "newey_west": nw,
            "walk_forward": wf,
            "block_null": bp,
            "block_null_pass_5pct": bp["block_p_one_sided_geq"] < 0.05,
            "wf_pass_3of4": wf.get("n_positive", 0) >= 3,
        }

    # Headline summary
    print("\n========== MULTI-HORIZON SUMMARY ==========")
    print(f"{'horizon':<8} {'Sharpe':>8} {'NW_t':>7} {'NW_p':>9} {'BN_obs':>8} {'BN_p':>7} {'WF_pos':>8} {'BN_PASS':>9} {'WF_PASS':>9}")
    for h, r in results.items():
        print(f"{h:<8} {r['ls_sharpe_annualized']:>8.2f} {r['newey_west']['t_hac']:>+7.2f} "
              f"{r['newey_west']['p_hac']:>9.4g} {r['block_null']['obs_sharpe']:>8.2f} "
              f"{r['block_null']['block_p_one_sided_geq']:>7.4g} "
              f"{r['walk_forward'].get('n_positive', 0):>4d}/4   "
              f"{'PASS' if r['block_null_pass_5pct'] else 'FAIL':>9} "
              f"{'PASS' if r['wf_pass_3of4'] else 'FAIL':>9}")

    g = manifest.read_json("manifest_global") or {}
    g["day19_rigor_pass_multi_horizon"] = results
    manifest.write_json("manifest_global", g)
    manifest.append_jsonl("manifest_features", {"event": "rigor_pass_multi_horizon", "horizons": list(results.keys())})

    # Verdict: any horizon that passes BOTH block-null AND walk-forward = LOCKED
    locked_horizons = [h for h, r in results.items() if r["block_null_pass_5pct"] and r["wf_pass_3of4"]]
    if locked_horizons:
        print(f"\n[multi_h] LOCKED horizons: {locked_horizons}")
        g["phase"] = "phase1_locked_at_horizon_" + "_".join(locked_horizons)
        manifest.write_json("manifest_global", g)
        return 0
    print("\n[multi_h] no horizon passes both gates — freeze stands")
    return 1


if __name__ == "__main__":
    sys.exit(main())
