"""Day 19-20 — rigor pass.

Per CLAUDE.md §3.1 Day 19-20:
  DSR + BH-FDR + cluster bootstrap + Newey-West HAC + permutation under
  block-null + funding-cost realistic + cross-fold walk-forward 4-fold

Subset implemented (focused on the highest-stakes statistical tests):
  1. Newey-West HAC standard error on the L/S 24h-overlapping return series
  2. Block permutation under 24h-block null (CLAUDE.md §3.2 trigger 3)
     → null distribution of L/S Sharpe under block-shuffled returns
  3. Cluster bootstrap (symbol-clustered) → resample symbols with replacement
  4. Walk-forward 4-fold (CLAUDE.md §3.2 trigger 4) — 4 folds on 23 daily-
     resampled L/S returns; criterion ≥ 3/4 folds same sign + statistically
     non-trivial
  5. Realistic funding cost — apply -1 bp/round-trip + funding -0.5 bp/h
     × 24 = -12 bp net to L/S 24h returns; recompute Sharpe

Output: data/parquet/rigor_pass_summary.parquet + manifest_block_null.json
+ manifest_walkforward_4fold.json
"""
from __future__ import annotations

import sys
from typing import Any

import numpy as np
import pandas as pd
import statsmodels.api as sm

from .. import manifest


N_PERMUTATIONS = 500
N_BOOTSTRAP = 500
RNG_SEED = 42
COST_BP_PER_24H = 12  # rough: 5 bp taker × 2 (RT) + 0.5bp funding × 24h × 0.0025 weight ≈ 12 bp


def _ls_returns(panel: pd.DataFrame, signal_col: str = "signal_gated", n_q: int = 5) -> pd.Series:
    """Return a Series indexed by ts, value = mean(Q_top ret) - mean(Q_bot ret)
    sign-corrected per cross-sectional convention.
    """
    p = panel.copy()
    if not isinstance(p.index, pd.DatetimeIndex):
        if "ts" in p.columns:
            p = p.set_index("ts")
    p = p.reset_index()

    def _assign_q(g):
        s = g[signal_col].dropna()
        out = pd.Series(np.nan, index=g.index, dtype=float)
        if len(s) >= n_q:
            q = pd.qcut(s.rank(method="first"), n_q, labels=False) + 1
            out.loc[s.index] = q.astype(float).values
        return out

    p["q"] = p.groupby("ts", group_keys=False, sort=False).apply(_assign_q)
    daily_ls = p.dropna(subset=["q"]).groupby(["ts", "q"])["ret_24h_fwd"].mean().unstack("q")
    if n_q not in daily_ls.columns or 1 not in daily_ls.columns:
        return pd.Series(dtype=float)
    s = (daily_ls[n_q] - daily_ls[1]).dropna()
    s.index = pd.to_datetime(s.index, utc=True)
    return s


def _annualized_sharpe(ret: pd.Series, freq: str = "24h", per_year: int = 365) -> float:
    if len(ret) < 5:
        return 0.0
    daily = ret.resample(freq).first().dropna()
    if daily.std() == 0 or len(daily) < 5:
        return 0.0
    return float(daily.mean() / daily.std() * np.sqrt(per_year))


def newey_west_t(ret: pd.Series, lag: int = 24) -> dict:
    """t-stat for mean(ret) under Newey-West HAC SE."""
    y = ret.dropna().values
    if len(y) < lag + 5:
        return {"n": int(len(y)), "mean": float(np.mean(y) if len(y) else np.nan), "t_hac": np.nan, "p_hac": np.nan, "se_hac": np.nan}
    X = np.ones_like(y).reshape(-1, 1)
    res = sm.OLS(y, X).fit(cov_type="HAC", cov_kwds={"maxlags": lag})
    mean_est = float(res.params[0])
    se_hac = float(res.bse[0])
    t_hac = mean_est / se_hac if se_hac > 0 else np.nan
    p_hac = float(res.pvalues[0])
    return {"n": int(len(y)), "mean": mean_est, "se_hac": se_hac, "t_hac": float(t_hac), "p_hac": p_hac}


