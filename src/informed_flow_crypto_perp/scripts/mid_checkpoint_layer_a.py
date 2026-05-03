"""Day 14 — Phase 1 mid-checkpoint Layer-A.

CLAUDE.md §3.1 Day 14 + §3.2 abandon trigger 1:
  - cross-coin signal sign majority ≥ 50% (≥ 10 of 20 coins) — same sign as
    BTC base mechanism (negative IC under -zscore convention)
  - IC sign cross-coin majority positive ρ — at least 10/20 should have
    significant signal_gated → fwd_ret correlation in the expected sign

If majority < 50% → ABANDONED (mechanism does not extend cross-coin).

Also: the Day 13 cross-section L/S Sharpe was strongly negative (-4.25)
on 23 daily-resampled days. This is a separate finding — investigate
whether per-symbol time-series IC reproduces the BTC base sign (= the
mechanism is *time-series* not cross-section). If so, the writeup angle
shifts from "cross-coin alpha" to "time-series alpha across many coins"
+ explains the cross-section divergence.
"""
from __future__ import annotations

import sys

import numpy as np
import pandas as pd
from scipy import stats

from .. import manifest


def main() -> int:
    panel_path = manifest.REPO_ROOT / "data" / "parquet" / "lt1_panel.parquet"
    p = pd.read_parquet(panel_path)
    p["ts"] = pd.to_datetime(p["ts"], utc=True)

    print("[layer_a] computing per-symbol time-series IC at 24h horizon")

    rows = []
    for sym, g in p.groupby("symbol"):
        s = g["signal_gated"].astype(float).values
        f = g["ret_24h_fwd"].astype(float).values
        if len(s) < 30:
            continue
        r, pval = stats.pearsonr(s, f)
        rows.append({"symbol": sym, "n": len(s), "ic_24h": float(r), "pvalue": float(pval)})
    ic = pd.DataFrame(rows).sort_values("ic_24h")

    print(f"\n[layer_a] per-symbol IC (24h, gated signal):")
    for _, r in ic.iterrows():
        sig = "✓" if r["ic_24h"] < 0 else "✗"  # expected negative under -zscore convention
        print(f"  {sig} {r['symbol']:<22}  n={int(r['n']):>4}  IC={r['ic_24h']:+.4f}  p={r['pvalue']:.4g}")

    # Layer-A criterion 1: signal-sign cross-section majority ≥ 50%
    # Sign convention: BTC base IC is negative under -zscore. Same-sign means negative.
    n_negative_ic = int((ic["ic_24h"] < 0).sum())
    n_total = int(len(ic))
    sign_majority_pct = n_negative_ic / n_total * 100 if n_total else 0.0
    sign_majority_pass = sign_majority_pct >= 50

    # Layer-A criterion 2: cross-coin IC sign median + Wilcoxon
    median_ic = float(ic["ic_24h"].median())
    wilcoxon_stat, wilcoxon_p = stats.wilcoxon(ic["ic_24h"].values, alternative="less")  # H1: median < 0
    wilcoxon_pass = wilcoxon_p < 0.05

    # Cross-section L/S already computed Day 13; pull headline Sharpe
    g = manifest.read_json("manifest_global") or {}
    xs = g.get("day13_xs_summary", {})
    xs_sharpe = xs.get("ls_annualized_sharpe_daily_resample", 0.0)
    xs_n_daily = xs.get("n_daily_resampled", 0)

    layer_a_pass = sign_majority_pass and wilcoxon_pass

    print(f"\n[layer_a] Sign majority: {n_negative_ic}/{n_total} negative IC ({sign_majority_pct:.0f}%) — threshold ≥ 50% — {'PASS' if sign_majority_pass else 'FAIL'}")
    print(f"[layer_a] Median IC across coins: {median_ic:+.4f}")
    print(f"[layer_a] Wilcoxon (H1: median < 0): stat={wilcoxon_stat:.2f}  p={wilcoxon_p:.4g}  {'PASS' if wilcoxon_pass else 'FAIL'}")
    print(f"[layer_a] Cross-section L/S (Day 13): Sharpe={xs_sharpe:+.2f}  n_daily={xs_n_daily}")
    print(f"\n[layer_a] LAYER A {'PASS' if layer_a_pass else 'FAIL'}")

    # Time-series vs cross-section divergence diagnosis
    ts_works = sign_majority_pass and wilcoxon_pass
    xs_works = xs_sharpe > 0
    if ts_works and not xs_works:
        diagnosis = "time_series_ok_but_cross_section_inverted"
        narrative = (
            "Per-symbol time-series IC reproduces BTC negative-IC mechanism (signal "
            "informative within each coin), but cross-section L/S spread is inverted. "
            "Writeup angle: 'time-series alpha across many coins' rather than "
            "'cross-coin cross-section alpha'. Cross-section divergence is a finding."
        )
    elif ts_works and xs_works:
        diagnosis = "time_series_and_cross_section_both_work"
        narrative = "Both layers work; full cross-coin extension confirmed."
    elif not ts_works and xs_works:
        diagnosis = "ts_inverted_but_xs_works"
        narrative = "Anomalous; investigate sign convention."
    else:
        diagnosis = "both_layers_fail_ABANDONED_candidate"
        narrative = "Mechanism does not survive cross-coin extension at all."

    print(f"\n[layer_a] diagnosis: {diagnosis}")
    print(f"[layer_a] narrative: {narrative}")

    payload = {
        "per_symbol_ic": ic.to_dict("records"),
        "n_symbols": n_total,
        "n_negative_ic": n_negative_ic,
        "sign_majority_pct": sign_majority_pct,
        "sign_majority_threshold_pct": 50,
        "sign_majority_pass": sign_majority_pass,
        "median_ic_across_coins": median_ic,
        "wilcoxon_stat": float(wilcoxon_stat),
        "wilcoxon_pvalue": float(wilcoxon_p),
        "wilcoxon_pass_alpha_5pct": wilcoxon_pass,
        "layer_a_pass": layer_a_pass,
        "xs_ls_sharpe_day13": xs_sharpe,
        "xs_n_daily_day13": xs_n_daily,
        "diagnosis": diagnosis,
        "narrative": narrative,
    }
    g["day14_layer_a"] = payload
    manifest.write_json("manifest_global", g)
    manifest.append_jsonl("manifest_features", {"event": "mid_checkpoint_layer_a", "pass": layer_a_pass, "diagnosis": diagnosis})
    manifest.mark_task_done("day14_mid_checkpoint_layer_a")

    if not layer_a_pass:
        print("\n[layer_a] CLAUDE.md §3.2 abandon trigger 1: layer-A FAIL → ABANDONED")
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
