"""Day 5 — baseline factor compute dry-run + n=5 sanity.

Outputs to data/parquet/baseline_panel.parquet for Day 17-18 absorption
gate consumption. Reports column-level non-null counts as a quick QA.
"""
from __future__ import annotations

import sys

import pandas as pd

from .. import baseline, manifest


def main() -> int:
    universe = manifest.read_json("manifest_universe")
    symbols = list(universe.get("selected_symbols_post_independence_shrink") or universe["selected_symbols"])
    print(f"[baseline] computing 6-factor panel for {len(symbols)} symbols")

    panel = baseline.cross_section_factors(symbols)
    print(f"[baseline] panel shape = {panel.shape}")

    out_path = manifest.REPO_ROOT / "data" / "parquet" / "baseline_panel.parquet"
    panel.to_parquet(out_path, index=False)
    print(f"[baseline] wrote {out_path.name}")

    # Column QA
    nn = panel.notna().sum()
    print("\n[baseline] non-null counts by column:")
    for col, n in nn.items():
        print(f"  {col:<22}  {int(n):>7}  ({100 * n / len(panel):.1f}%)")

    payload = {
        "n_symbols": len(symbols),
        "n_rows": int(len(panel)),
        "columns": list(panel.columns),
        "non_null_counts": {c: int(nn[c]) for c in panel.columns},
        "factor_set_locked": ["ctrend", "rev_1w", "mom_1mo", "illiq_amihud_24h", "market", "size_xs_rank"],
    }
    manifest.write_json("manifest_baseline", payload)
    manifest.append_jsonl(
        "manifest_features",
        {"event": "baseline_dryrun", "n_rows": int(len(panel)), "n_symbols": len(symbols)},
    )
    manifest.mark_task_done("day5_baseline_compute")
    return 0


if __name__ == "__main__":
    sys.exit(main())