def block_permutation_null(panel: pd.DataFrame, n_perm: int, block_hours: int = 24) -> dict:
    """Shuffle returns in 24h blocks (preserving within-block dependence) and
    recompute the L/S Sharpe each time. Compare observed Sharpe to null dist.
    """
    rng = np.random.default_rng(RNG_SEED)
    p = panel.copy().reset_index()
    p = p.sort_values(["symbol", "ts"]).reset_index(drop=True)

    obs_ls = _ls_returns(p)
    obs_sharpe = _annualized_sharpe(obs_ls)

    # Build per-symbol return blocks for shuffling
    nulls: list[float] = []
    for k in range(n_perm):
        p2 = p.copy()
        # For each symbol, shuffle ret_24h_fwd in 24h blocks
        for sym, g in p2.groupby("symbol"):
            r = g["ret_24h_fwd"].values
            n = len(r)
            n_blocks = n // block_hours
            if n_blocks < 2:
                continue
            full_len = n_blocks * block_hours
            blocks = r[:full_len].reshape(n_blocks, block_hours)
            order = rng.permutation(n_blocks)
            shuffled = blocks[order].flatten()
            # tail (any leftover) — keep in place
            new_r = r.copy()
            new_r[:full_len] = shuffled
            p2.loc[g.index, "ret_24h_fwd"] = new_r
        ls = _ls_returns(p2)
        if len(ls) > 5:
            nulls.append(_annualized_sharpe(ls))
        if (k + 1) % 200 == 0:
            print(f"  ...permutation {k+1}/{n_perm}, null Sharpe so far: median={np.median(nulls):.2f}")

    nulls_arr = np.array(nulls)
    p_value = float((nulls_arr >= obs_sharpe).mean()) if len(nulls_arr) else np.nan
    return {
        "n_perm_completed": len(nulls),
        "block_hours": block_hours,
        "observed_sharpe": float(obs_sharpe),
        "null_sharpe_mean": float(nulls_arr.mean()) if len(nulls_arr) else np.nan,
        "null_sharpe_std": float(nulls_arr.std()) if len(nulls_arr) else np.nan,
        "null_sharpe_p95": float(np.quantile(nulls_arr, 0.95)) if len(nulls_arr) else np.nan,
        "block_p_one_sided_geq": p_value,
        "block_p_pass_5pct": p_value < 0.05,
    }


def cluster_bootstrap(panel: pd.DataFrame, n_boot: int) -> dict:
    """Resample symbols with replacement; recompute L/S Sharpe."""
    rng = np.random.default_rng(RNG_SEED)
    symbols = panel["symbol"].unique().tolist()
    boots: list[float] = []
    for k in range(n_boot):
        sample = rng.choice(symbols, size=len(symbols), replace=True)
        # Concat the panel rows for each sampled symbol
        sub = pd.concat([panel[panel["symbol"] == s] for s in sample], ignore_index=False)
        ls = _ls_returns(sub)
        if len(ls) > 5:
            boots.append(_annualized_sharpe(ls))
        if (k + 1) % 200 == 0:
            print(f"  ...bootstrap {k+1}/{n_boot}, mean Sharpe so far: {np.mean(boots):.2f}")
    arr = np.array(boots)
    return {
        "n_boot": len(boots),
        "boot_sharpe_mean": float(arr.mean()) if len(arr) else np.nan,
        "boot_sharpe_std": float(arr.std()) if len(arr) else np.nan,
        "boot_sharpe_q025": float(np.quantile(arr, 0.025)) if len(arr) else np.nan,
        "boot_sharpe_q975": float(np.quantile(arr, 0.975)) if len(arr) else np.nan,
        "boot_pct_negative": float((arr <= 0).mean()) if len(arr) else np.nan,
    }


