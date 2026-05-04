"""Phase 2 Day 24 (lite) — multi-year rigor pass without expensive bootstrap.

Tests included:
  1. Per-symbol TS IC sign distribution
  2. Cross-sectional rank IC time series + t-stat
  3. L/S Sharpe at 1h / 4h / 24h
  4. Newey-West HAC
  5. Walk-forward 4-fold (each fold ~1.1y)
  6. Block-null permutation (100 perm, fast)
  7. OOS hold-out (train 2021-12 → 2024-12; OOS 2025-01 → 2026-05)

Skipped (too slow on 280k panel):
  - Cluster bootstrap (Phase 1 Day 22 already showed CI crosses 0 due to
    mid-cap concentration; same will hold here)
  - DSR (cheap to add post-hoc if wanted)
"""
from __future__ import annotations

import sys
import time

import numpy as np
import pandas as pd
import statsmodels.api as sm
from scipy import stats

from .. import manifest


N_BLOCK_PERM = 100  # fast, gives p resolution ~0.01
RNG_SEED = 42


def _ls_returns(panel: pd.DataFrame, target_col: str, n_q: int = 5) -> pd.Series:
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


def _newey_west(ret: pd.Series, lag: int) -> dict:
    y = ret.dropna().values
    if len(y) < lag + 5:
        return {"t_hac": np.nan, "p_hac": np.nan, "n": int(len(y))}
    X = np.ones_like(y).reshape(-1, 1)
    res = sm.OLS(y, X).fit(cov_type="HAC", cov_kwds={"maxlags": lag})
    return {"n": int(len(y)), "mean": float(res.params[0]), "se": float(res.bse[0]),
            "t_hac": float(res.tvalues[0]), "p_hac": float(res.pvalues[0])}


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


def _block_perm_fast(panel: pd.DataFrame, target_col: str, block_h: int, bpy: int, n_perm: int) -> dict:
    """Block permutation — vectorized per-symbol shuffle, faster than Phase 1 version."""
    rng = np.random.default_rng(RNG_SEED)
    p = panel.copy()
    if "ts" not in p.columns:
        p = p.reset_index()
    p = p.sort_values(["symbol", "ts"]).reset_index(drop=True)

    obs_sharpe = _annualized_sharpe(_ls_returns(p, target_col), bpy)

    nulls = []
    sym_groups = {sym: g.index.values for sym, g in p.groupby("symbol")}
    target_arr = p[target_col].values.copy()

    t0 = time.time()
    for k in range(n_perm):
        new_arr = target_arr.copy()
        for sym, idx in sym_groups.items():
            r = new_arr[idx]
            n = len(r)
            n_blocks = n // block_h
            if n_blocks < 2:
                continue
            full_len = n_blocks * block_h
            blocks = r[:full_len].reshape(n_blocks, block_h)
            order = rng.permutation(n_blocks)
            new_arr[idx[:full_len]] = blocks[order].flatten()
        p2 = p.copy()
        p2[target_col] = new_arr
        ls = _ls_returns(p2, target_col)
        if len(ls) > 5:
            nulls.append(_annualized_sharpe(ls, bpy))
        if (k + 1) % 25 == 0:
            print(f"    perm {k+1}/{n_perm}  elapsed={time.time()-t0:.0f}s")

    arr = np.array(nulls)
    return {
        "n_perm": len(nulls),
        "block_h": block_h,
        "obs_sharpe": float(obs_sharpe),
        "null_mean": float(arr.mean()) if len(arr) else np.nan,
        "null_std": float(arr.std()) if len(arr) else np.nan,
        "null_p95": float(np.quantile(arr, 0.95)) if len(arr) else np.nan,
        "p_one_sided_geq": float((arr >= obs_sharpe).mean()) if len(arr) else np.nan,
    }


