"""Resume entry point.

Usage: python -m informed_flow_crypto_perp.resume

Reads manifest_global.json + per-task manifests, reports next undone
task. RAM-only state forbidden (CLAUDE.md §4).
"""
from __future__ import annotations

import sys
from pathlib import Path

from . import manifest


PHASE_0_TASK_ORDER: tuple[str, ...] = (
    "day1_skeleton",
    "day1_first_fetch",
    "day1_lift_parquet",
    "day1_btc_ic_reproduction",
    "day1_openrouter_register",
    "day1_arxiv_scoop_check",
    "day1_self_audit",
    "day2_universe_build",
    "day2_ls_ratio_fetch_per_symbol",
    "day3_dominance_compute",
    "day4_cross_coin_independence",
    "day5_baseline_compute",
    "day6_sample_power_gate_h",
    "day7_kill_gate_eval",
    # Phase 1 from here
    "day8_lt1_panel",
    "day13_xs_quintile_hedge",
    "day14_mid_checkpoint_layer_a",
    "day15_cohort_heterogeneity",
    "day17_absorption_gate",
    "day19_rigor_pass",
    "day21_phase1_outcome",
)


def report() -> int:
    g = manifest.read_json("manifest_global")
    if g is None:
        print("[resume] manifest_global.json not initialised. Run skeleton/Day-1 first.")
        return 1

    done = set(g.get("tasks_done", []))
    print(f"[resume] phase={g.get('phase')} day={g.get('day')} tasks_done={len(done)}")

    next_task: str | None = None
    for task in PHASE_0_TASK_ORDER:
        if task not in done:
            next_task = task
            break

    if next_task is None:
        print("[resume] all known Phase-0 tasks complete; advance to Phase 1.")
        return 0

    print(f"[resume] next task: {next_task}")

    resumable = Path(g.get("repo_root", ".")) / "RESUMABLE.md"
    if resumable.exists():
        print(f"[resume] RESUMABLE.md present -> {resumable}")
    return 0


if __name__ == "__main__":
    sys.exit(report())