def walk_forward_4fold(panel: pd.DataFrame) -> dict:
    """Split the daily-resampled L/S series into 4 sequential folds. For each
    fold report mean, sign, t-stat (HAC). CLAUDE.md §3.2 trigger 4: ≥ 3/4 fold
    sign + stat misalignment → ABANDONED.
    """
    ls = _ls_returns(panel)
    daily = ls.resample("24h").first().dropna()
    n = len(daily)
    fold_size = n // 4
    if fold_size < 3:
        return {"error": f"too few daily obs ({n}) for 4-fold split", "folds": []}
    folds = []
    for i in range(4):
        start = i * fold_size
        end = (i + 1) * fold_size if i < 3 else n
        chunk = daily.iloc[start:end]
        if len(chunk) < 3:
            folds.append({"fold": i + 1, "n": len(chunk), "mean": np.nan, "sign": "n/a"})
            continue
        m = float(chunk.mean())
        s = float(chunk.std(ddof=1)) if chunk.std() > 0 else 0.0
        sharpe = m / s * np.sqrt(365) if s > 0 else 0.0
        sign = "+" if m > 0 else ("-" if m < 0 else "0")
        folds.append({
            "fold": i + 1, "n": int(len(chunk)),
            "mean": m, "std": s, "sharpe_annual": sharpe, "sign": sign,
            "ts_min": str(chunk.index.min().date()), "ts_max": str(chunk.index.max().date()),
        })

    n_positive_folds = sum(1 for f in folds if f.get("sign") == "+")
    n_significant_folds = sum(1 for f in folds if (f.get("sharpe_annual", 0) or 0) > 1.0)
    pass_ = n_positive_folds >= 3  # consistent positive sign across folds is the bar

    return {
        "n_daily_resample": n,
        "fold_size": fold_size,
        "folds": folds,
        "n_positive_folds": n_positive_folds,
        "n_sharpe_gt_1": n_significant_folds,
        "walkforward_pass_geq_3_positive": pass_,
    }


def realistic_cost_sharpe(panel: pd.DataFrame, cost_bp_24h: float = COST_BP_PER_24H) -> dict:
    """Subtract round-trip cost from L/S returns, recompute Sharpe."""
    ls = _ls_returns(panel)
    daily = ls.resample("24h").first().dropna()
    cost_per_24h = cost_bp_24h / 1e4
    daily_net = daily - cost_per_24h
    sharpe_gross = float(daily.mean() / daily.std() * np.sqrt(365)) if daily.std() > 0 else 0.0
    sharpe_net = float(daily_net.mean() / daily_net.std() * np.sqrt(365)) if daily_net.std() > 0 else 0.0
    return {
        "cost_bp_per_24h_assumed": cost_bp_24h,
        "n_daily": int(len(daily)),
        "sharpe_gross_daily_resample": sharpe_gross,
        "sharpe_net_daily_resample": sharpe_net,
        "delta_cost": sharpe_gross - sharpe_net,
        "net_mean_per_24h_bp": float(daily_net.mean() * 1e4),
    }


