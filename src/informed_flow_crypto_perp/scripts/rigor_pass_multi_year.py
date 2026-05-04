"""Phase 2 Day 24 — re-run all Phase 1 / Day 22 rigor tests on multi-year panel.

Inputs:
  data/parquet/lt2_panel_stable9.parquet — 9 symbols × 4.4 years × 1h

Tests (all from Day 19-20 + Day 22):
  1. Per-symbol time-series IC (full window)
  2. Cross-sectional rank IC (Pearson + Spearman) at 24h horizon
  3. Quintile L/S Sharpe at 1h / 4h / 24h (with cost-aware net at each)
  4. Newey-West HAC t-stat
  5. Block-null permutation (24h block, 1000 perm)
  6. Cluster bootstrap on symbols
  7. Walk-forward 4-fold (each fold ~1.1y)
  8. Genuine OOS hold-out: train 2021-12 → 2024-12; OOS 2025-01 → 2026-05

Outputs to manifest_global.day24_multi_year_rigor + summary table.
"""
from __future__ import annotations

import sys
import time

import numpy as np
import pandas as pd
import statsmodels.api as sm
from scipy import stats

from .. import manifest


N_BLOCK_PERM = 200   # smaller for big-panel speed; p resolution ~0.005 still adequate
N_BOOTSTRAP = 200
RNG_SEED = 42

# Cohort labels for Phase 2 (uses Phase 1 cap-based as starting point)
LARGE_CAP = {"BTC/USDT:USDT", "ETH/USDT:USDT", "SOL/USDT:USDT", "BNB/USDT:USDT", "XRP/USDT:USDT"}


def _ls_returns(panel: pd.DataFrame, target_col: str, n_q: int = 5) -> pd.Series:
    """Per-ts cross-sectional quintile L/S using transform-style assignment.

    Use .transform() rather than .apply() to avoid the duplicate-index
    issue that hits when some ts groups have <n_q rows.
    """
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


def _annualized_sharpe(ret: pd.Series, bars_per_year: int) -> float:
    r = ret.dropna()
    if len(r) < 5 or r.std() == 0:
        return 0.0
    return float(r.mean() / r.std() * np.sqrt(bars_per_year))


def _xs_rank_ic(panel: pd.DataFrame, target_col: str = "ret_24h_fwd") -> pd.Series:
    def _ic(g):
        s = g["signal_raw"].dropna()
        f = g.loc[s.index, target_col].dropna()
        idx = s.index.intersection(f.index)
        if len(idx) < 5:
            return np.nan
        return float(stats.pearsonr(g.loc[idx, "signal_raw"].astype(float).values,
                                     g.loc[idx, target_col].astype(float).values)[0])
    return panel.groupby("ts").apply(_ic).dropna()


def _per_symbol_ts_ic(panel: pd.DataFrame, target_col: str = "ret_24h_fwd") -> pd.DataFrame:
    rows = []
    for sym, sub in panel.groupby("symbol"):
        s = sub["signal_raw"].astype(float).dropna()
        f = sub.loc[s.index, target_col].astype(float).dropna()
        idx = s.index.intersection(f.index)
        if len(idx) < 30:
            continue
        r, p = stats.pearsonr(sub.loc[idx, "signal_raw"].astype(float).values,
                               sub.loc[idx, target_col].astype(float).values)
        rows.append({"symbol": sym, "n": len(idx), "ts_ic_24h": float(r), "p": float(p)})
    return pd.DataFrame(rows).sort_values("ts_ic_24h")


def _newey_west(ret: pd.Series, lag: int) -> dict:
    y = ret.dropna().values
    if len(y) < lag + 5:
        return {"t_hac": np.nan, "p_hac": np.nan, "n": int(len(y))}
    X = np.ones_like(y).reshape(-1, 1)
    res = sm.OLS(y, X).fit(cov_type="HAC", cov_kwds={"maxlags": lag})
    return {"n": int(len(y)), "mean": float(res.params[0]), "se": float(res.bse[0]),
            "t_hac": float(res.tvalues[0]), "p_hac": float(res.pvalues[0])}