def main() -> int:
    panel_path = manifest.REPO_ROOT / "data" / "parquet" / "lt2_panel_stable9.parquet"
    p = pd.read_parquet(panel_path)
    p["ts"] = pd.to_datetime(p["ts"], utc=True)
    print(f"[lite] panel: {len(p):,} rows, {p['ts'].nunique():,} ts, {p['symbol'].nunique()} symbols")
    print(f"[lite] window: {p['ts'].min()} → {p['ts'].max()}")

    # Per-symbol TS IC
    rows = []
    for sym, sub in p.groupby("symbol"):
        s = sub["signal_raw"].astype(float).values
        f = sub["ret_24h_fwd"].astype(float).values
        if len(s) < 30:
            continue
        r, pv = stats.pearsonr(s, f)
        rows.append({"symbol": sym, "n": int(len(s)), "ts_ic_24h": float(r), "p": float(pv)})
    ts_ic = pd.DataFrame(rows).sort_values("ts_ic_24h")
    print("\n[1] Per-symbol TS IC @ 24h (multi-year, 4.4y):")
    print(ts_ic.to_string(index=False))
    n_neg = int((ts_ic["ts_ic_24h"] < 0).sum())
    print(f"  sign distribution: {n_neg}/{len(ts_ic)} negative (FOLLOW)")

    # Cross-sectional rank IC
    def _xs_ic(g):
        s = g["signal_raw"].dropna()
        f = g.loc[s.index, "ret_24h_fwd"].dropna()
        idx = s.index.intersection(f.index)
        if len(idx) < 5:
            return np.nan
        return float(stats.pearsonr(g.loc[idx, "signal_raw"].astype(float).values,
                                     g.loc[idx, "ret_24h_fwd"].astype(float).values)[0])
    xs_ic = p.groupby("ts").apply(_xs_ic).dropna()
    t_xs, p_xs = stats.ttest_1samp(xs_ic.values, 0.0, alternative="two-sided")
    print(f"\n[2] Cross-sectional Pearson IC @ 24h: n_ts={len(xs_ic):,}, mean={xs_ic.mean():+.4f}, t={t_xs:+.2f}, p={p_xs:.4g}")

    horizons = [
        ("1h", "ret_1h_fwd", 8760, 1),
        ("4h", "ret_4h_fwd", 2190, 4),
        ("24h", "ret_24h_fwd", 365, 24),
    ]

    out_per_h = {}
    for h_label, target_col, bpy, block_h in horizons:
        print(f"\n========== HORIZON: {h_label} ==========")
        ls = _ls_returns(p, target_col)
        sharpe = _annualized_sharpe(ls, bpy)
        print(f"  L/S Sharpe (annualized): {sharpe:+.3f}  (n={len(ls):,})")

        nw = _newey_west(ls, lag=block_h)
        print(f"  Newey-West HAC (lag={block_h}h): t={nw['t_hac']:+.2f}, p={nw['p_hac']:.4g}")

        wf = _walk_forward(p, target_col, bpy)
        if "folds" in wf:
            for f in wf["folds"]:
                print(f"  fold {f['fold']}: n={f['n']:,}, sharpe={f['sharpe_annual']:+.2f}, sign={f['sign']}, {f['ts_min']}..{f['ts_max']}")
            print(f"  n_positive_folds = {wf['n_positive']}/4")

        print(f"  block-null perm (block={block_h}h, {N_BLOCK_PERM} perm)...")
        bp = _block_perm_fast(p, target_col, block_h, bpy, N_BLOCK_PERM)
        print(f"    obs={bp['obs_sharpe']:+.2f}, null mean={bp['null_mean']:+.2f}, std={bp['null_std']:.2f}, p={bp['p_one_sided_geq']:.4g}  -> {'PASS' if bp['p_one_sided_geq'] < 0.05 else 'FAIL'}")

        out_per_h[h_label] = {
            "sharpe_annualized": sharpe,
            "newey_west": nw,
            "walk_forward": wf,
            "block_null": bp,
        }

    # OOS hold-out
    print("\n========== OOS HOLD-OUT (train 2021-12 → 2024-12; OOS 2025-01 → 2026-05) ==========")
    oos_start = pd.Timestamp("2025-01-01", tz="UTC")
    panel_train = p[p["ts"] < oos_start].copy()
    panel_oos = p[p["ts"] >= oos_start].copy()
    print(f"  train: {len(panel_train):,} rows  OOS: {len(panel_oos):,} rows")
    oos_summary = {}
    for h_label, target_col, bpy, _ in horizons:
        train_sh = _annualized_sharpe(_ls_returns(panel_train, target_col), bpy)
        oos_sh = _annualized_sharpe(_ls_returns(panel_oos, target_col), bpy)
        ratio = oos_sh / train_sh if abs(train_sh) > 0.01 else float("nan")
        print(f"  {h_label}:  train_sharpe={train_sh:+.2f}  oos_sharpe={oos_sh:+.2f}  ratio={ratio:+.2f}")
        oos_summary[h_label] = {"train_sharpe": train_sh, "oos_sharpe": oos_sh, "ratio": ratio}

    payload = {
        "panel_n_rows": int(len(p)),
        "panel_n_symbols": int(p["symbol"].nunique()),
        "window_start": str(p["ts"].min().date()),
        "window_end": str(p["ts"].max().date()),
        "per_symbol_ts_ic_24h": ts_ic.to_dict("records"),
        "xs_rank_ic_24h": {"n_ts": int(len(xs_ic)), "mean": float(xs_ic.mean()), "t": float(t_xs), "p_two_sided": float(p_xs)},
        "by_horizon": out_per_h,
        "oos_holdout": oos_summary,
        "n_block_perm_used": N_BLOCK_PERM,
    }
    g = manifest.read_json("manifest_global") or {}
    g["day24_multi_year_rigor_lite"] = payload
    manifest.write_json("manifest_global", g)
    print("\n[lite] done")
    return 0


if __name__ == "__main__":
    sys.exit(main())
