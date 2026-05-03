"""Day 4 — Q2 핵심 prerequisite: cross-coin signal independence test.

Per CLAUDE.md §2.1 Day 4 + §2.3 abandon trigger 3:
  - Compute pairwise Pearson correlation matrix on ls_ratio_gated
    signal time series across the top-20 universe.
  - If |ρ| > 0.7 for > 50% of pairs → universe shrink (top 20 → top 10
    large-cap), retest, ABANDONED if still failing.
  - If |ρ| < 0.7 for > 50% pairs → PASS; proceed to Day 5 baseline.

Both gated and ungated panels are reported. The ungated panel is the
robust signal across all symbols (the gated subset can be very small
for low-cap coins where dominance regime rarely surfaces). The decision
rule is run on the gated panel (= the actually-promoted signal); the
ungated panel is informational (e.g. to detect raw-signal collinearity
that the gate hides).

ABANDONED escape: per Q2 핶심, if test FAILs even after universe shrink,
the cross-coin extension premise (the signal carries information beyond
BTC) is dead.
"""
from __future__ import annotations

import sys

import numpy as np
import pandas as pd

from .. import cross_coin, manifest

CORR_THRESHOLD = 0.70
HIGH_CORR_PAIR_FRACTION_THRESHOLD = 0.50  # > 50% high-corr pairs => FAIL
LARGE_CAP_FALLBACK = (
    "BTC/USDT:USDT", "ETH/USDT:USDT", "SOL/USDT:USDT", "BNB/USDT:USDT",
    "XRP/USDT:USDT", "ADA/USDT:USDT", "DOGE/USDT:USDT", "TAO/USDT:USDT",
    "ZEC/USDT:USDT", "ORDI/USDT:USDT",
)


def _pair_high_corr_fraction(corr: pd.DataFrame, threshold: float) -> tuple[float, list[tuple[str, str, float]]]:
    """Fraction of upper-triangle pairs with |ρ| > threshold."""
    cols = corr.columns.tolist()
    high_pairs: list[tuple[str, str, float]] = []
    n_pairs = 0
    for i in range(len(cols)):
        for j in range(i + 1, len(cols)):
            n_pairs += 1
            r = corr.iloc[i, j]
            if pd.notna(r) and abs(r) > threshold:
                high_pairs.append((cols[i], cols[j], float(r)))
    if n_pairs == 0:
        return 0.0, []
    return len(high_pairs) / n_pairs, high_pairs


def _evaluate(panel: pd.DataFrame, label: str) -> dict:
    if panel.empty:
        return {"label": label, "n_symbols": 0, "verdict": "EMPTY"}

    # Drop columns with too-few non-null obs to compute meaningful correlation
    counts = panel.notna().sum()
    keep_cols = counts[counts >= 30].index.tolist()
    panel = panel[keep_cols]
    print(f"\n[{label}] panel shape={panel.shape}, kept {len(keep_cols)}/{panel.shape[1]} cols (≥30 obs)")

    if panel.shape[1] < 2:
        return {"label": label, "n_symbols": panel.shape[1], "verdict": "TOO_FEW"}

    corr = panel.corr(min_periods=30)
    frac, high_pairs = _pair_high_corr_fraction(corr, CORR_THRESHOLD)
    pass_ = frac < HIGH_CORR_PAIR_FRACTION_THRESHOLD

    print(f"[{label}] |ρ|>{CORR_THRESHOLD} fraction = {frac:.1%}  threshold = {HIGH_CORR_PAIR_FRACTION_THRESHOLD:.0%}  -> {'PASS' if pass_ else 'FAIL'}")
    if high_pairs:
        # show top-10 highest |corr|
        top = sorted(high_pairs, key=lambda x: -abs(x[2]))[:10]
        for a, b, r in top:
            print(f"  {a:>20} ↔ {b:<20} ρ={r:+.3f}")

    return {
        "label": label,
        "n_symbols": panel.shape[1],
        "n_obs_per_col_min": int(counts.min()),
        "n_obs_per_col_median": float(counts.median()),
        "high_corr_threshold": CORR_THRESHOLD,
        "high_corr_pair_fraction": round(float(frac), 4),
        "high_corr_pair_threshold": HIGH_CORR_PAIR_FRACTION_THRESHOLD,
        "n_high_corr_pairs": len(high_pairs),
        "n_pairs_total": panel.shape[1] * (panel.shape[1] - 1) // 2,
        "verdict": "PASS" if pass_ else "FAIL",
        "top_high_corr": [(a, b, round(r, 4)) for a, b, r in sorted(high_pairs, key=lambda x: -abs(x[2]))[:20]],
        "passed": pass_,
    }


def main() -> int:
    universe = manifest.read_json("manifest_universe")
    if not universe:
        print("[indep] manifest_universe missing")
        return 1
    symbols = list(universe["selected_symbols"])

    print(f"[indep] computing cross-coin signal panels for {len(symbols)} symbols")
    gated_panel = cross_coin.panel(symbols)
    ungated_panel = cross_coin.panel_ungated(symbols)

    gated_eval = _evaluate(gated_panel, label="gated")
    ungated_eval = _evaluate(ungated_panel, label="ungated_base")

    payload = {
        "decision_panel": "gated",
        "gated_eval": gated_eval,
        "ungated_eval": ungated_eval,
        "universe_top20_symbols": symbols,
        "fallback_top10_large_cap": list(LARGE_CAP_FALLBACK),
    }

    decision_pass = gated_eval.get("passed", False)
    if decision_pass:
        print(f"\n[indep] Q2 prerequisite PASS on first attempt — top-20 universe retained")
        payload["final_universe"] = symbols
        payload["abandoned"] = False
        manifest.write_json("manifest_cross_coin_independence", payload)
        manifest.mark_task_done("day4_cross_coin_independence")
        return 0

    # Universe shrink attempt — top 10 large cap
    print(f"\n[indep] Q2 first attempt FAIL — retrying on top-10 large-cap fallback universe")
    fallback_panel = cross_coin.panel(list(LARGE_CAP_FALLBACK))
    fallback_eval = _evaluate(fallback_panel, label="gated_top10_largecap")
    payload["fallback_eval"] = fallback_eval

    if fallback_eval.get("passed"):
        print(f"\n[indep] Q2 PASS after universe shrink to top 10 large-cap")
        payload["final_universe"] = list(LARGE_CAP_FALLBACK)
        payload["universe_shrunk"] = True
        payload["abandoned"] = False
        # Update manifest_universe so downstream Day 5+ uses the shrunk set
        u = manifest.read_json("manifest_universe") or {}
        u["selected_symbols_post_independence_shrink"] = list(LARGE_CAP_FALLBACK)
        manifest.write_json("manifest_universe", u)
        manifest.write_json("manifest_cross_coin_independence", payload)
        manifest.mark_task_done("day4_cross_coin_independence")
        return 0

    print(f"\n[indep] Q2 핵심 ABANDONED — both top-20 and top-10 fallback FAIL independence")
    payload["final_universe"] = None
    payload["universe_shrunk"] = True
    payload["abandoned"] = True
    manifest.write_json("manifest_cross_coin_independence", payload)
    manifest.mark_task_done("day4_cross_coin_independence")
    return 2  # signals abandonment


if __name__ == "__main__":
    sys.exit(main())