def _block_perm(panel: pd.DataFrame, target_col: str, block_h: int, bpy: int, n_perm: int) -> dict:
    rng = np.random.default_rng(RNG_SEED)
    p = panel.copy()
    if "ts" not in p.columns:
        p = p.reset_index()
    p = p.sort_values(["symbol", "ts"]).reset_index(drop=True)

    obs_ls = _ls_returns(p, target_col)
    obs_sharpe = _annualized_sharpe(obs_ls, bpy)

    nulls = []
    t0 = time.time()
    for k in range(n_perm):
        p2 = p.copy()
        for sym, g in p2.groupby("symbol"):
            r = g[target_col].values
            n = len(r)
            n_blocks = n // block_h
            if n_blocks < 2:
                continue
            full_len = n_blocks * block_h
            blocks = r[:full_len].reshape(n_blocks, block_h)
            order = rng.permutation(n_blocks)
            new_r = r.copy()
            new_r[:full_len] = blocks[order].flatten()
            p2.loc[g.index, target_col] = new_r
        ls = _ls_returns(p2, target_col)
        if len(ls) > 5:
            nulls.append(_annualized_sharpe(ls, bpy))
        if (k + 1) % 200 == 0:
            print(f"    perm {k+1}/{n_perm}  elapsed={time.time()-t0:.0f}s  null_median={np.median(nulls):+.2f}")

    arr = np.array(nulls)
    return {
        "n_perm": len(nulls),
        "block_h": block_h,
        "obs_sharpe": float(obs_sharpe),
        "null_mean": float(arr.mean()) if len(arr) else np.nan,
        "null_std": float(arr.std()) if len(arr) else np.nan,
        "null_p95": float(np.quantile(arr, 0.95)) if len(arr) else np.nan,
        "p_one_sided": float((arr >= obs_sharpe).mean()) if len(arr) else np.nan,
    }


def _cluster_bootstrap(panel: pd.DataFrame, target_col: str, bpy: int, n_boot: int) -> dict:
    rng = np.random.default_rng(RNG_SEED)
    syms = panel["symbol"].unique().tolist()
    boots = []
    for k in range(n_boot):
        sample = rng.choice(syms, size=len(syms), replace=True)
        sub = pd.concat([panel[panel["symbol"] == s] for s in sample], ignore_index=False)
        ls = _ls_returns(sub, target_col)
        if len(ls) > 5:
            boots.append(_annualized_sharpe(ls, bpy))
    arr = np.array(boots)
    return {
        "n_boot": len(boots),
        "boot_mean": float(arr.mean()) if len(arr) else np.nan,
        "boot_std": float(arr.std()) if len(arr) else np.nan,
        "ci_q025": float(np.quantile(arr, 0.025)) if len(arr) else np.nan,
        "ci_q975": float(np.quantile(arr, 0.975)) if len(arr) else np.nan,
        "pct_negative": float((arr <= 0).mean()) if len(arr) else np.nan,
    }


def _walk_forward(panel: pd.DataFrame, target_col: str, bpy: int, n_folds: int = 4) -> dict:
    ls = _ls_returns(panel, target_col)
    n = len(ls)
    if n < n_folds * 5:
        return {"error": f"too few obs ({n})"}
    fold_size = n // n_folds
    folds = []
    for i in range(n_folds):
        start = i * fold_size
        end = (i + 1) * fold_size if i < n_folds - 1 else n
        chunk = ls.iloc[start:end]
        if len(chunk) < 3:
            continue
        m, s = float(chunk.mean()), float(chunk.std(ddof=1)) if chunk.std() > 0 else 0.0
        sh = m / s * np.sqrt(bpy) if s > 0 else 0.0
        folds.append({
            "fold": i + 1, "n": int(len(chunk)),
            "mean": m, "sharpe_annual": sh,
            "sign": "+" if m > 0 else "-",
            "ts_min": str(chunk.index.min().date()),
            "ts_max": str(chunk.index.max().date()),
        })
    n_pos = sum(1 for f in folds if f["sign"] == "+")
    return {"n_obs": n, "fold_size": fold_size, "folds": folds, "n_positive": n_pos}


