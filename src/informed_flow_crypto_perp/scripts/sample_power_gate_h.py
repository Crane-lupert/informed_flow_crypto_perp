"""Day 6 — sample power Gate H pre-measurement (CLAUDE.md F1-2).

Required n_min ≈ 5,000 bar-coin. Compute the *effective* n by computing
the joined panel (signal + 6 baseline factors + 24h fwd return) and
counting rows after dropna. CLAUDE.md F1-2 expected ≥ 8x margin under
the original 90d plan; revised 30d plan may give a much smaller margin.

PASS criterion (Gate H): effective_n >= 5_000.
"""
from __future__ import annotations

import sys

import pandas as pd

from .. import baseline, cross_coin, manifest


REQUIRED_N_MIN = 5_000


def main() -> int:
    universe = manifest.read_json("manifest_universe")
    symbols = list(universe.get("selected_symbols_post_independence_shrink") or universe["selected_symbols"])
    print(f"[sample_power] joining signal + factors + fwd return for {len(symbols)} symbols")

    panel = baseline.cross_section_factors(symbols)
    panel = panel.set_index(["ts", "symbol"]).sort_index()

    # Per-symbol gated signal joined onto panel
    gated_panel = cross_coin.panel(symbols)
    gated_long = gated_panel.stack().rename("signal_gated").reset_index()
    gated_long = gated_long.rename(columns={"level_1": "symbol"}).set_index(["ts", "symbol"])

    joined = panel.join(gated_long, how="left")

    # Drop rows where any analysis-critical column is null:
    #   signal_gated, ret_24h_fwd, ctrend, rev_1w, illiq_amihud_24h, market, size_xs_rank
    # mom_1mo dropped from the requirement because 30d data window prevents
    # 1-month momentum computation (CLAUDE.md plan was 90d).
    must_have = [
        "signal_gated", "ret_24h_fwd", "ctrend", "rev_1w",
        "illiq_amihud_24h", "market", "size_xs_rank",
    ]
    eligible = joined.dropna(subset=must_have)
    n_eff = int(len(eligible))
    pass_ = n_eff >= REQUIRED_N_MIN
    margin = n_eff / REQUIRED_N_MIN

    print(f"[sample_power] effective n (gated signal x 6 factors x fwd 24h, dropna) = {n_eff}")
    print(f"[sample_power] required n_min = {REQUIRED_N_MIN}")
    print(f"[sample_power] margin = {margin:.2f}x  -> Gate H {'PASS' if pass_ else 'FAIL'}")

    # Per-symbol distribution
    per_sym = eligible.reset_index().groupby("symbol").size().sort_values(ascending=False)
    print(f"\n[sample_power] effective n by symbol:")
    for sym, n in per_sym.items():
        print(f"  {sym:<22} {n:>5}")

    payload = {
        "required_n_min": REQUIRED_N_MIN,
        "effective_n_total": n_eff,
        "margin_x": round(margin, 2),
        "gate_h_pass": pass_,
        "must_have_columns": must_have,
        "mom_1mo_excluded": "30d data window (Binance API cap) prevents 1-month momentum; CLAUDE.md plan was 90d",
        "per_symbol_n": {s: int(v) for s, v in per_sym.items()},
        "n_symbols": len(per_sym),
    }
    manifest.write_json("manifest_sample_power", payload)
    manifest.append_jsonl(
        "manifest_features",
        {"event": "sample_power_gate_h", "n_eff": n_eff, "passed": pass_},
    )
    manifest.mark_task_done("day6_sample_power_gate_h")
    return 0 if pass_ else 1


if __name__ == "__main__":
    sys.exit(main())