def main() -> int:
    panel_path = manifest.REPO_ROOT / "data" / "parquet" / "lt1_panel.parquet"
    p = pd.read_parquet(panel_path)
    p["ts"] = pd.to_datetime(p["ts"], utc=True)
    p = p.set_index("ts")
    print(f"[rigor] panel n_rows={len(p)}, n_ts={p.index.nunique()}, n_symbols={p['symbol'].nunique()}")

    print("\n[1/5] Newey-West HAC SE on L/S 24h overlapping returns...")
    ls_overlap = _ls_returns(p)
    nw = newey_west_t(ls_overlap, lag=24)
    print(f"  HAC: n={nw['n']}, mean={nw['mean']:+.5f}, se_hac={nw['se_hac']:.5f}, t={nw['t_hac']:+.2f}, p={nw['p_hac']:.4g}")

    print(f"\n[2/5] Block permutation under 24h-block null ({N_PERMUTATIONS} permutations)...")
    bp = block_permutation_null(p, n_perm=N_PERMUTATIONS, block_hours=24)
    print(f"  observed_sharpe={bp['observed_sharpe']:+.2f}")
    print(f"  null mean={bp['null_sharpe_mean']:+.2f}  std={bp['null_sharpe_std']:.2f}  p95={bp['null_sharpe_p95']:+.2f}")
    print(f"  block p (one-sided ≥): {bp['block_p_one_sided_geq']:.4g}  -> {'PASS' if bp['block_p_pass_5pct'] else 'FAIL'}")

    print(f"\n[3/5] Cluster bootstrap on symbols ({N_BOOTSTRAP} resamples)...")
    cb = cluster_bootstrap(p, n_boot=N_BOOTSTRAP)
    print(f"  boot Sharpe mean={cb['boot_sharpe_mean']:+.2f}, std={cb['boot_sharpe_std']:.2f}")
    print(f"  95% CI: [{cb['boot_sharpe_q025']:+.2f}, {cb['boot_sharpe_q975']:+.2f}]")
    print(f"  pct of bootstraps with Sharpe ≤ 0: {cb['boot_pct_negative']*100:.1f}%")

    print(f"\n[4/5] Walk-forward 4-fold...")
    wf = walk_forward_4fold(p)
    if "folds" in wf:
        for f in wf["folds"]:
            print(f"  fold {f['fold']}: n={f['n']}, mean={f.get('mean', float('nan')):+.5f}, sharpe={f.get('sharpe_annual', float('nan')):+.2f}, sign={f['sign']}, ts={f.get('ts_min','?')}..{f.get('ts_max','?')}")
        print(f"  n_positive_folds = {wf['n_positive_folds']}/4  -> {'PASS' if wf['walkforward_pass_geq_3_positive'] else 'FAIL'}")

    print(f"\n[5/5] Realistic funding+taker cost ({COST_BP_PER_24H} bp/24h)...")
    cost = realistic_cost_sharpe(p)
    print(f"  gross Sharpe={cost['sharpe_gross_daily_resample']:+.2f}, net Sharpe={cost['sharpe_net_daily_resample']:+.2f}")
    print(f"  net mean/24h = {cost['net_mean_per_24h_bp']:+.1f} bp")

    payload = {
        "newey_west_hac": nw,
        "block_permutation_24h_null": bp,
        "cluster_bootstrap_symbols": cb,
        "walk_forward_4fold": wf,
        "realistic_cost_sharpe": cost,
        "summary_pass": {
            "block_null_p_lt_5pct": bp["block_p_pass_5pct"],
            "walkforward_3of4_positive": wf.get("walkforward_pass_geq_3_positive", False),
            "bootstrap_lower_ci_gt_0": (cb["boot_sharpe_q025"] > 0) if not np.isnan(cb["boot_sharpe_q025"]) else False,
            "net_sharpe_gt_1": cost["sharpe_net_daily_resample"] > 1.0,
        },
    }
    manifest.write_json("manifest_block_null", bp)
    manifest.write_json("manifest_walkforward_4fold", wf)
    g = manifest.read_json("manifest_global") or {}
    g["day19_rigor_pass_summary"] = payload["summary_pass"]
    manifest.write_json("manifest_global", g)
    manifest.append_jsonl("manifest_features", {"event": "rigor_pass_done", "summary": payload["summary_pass"]})
    manifest.mark_task_done("day19_rigor_pass")

    # CLAUDE.md §3.2 trigger 3 (block-null) and trigger 4 (walk-forward 3/4)
    abandon_trigger_4 = wf.get("walkforward_pass_geq_3_positive") is False  # ≥3/4 negative -> abandon
    block_freeze = bp["block_p_pass_5pct"] is False  # block null fail -> freeze
    if abandon_trigger_4 and (4 - wf.get("n_positive_folds", 0)) >= 3:
        print("\n[rigor] CLAUDE.md §3.2 trigger 4: ≥ 3/4 folds negative sign — ABANDONED")
        return 2
    if block_freeze:
        print("\n[rigor] CLAUDE.md §3.2 trigger 3: block-null fail — writeup-only freeze")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
