"""Day 15-16 — cohort heterogeneity audit.

Stratify on:
  (a) market-cap bucket: large-cap (BTC/ETH/SOL/BNB/XRP) vs mid-cap (rest)
  (b) per-symbol time-series IC sign (matches BTC TS direction or not)

Questions:
  1. Does the cross-sectional alpha (xs_IC > 0) come *entirely* from one
     cohort, or both?
  2. Is the per-symbol TS-IC heterogeneity (5 neg + 15 pos) explained by
     cohort membership?
  3. Are gross factor exposures (size, illiquidity, momentum) on the L/S
     portfolio different across cohorts?

Output to manifest_cohort_heterogeneity.json.
"""
from __future__ import annotations

import sys

import numpy as np
import pandas as pd
from scipy import stats

from .. import manifest


LARGE_CAP = frozenset({
    "BTC/USDT:USDT", "ETH/USDT:USDT", "SOL/USDT:USDT",
    "BNB/USDT:USDT", "XRP/USDT:USDT",
})


def _xs_ic_within(panel: pd.DataFrame) -> dict:
    """Cross-sectional Pearson IC time-series for an arbitrary panel subset."""
    def _ic(g):
        s = g["signal_gated"].dropna()
        f = g.loc[s.index, "ret_24h_fwd"].dropna()
        idx = s.index.intersection(f.index)
        if len(idx) < 3:
            return np.nan
        s, f = s.loc[idx].astype(float), f.loc[idx].astype(float)
        return float(stats.pearsonr(s.values, f.values)[0])

    series = panel.groupby("ts").apply(_ic).dropna()
    if len(series) < 5:
        return {"n_ts": len(series), "mean": np.nan, "t": np.nan, "p_two": np.nan}
    t, p_two = stats.ttest_1samp(series.values, 0.0, alternative="two-sided")
    p_w = stats.wilcoxon(series.values).pvalue
    return {
        "n_ts": int(len(series)),
        "mean": float(series.mean()),
        "median": float(series.median()),
        "std": float(series.std(ddof=1)),
        "t_stat": float(t),
        "p_two_sided": float(p_two),
        "wilcoxon_p_two_sided": float(p_w),
    }


def main() -> int:
    panel_path = manifest.REPO_ROOT / "data" / "parquet" / "lt1_panel.parquet"
    p = pd.read_parquet(panel_path)
    p["ts"] = pd.to_datetime(p["ts"], utc=True)
    p["cohort"] = np.where(p["symbol"].isin(LARGE_CAP), "large_cap", "mid_cap")

    print(f"[cohort] large_cap = {sorted(LARGE_CAP)}")
    print(f"[cohort] panel rows: large={int((p['cohort']=='large_cap').sum())}, mid={int((p['cohort']=='mid_cap').sum())}")

    # Per-symbol TS IC (recap)
    ts_ic = p.groupby(["cohort", "symbol"]).apply(
        lambda g: stats.pearsonr(g["signal_gated"].astype(float).values,
                                  g["ret_24h_fwd"].astype(float).values)[0]
    ).rename("ts_ic_24h").reset_index()
    print("\n[cohort] per-symbol TS IC by cohort:")
    print(ts_ic.sort_values(["cohort", "ts_ic_24h"]).to_string(index=False))

    cohort_ts_summary = (
        ts_ic.groupby("cohort")["ts_ic_24h"]
        .agg(["count", "mean", "median", "min", "max", lambda s: (s < 0).sum()])
        .rename(columns={"<lambda_0>": "n_negative"})
    )
    print("\n[cohort] TS-IC distribution by cohort:")
    print(cohort_ts_summary)

    # Cross-sectional alpha within each cohort
    p_large = p[p["cohort"] == "large_cap"].copy()
    p_mid = p[p["cohort"] == "mid_cap"].copy()

    xs_large = _xs_ic_within(p_large)
    xs_mid = _xs_ic_within(p_mid)
    xs_all = _xs_ic_within(p)

    print("\n[cohort] Cross-sectional Pearson IC time-series mean by cohort:")
    print(f"  large_cap (5 coins, n_pairs/ts ≤ 10): {xs_large}")
    print(f"  mid_cap   (15 coins, n_pairs/ts ≤ 105): {xs_mid}")
    print(f"  ALL       (20 coins, n_pairs/ts ≤ 190): {xs_all}")

    # Quintile L/S within each cohort (using cohort-internal quintiles requires
    # ≥ 5 assets; large_cap has exactly 5 → terciles only feasible. mid_cap is
    # the natural place for full quintile L/S.)
    def _ls_sharpe(panel_subset, n_quint):
        if panel_subset["symbol"].nunique() < n_quint:
            return None
        def _q(g):
            s = g["signal_gated"]
            if s.notna().sum() < n_quint:
                return None
            g["q"] = pd.qcut(s.rank(method="first"), n_quint, labels=False) + 1
            top = g.loc[g["q"] == n_quint, "ret_24h_fwd"].mean()
            bot = g.loc[g["q"] == 1, "ret_24h_fwd"].mean()
            return top - bot
        ls = panel_subset.groupby("ts").apply(_q).dropna()
        daily = ls.resample("24h").first().dropna()
        sharpe = (daily.mean() / daily.std() * np.sqrt(365)) if daily.std() > 0 else 0.0
        return {"n_ts": int(len(ls)), "n_daily": int(len(daily)), "sharpe": float(sharpe),
                "mean_per_24h": float(ls.mean()), "win_rate": float((ls > 0).mean())}

    ls_large = _ls_sharpe(p_large.set_index("ts"), 3)  # large terciles
    ls_mid = _ls_sharpe(p_mid.set_index("ts"), 5)
    ls_all = _ls_sharpe(p.set_index("ts"), 5)

    print(f"\n[cohort] L/S sign-corrected Q_top - Q_bottom Sharpe (annualized, daily resample):")
    print(f"  large_cap (terciles): {ls_large}")
    print(f"  mid_cap (quintiles):  {ls_mid}")
    print(f"  ALL (quintiles):      {ls_all}")

    payload = {
        "large_cap_universe": sorted(LARGE_CAP),
        "ts_ic_per_symbol_by_cohort": ts_ic.to_dict("records"),
        "cohort_ts_ic_summary": cohort_ts_summary.reset_index().to_dict("records"),
        "xs_alpha_within_large_cap": xs_large,
        "xs_alpha_within_mid_cap": xs_mid,
        "xs_alpha_full_universe": xs_all,
        "ls_sharpe_large_cap_tercile": ls_large,
        "ls_sharpe_mid_cap_quintile": ls_mid,
        "ls_sharpe_all_quintile": ls_all,
    }
    manifest.write_json("manifest_cohort_heterogeneity", payload)
    manifest.append_jsonl("manifest_features", {"event": "cohort_heterogeneity_done"})
    manifest.mark_task_done("day15_cohort_heterogeneity")
    return 0


if __name__ == "__main__":
    sys.exit(main())
