"""Day 1 Q1 핵심: BTC base IC=-0.26 reproduction verify.

Reference: personal_bot_crypto research/ls_ratio_gated_promotion.md
  "IC lift from base to gated @24h | 1.60× (-0.2629 → -0.4197)"

Target: base ls_ratio @ 24h IC = -0.26 ± 0.02 on the gate-window
        (n_gate ≈ 334, retention 48.8% of n_base ≈ 684).

We compute IC on the *full* base-signal window (not the gate window) so
the natural reference is the docstring value -0.263 from the same csv
(ic_sweep_results.csv shows -0.3054 at n=614 — which is a different
measurement window). To stay aligned with the promotion-doc headline we
report:
  - base IC@24h on overlap window vs perp returns (= ls_ratio.compute())
  - gated IC@24h on dominance-z>0.5 subset (= ls_ratio_gated.compute())

PASS criterion (CLAUDE.md Day 1 Q1):
  abs(base_ic_24h - (-0.26)) <= 0.02   (i.e. in [-0.28, -0.24])

If FAIL: debug 1x (try base 4h horizon, or extended ic_sweep range), then
ABANDONED per CLAUDE.md §5 stop conditions.
"""
from __future__ import annotations

import sys

import numpy as np
from scipy import stats

from .. import manifest
from ..ls_ratio import compute as ls_compute
from ..ls_ratio_gated import compute as gated_compute


TARGET_IC = -0.26
TOLERANCE = 0.02


def pearson_ic(signal, fwd) -> tuple[float, int, float]:
    s = signal.dropna()
    f = fwd.dropna()
    idx = s.index.intersection(f.index)
    s, f = s.loc[idx].astype(float), f.loc[idx].astype(float)
    if len(s) < 30:
        return float("nan"), len(s), float("nan")
    r, p = stats.pearsonr(s.values, f.values)
    return float(r), len(s), float(p)


def main() -> int:
    print("[btc_ic_repro] Q1 핵심 — BTC base IC=-0.26 ± 0.02 reproduction")

    base_signal, base_fwd = ls_compute()
    print(f"[base] n_signal={len(base_signal)}, fwd horizons={list(base_fwd.keys())}")

    base_ic_results: dict[str, dict] = {}
    for h, fwd in base_fwd.items():
        r, n, p = pearson_ic(base_signal, fwd)
        base_ic_results[h] = {"ic": round(r, 4), "n": n, "pvalue": round(p, 4)}
        print(f"[base ls_ratio] {h:>4} IC={r:+.4f}  n={n}  p={p:.4g}")

    gated_signal, gated_fwd = gated_compute()
    print(f"[gated] n_signal={len(gated_signal)}")
    gated_ic_results: dict[str, dict] = {}
    for h, fwd in gated_fwd.items():
        r, n, p = pearson_ic(gated_signal, fwd)
        gated_ic_results[h] = {"ic": round(r, 4), "n": n, "pvalue": round(p, 4)}
        print(f"[gated]                {h:>4} IC={r:+.4f}  n={n}  p={p:.4g}")

    base_24h = base_ic_results.get("24h", {}).get("ic", float("nan"))
    delta = abs(base_24h - TARGET_IC) if not np.isnan(base_24h) else float("inf")
    passed = delta <= TOLERANCE

    verdict = "PASS" if passed else "FAIL"
    print(
        f"\n[verdict] base IC@24h = {base_24h:+.4f}  target = {TARGET_IC:+.2f}  "
        f"|delta|={delta:.4f}  tol={TOLERANCE}  -> {verdict}"
    )

    payload = {
        "target_ic": TARGET_IC,
        "tolerance": TOLERANCE,
        "base_ls_ratio_ic_by_horizon": base_ic_results,
        "gated_ls_ratio_gated_ic_by_horizon": gated_ic_results,
        "base_ic_24h": base_24h,
        "delta_abs_24h": delta,
        "passed_q1": passed,
        "reference": (
            "personal_bot_crypto/research/ls_ratio_gated_promotion.md row "
            "'IC lift from base to gated @24h | 1.60× (-0.2629 -> -0.4197)'"
        ),
    }
    manifest.write_json("manifest_btc_base_reproduction", payload)
    manifest.append_jsonl(
        "manifest_features",
        {"event": "btc_ic_reproduction", "passed": passed, "delta": delta, "ic_24h": base_24h},
    )
    manifest.mark_task_done("day1_btc_ic_reproduction")

    if not passed:
        print(
            "\n[btc_ic_repro] FAIL — Q1 핵심 미달. CLAUDE.md §5 per stop condition: "
            "debug 1회 후 재미달 -> ABANDONED. Next debug attempt: extended IC range / 4h horizon check."
        )
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
