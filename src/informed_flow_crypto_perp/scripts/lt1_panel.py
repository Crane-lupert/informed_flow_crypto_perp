"""Day 8-12 — LT-1 protected long task: cross-coin signal × baseline panel join.

CLAUDE.md §3.1 Day 8-12 + §1 rule LT-1/LT-2/LT-3:
  LT-1 declare lock 3종: universe / horizon / signal_spec
  LT-2 heartbeat: emit manifest event ≥ every 5 min during compute
  LT-3 actual vs declared: at task end, compare panel shape to declared

Output: data/parquet/lt1_panel.parquet — long format
  index: (ts, symbol)
  cols:  signal_gated, ret_24h_fwd, ret_4h_fwd, ret_1h_fwd,
         ctrend, rev_1w, illiq_amihud_24h, market, size_xs_rank,
         dollar_vol, close

Note: mom_1mo dropped per Day 6 finding (30d window too short for 30d
momentum lag). The 6-factor → 5-factor downgrade is recorded in the
LT-1 declared spec.
"""
from __future__ import annotations

import sys
import time
from typing import Any

import numpy as np
import pandas as pd

from .. import baseline, cross_coin, manifest


# ---------- LT-1 declare lock 3종 (signed at task entry) ----------
LT1_LOCK = {
    "lt1_lock_signed_at": None,  # filled at runtime
    "universe_lock": {
        "type": "top_20_crypto_perp_by_30d_ADV",
        "selection_basis": "Day 2 build_universe (commodity-blocked, ADV ≥ $50M)",
        "post_independence_shrink": False,  # Day 4 PASS, no shrink
        "expected_n_symbols": 20,
    },
    "horizon_lock": {
        "type": "rolling_30d_x_24h_bars",
        "effective_hours": 708,  # 29.5 days
        "constraint_origin": "Binance fapi data API hard cap on history",
        "expected_n_bars_per_symbol_pre_dropna": 708,
    },
    "signal_spec_lock": {
        "name": "ls_ratio_gated",
        "version": "0.1.0_lifted_from_personal_bot_crypto",
        "construction": "-zscore(log(LS_top_pos), 24h, past-only) where dominance_z > 0.5",
        "ls_window_hours": 24,
        "dominance_window_days": 30,
        "dominance_gate_z": 0.5,
        "horizons_emitted": ["1h", "4h", "24h"],
        "expected_gated_n_per_symbol": "varies (~30-50% of base)",
    },
    "factor_set_lock": {
        "factors_used_in_panel": ["ctrend", "rev_1w", "illiq_amihud_24h", "market", "size_xs_rank"],
        "mom_1mo_dropped": "30d data window too short for 30d momentum lag (Day 6 finding)",
        "factor_count": 5,
    },
}


# ---------- LT-2 heartbeat ----------
class Heartbeat:
    def __init__(self, name: str, interval_s: float = 300.0):
        self.name = name
        self.interval_s = interval_s
        self.last_emit = 0.0
        self.start = time.time()
        self.tick = 0

    def beat(self, msg: str = "", **extra: Any) -> None:
        now = time.time()
        if now - self.last_emit < self.interval_s and self.tick > 0:
            return
        self.tick += 1
        self.last_emit = now
        manifest.append_jsonl(
            "manifest_features",
            {
                "event": "heartbeat",
                "task": self.name,
                "tick": self.tick,
                "wall_s": round(now - self.start, 1),
                "msg": msg,
                **extra,
            },
        )


def _add_fwd_returns(panel: pd.DataFrame) -> pd.DataFrame:
    """Add multi-horizon fwd returns (1h/4h/24h) per symbol."""
    p = panel.sort_values(["symbol", "ts"]).copy()
    grp = p.groupby("symbol", group_keys=False)
    p["close_lead_1h"] = grp["close"].shift(-1)
    p["close_lead_4h"] = grp["close"].shift(-4)
    p["ret_1h_fwd"] = np.log(p["close_lead_1h"] / p["close"])
    p["ret_4h_fwd"] = np.log(p["close_lead_4h"] / p["close"])
    return p.drop(columns=["close_lead_1h", "close_lead_4h"])