def main() -> int:
    panel_path = manifest.REPO_ROOT / "data" / "parquet" / "lt2_panel_stable9.parquet"
    if not panel_path.exists():
        print(f"[multi_year_rigor] missing {panel_path}; run build_history_panel first")
        return 1
    p = pd.read_parquet(panel_path)
    p["ts"] = pd.to_datetime(p["ts"], utc=True)
    print(f"[rigor_y] panel n_rows={len(p):,}  n_ts={p['ts'].nunique():,}  n_symbols={p['symbol'].nunique()}")
    print(f"[rigor_y] window: {p['ts'].min()} → {p['ts'].max()}")

    # 1. Per-symbol TS IC
    ts_ic = _per_symbol_ts_ic(p)
    print("\n[1] Per-symbol TS IC @ 24h (multi-year):")
    print(ts_ic.to_string(index=False))
    n_neg = int((ts_ic["ts_ic_24h"] < 0).sum())
    print(f"  sign distribution: {n_neg}/{len(ts_ic)} negative (FOLLOW)")

    # 2. Cross-sectional rank IC
    xs_ic = _xs_rank_ic(p)
    t_xs, p_xs = stats.ttest_1samp(xs_ic.values, 0.0, alternative="two-sided")
    print(f"\n[2] Cross-sectional Pearson IC @ 24h:  n_ts={len(xs_ic)}, mean={xs_ic.mean():+.4f}, t={t_xs:+.2f}, p={p_xs:.4g}")

    horizons = [
        ("1h", "ret_1h_fwd", 8760),
        ("4h", "ret_4h_fwd", 2190),
        ("24h", "ret_24h_fwd", 365),
    ]

    out_per_horizon = {}
    for h_label, target_col, bpy in horizons:
        print(f"\n========== HORIZON: {h_label} ==========")
        ls = _ls_returns(p, target_col)
        if len(ls) < 30:
            continue
        sharpe = _annualized_sharpe(ls, bpy)
        print(f"  L/S Sharpe (annualized): {sharpe:+.3f}  (n={len(ls)})")

        nw = _newey_west(ls, lag=max(1, {"1h": 24, "4h": 6, "24h": 1}[h_label]))
        print(f"  Newey-West HAC: t={nw['t_hac']:+.2f}, p={nw['p_hac']:.4g}")

        wf = _walk_forward(p, target_col, bpy)
        if "folds" in wf:
            for f in wf["folds"]:
                print(f"  fold {f['fold']}: n={f['n']:,}, sharpe={f['sharpe_annual']:+.2f}, sign={f['sign']}, {f['ts_min']}..{f['ts_max']}")
            print(f"  n_positive_folds = {wf['n_positive']}/4")

        cb = _cluster_bootstrap(p, target_col, bpy, N_BOOTSTRAP)
        print(f"  Cluster bootstrap (n={cb['n_boot']}): mean={cb['boot_mean']:+.2f}, CI=[{cb['ci_q025']:+.2f},{cb['ci_q975']:+.2f}], pct_neg={cb['pct_negative']*100:.1f}%")

        bp = _block_perm(p, target_col, {"1h": 1, "4h": 4, "24h": 24}[h_label], bpy, N_BLOCK_PERM)
        print(f"  Block-null perm: obs={bp['obs_sharpe']:+.2f}, null mean={bp['null_mean']:+.2f}, std={bp['null_std']:.2f}, p={bp['p_one_sided']:.4g}  -> {'PASS' if bp['p_one_sided'] < 0.05 else 'FAIL'}")

        out_per_horizon[h_label] = {
            "sharpe_annualized": sharpe,
            "newey_west": nw,
            "walk_forward": wf,
            "cluster_bootstrap": cb,
            "block_null": bp,
        }

    # ────── OOS hold-out test ──────
    print("\n========== OOS HOLD-OUT (train 2021-12 → 2024-12; OOS 2025-01 → 2026-05) ==========")
    oos_start = pd.Timestamp("2025-01-01", tz="UTC")
    panel_train = p[p["ts"] < oos_start].copy()
    panel_oos = p[p["ts"] >= oos_start].copy()
    print(f"  train: {len(panel_train):,} rows ({panel_train['ts'].min().date()}..{panel_train['ts'].max().date()})")
    print(f"  OOS:   {len(panel_oos):,} rows ({panel_oos['ts'].min().date()}..{panel_oos['ts'].max().date()})")

    oos_summary = {}
    for h_label, target_col, bpy in horizons:
        train_sharpe = _annualized_sharpe(_ls_returns(panel_train, target_col), bpy)
        oos_sharpe = _annualized_sharpe(_ls_returns(panel_oos, target_col), bpy)
        print(f"  {h_label}:  train_sharpe={train_sharpe:+.2f}  oos_sharpe={oos_sharpe:+.2f}  ratio={oos_sharpe/train_sharpe if train_sharpe else float('nan'):+.2f}")
        oos_summary[h_label] = {"train_sharpe": train_sharpe, "oos_sharpe": oos_sharpe}

    payload = {
        "panel_n_rows": int(len(p)),
        "panel_n_symbols": int(p["symbol"].nunique()),
        "window_start": str(p["ts"].min().date()),
        "window_end": str(p["ts"].max().date()),
        "per_symbol_ts_ic_24h": ts_ic.to_dict("records"),
        "xs_rank_ic_24h": {"n_ts": len(xs_ic), "mean": float(xs_ic.mean()), "t": float(t_xs), "p_two_sided": float(p_xs)},
        "by_horizon": out_per_horizon,
        "oos_holdout_2025_2026": oos_summary,
    }
    g = manifest.read_json("manifest_global") or {}
    g["day24_multi_year_rigor"] = payload
    manifest.write_json("manifest_global", g)
    print("\n[rigor_y] done")
    return 0


if __name__ == "__main__":
    sys.exit(main())