def main() -> int:
    hb = Heartbeat("lt1_panel")
    print("[lt1] Day 8-12 LT-1 protected long task — panel build")

    LT1_LOCK["lt1_lock_signed_at"] = manifest.now_iso()
    g = manifest.read_json("manifest_global") or {}
    g["lt1_lock"] = LT1_LOCK
    manifest.write_json("manifest_global", g)
    print(f"[lt1] LT-1 locks signed at {LT1_LOCK['lt1_lock_signed_at']}")
    hb.beat("locks_signed")

    universe = manifest.read_json("manifest_universe") or {}
    symbols = list(universe.get("selected_symbols_post_independence_shrink") or universe["selected_symbols"])
    print(f"[lt1] universe = {len(symbols)} symbols")

    # 1) baseline 5-factor panel (already exists from Day 5; rebuild for fresh fwd returns)
    base_panel = baseline.cross_section_factors(symbols)
    base_panel = _add_fwd_returns(base_panel)
    hb.beat("baseline_built", n_rows=len(base_panel))

    # 2) per-symbol gated signal in long format
    gated_wide = cross_coin.panel(symbols)
    gated_long = (
        gated_wide.stack()
        .rename("signal_gated")
        .rename_axis(["ts", "symbol"])
        .reset_index()
    )
    print(f"[lt1] gated signal long-format n={len(gated_long)}")
    hb.beat("signal_built", n_rows=len(gated_long))

    # 3) join — left join: keep all baseline rows; mark signal as null where gate masks
    joined = base_panel.merge(gated_long, on=["ts", "symbol"], how="left")
    print(f"[lt1] joined panel shape = {joined.shape}")

    # 4) Drop rows where any analysis-critical column is null
    must_have = [
        "signal_gated", "ret_24h_fwd", "ret_4h_fwd", "ret_1h_fwd",
        "ctrend", "rev_1w", "illiq_amihud_24h", "market", "size_xs_rank",
    ]
    eligible = joined.dropna(subset=must_have).copy()
    print(f"[lt1] eligible (post-dropna) shape = {eligible.shape}")
    hb.beat("joined", n_eligible=len(eligible))

    out_path = manifest.REPO_ROOT / "data" / "parquet" / "lt1_panel.parquet"
    eligible.to_parquet(out_path, index=False)
    print(f"[lt1] wrote {out_path.name}")

    # LT-3 actual vs declared check
    n_eff = len(eligible)
    n_symbols_actual = eligible["symbol"].nunique()
    actual_vs_declared = {
        "actual_n_symbols": int(n_symbols_actual),
        "declared_n_symbols": LT1_LOCK["universe_lock"]["expected_n_symbols"],
        "actual_n_eligible_rows": int(n_eff),
        "actual_n_per_symbol_min": int(eligible.groupby("symbol").size().min()),
        "actual_n_per_symbol_median": float(eligible.groupby("symbol").size().median()),
        "actual_n_per_symbol_max": int(eligible.groupby("symbol").size().max()),
        "actual_horizon_hours": int(
            (eligible["ts"].max() - eligible["ts"].min()) / pd.Timedelta(hours=1)
        ),
        "declared_horizon_hours": LT1_LOCK["horizon_lock"]["effective_hours"],
        "actual_factors_present": [c for c in must_have if c in eligible.columns],
        "declared_factor_count": LT1_LOCK["factor_set_lock"]["factor_count"],
    }
    print("\n[lt1] LT-3 actual-vs-declared:")
    for k, v in actual_vs_declared.items():
        print(f"  {k}: {v}")

    g = manifest.read_json("manifest_global") or {}
    g["lt1_actual_vs_declared"] = actual_vs_declared
    manifest.write_json("manifest_global", g)
    manifest.append_jsonl("manifest_features", {"event": "lt1_panel_done", **actual_vs_declared})
    manifest.mark_task_done("day8_lt1_panel")
    return 0


if __name__ == "__main__":
    sys.exit(main())
