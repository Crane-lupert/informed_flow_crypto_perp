"""Robustness check on cohort decomposition (Q from user 2026-05-04).

Concern: the large-cap (5) vs mid-cap (15) split was applied post-hoc after
seeing the all-20 sign-majority result. Is the "follow=large/fade=small"
pattern *robust* across alternative reasonable stratifications, or is it
post-hoc-fitted to one specific definition?

Tests:
  1. Alternative stratification variables — sort-rank under (a) 30d ADV,
     (b) market-cap rank from CoinGecko, (c) hourly return volatility,
     (d) signal magnitude — split top-5 / top-7 / top-10 vs rest.
  2. Random-split null — for the original 5/15 split sizes, generate 1000
     random partitions of the 20 coins. For each, compute the "high-cohort
     mean TS-IC minus low-cohort mean TS-IC" gap. Compare our actual
     cap-based split's gap vs the null distribution.
  3. Single-coin leave-one-out — drop each coin in turn, recompute
     cohort means. Sensitive to any one outlier?

Output: data/parquet/cohort_robustness.parquet + manifest event.
"""
from __future__ import annotations

import sys
from typing import Iterable

import numpy as np
import pandas as pd
from scipy import stats

from .. import manifest


# Original cap-based split as the reference
ORIG_LARGE_CAP = ("BTC/USDT:USDT", "ETH/USDT:USDT", "SOL/USDT:USDT",
                  "BNB/USDT:USDT", "XRP/USDT:USDT")


def _per_symbol_ts_ic(panel: pd.DataFrame, target_col: str = "ret_24h_fwd") -> pd.DataFrame:
    rows = []
    for sym, sub in panel.groupby("symbol"):
        s = sub["signal_gated"].astype(float).values
        f = sub[target_col].astype(float).values
        if len(s) < 30:
            continue
        r, _ = stats.pearsonr(s, f)
        rows.append({"symbol": sym, "ts_ic": float(r), "n": int(len(s))})
    return pd.DataFrame(rows)


def _ranking_features(panel: pd.DataFrame, universe_meta: dict) -> pd.DataFrame:
    """Compute multiple ranking variables for stratification."""
    rows = []
    selected_adv = (universe_meta or {}).get("selected_adv_usd", {})
    for sym, sub in panel.groupby("symbol"):
        ret = np.log(sub["close"].astype(float) / sub["close"].astype(float).shift(1)).dropna()
        rows.append({
            "symbol": sym,
            "adv_usd_30d": float(selected_adv.get(sym, np.nan)),
            "vol_hourly_log": float(ret.std()) if len(ret) > 5 else np.nan,
            "signal_abs_mean": float(sub["signal_gated"].abs().mean()),
            "n_obs": int(len(sub)),
        })
    return pd.DataFrame(rows)


def _split_gap(ts_ic_df: pd.DataFrame, top_set: set, bot_set: set) -> float:
    """high-cohort mean TS-IC minus low-cohort mean TS-IC."""
    top_ic = ts_ic_df[ts_ic_df["symbol"].isin(top_set)]["ts_ic"]
    bot_ic = ts_ic_df[ts_ic_df["symbol"].isin(bot_set)]["ts_ic"]
    if len(top_ic) == 0 or len(bot_ic) == 0:
        return np.nan
    return float(top_ic.mean() - bot_ic.mean())


def main() -> int:
    panel = pd.read_parquet(manifest.REPO_ROOT / "data" / "parquet" / "lt1_panel.parquet")
    panel["ts"] = pd.to_datetime(panel["ts"], utc=True)
    universe_meta = manifest.read_json("manifest_universe") or {}

    ts_ic = _per_symbol_ts_ic(panel)
    feats = _ranking_features(panel, universe_meta)
    merged = ts_ic.merge(feats, on="symbol")
    print(f"[cohort_rob] {len(merged)} symbols with TS IC + features")

    # ───── 1. Alternative stratifications ─────
    stratifications = {
        "adv_usd_30d_top5":         ("adv_usd_30d", 5,  False),  # ascending=False: top 5 highest
        "adv_usd_30d_top10":        ("adv_usd_30d", 10, False),
        "adv_usd_30d_top7":         ("adv_usd_30d", 7,  False),
        "vol_hourly_log_bottom5":   ("vol_hourly_log", 5,  True),   # bottom 5 lowest vol = larger
        "vol_hourly_log_bottom10":  ("vol_hourly_log", 10, True),
        "signal_abs_mean_bottom5":  ("signal_abs_mean", 5,  True),  # smallest signal magnitudes (often = largest, more stable)
    }

    print("\n[1] Alternative stratifications — top-K vs rest TS-IC gap")
    print(f"{'stratification':<32} {'k':>3}  {'top_mean':>9} {'rest_mean':>10} {'gap':>8}  {'reproduced?':>12}")
    strat_results = []
    for label, (col, k, ascending) in stratifications.items():
        ranked = merged.sort_values(col, ascending=ascending)
        top_set = set(ranked.head(k)["symbol"])
        rest_set = set(ranked["symbol"]) - top_set
        gap = _split_gap(ts_ic, top_set, rest_set)
        top_mean = float(merged[merged["symbol"].isin(top_set)]["ts_ic"].mean())
        rest_mean = float(merged[merged["symbol"].isin(rest_set)]["ts_ic"].mean())
        # "reproduced" = top is more negative (more FOLLOW) than rest
        reproduced = top_mean < rest_mean
        print(f"{label:<32} {k:>3}  {top_mean:>+9.4f} {rest_mean:>+10.4f} {gap:>+8.4f}  {'YES' if reproduced else 'NO':>12}")
        strat_results.append({
            "label": label, "col": col, "k": k, "ascending": ascending,
            "top_set": sorted(top_set), "rest_set": sorted(rest_set),
            "top_mean_ts_ic": top_mean, "rest_mean_ts_ic": rest_mean, "gap": gap,
            "reproduced_follow_in_top": reproduced,
        })

    # Compare to original cap-based split as reference
    cap_gap = _split_gap(ts_ic, set(ORIG_LARGE_CAP), set(ts_ic["symbol"]) - set(ORIG_LARGE_CAP))
    cap_top_mean = float(merged[merged["symbol"].isin(ORIG_LARGE_CAP)]["ts_ic"].mean())
    cap_rest_mean = float(merged[~merged["symbol"].isin(ORIG_LARGE_CAP)]["ts_ic"].mean())
    print(f"\n  REFERENCE — cap-based 5/15 split:    "
          f"top_mean={cap_top_mean:+.4f}  rest_mean={cap_rest_mean:+.4f}  gap={cap_gap:+.4f}")

    # ───── 2. Random-split null ─────
    print("\n[2] Random 5/15 split null distribution (n=1000)")
    rng = np.random.default_rng(42)
    all_syms = list(ts_ic["symbol"])
    null_gaps = []
    for _ in range(1000):
        sample_top = set(rng.choice(all_syms, size=5, replace=False))
        sample_rest = set(all_syms) - sample_top
        null_gaps.append(_split_gap(ts_ic, sample_top, sample_rest))
    null_gaps = np.array(null_gaps)
    pct_more_negative_than_observed = float((null_gaps <= cap_gap).mean())
    print(f"  null gap distribution: mean={null_gaps.mean():+.4f}  std={null_gaps.std():.4f}")
    print(f"  q05={np.quantile(null_gaps, 0.05):+.4f}  q50={np.quantile(null_gaps, 0.50):+.4f}  q95={np.quantile(null_gaps, 0.95):+.4f}")
    print(f"  observed cap-based gap: {cap_gap:+.4f}")
    print(f"  P(random gap ≤ observed): {pct_more_negative_than_observed:.4f}")
    if pct_more_negative_than_observed < 0.05:
        print("  → cap-based split has SIGNIFICANTLY MORE negative gap than random splits "
              "(top-5 cohort really has more-negative TS IC than chance)")
    else:
        print("  → cap-based split is NOT significantly more extreme than random 5/15 splits "
              "(cohort decomposition may be partially post-hoc)")

    # ───── 3. Leave-one-out per-cohort sensitivity ─────
    print("\n[3] Leave-one-out sensitivity on cap-based split (5 in large, 15 in mid):")
    loo_rows = []
    for sym in ts_ic["symbol"]:
        is_large = sym in ORIG_LARGE_CAP
        new_large = set(ORIG_LARGE_CAP) - {sym}
        new_mid = (set(ts_ic["symbol"]) - set(ORIG_LARGE_CAP)) - {sym}
        gap_loo = _split_gap(ts_ic, new_large, new_mid)
        loo_rows.append({
            "dropped": sym, "from_cohort": "large" if is_large else "mid",
            "remaining_large_n": len(new_large), "remaining_mid_n": len(new_mid),
            "gap_after_drop": gap_loo,
            "delta_from_full_gap": gap_loo - cap_gap,
        })
    loo = pd.DataFrame(loo_rows).sort_values("delta_from_full_gap")
    # Most influential
    print("  most influential (gap shifted most when dropped):")
    print(loo.head(5).to_string(index=False))
    print("  least influential:")
    print(loo.tail(5).to_string(index=False))

    payload = {
        "stratification_alternatives": strat_results,
        "cap_split_reference": {
            "top_mean_ts_ic": cap_top_mean,
            "rest_mean_ts_ic": cap_rest_mean,
            "gap": cap_gap,
        },
        "random_split_null": {
            "n_perm": 1000,
            "null_mean": float(null_gaps.mean()),
            "null_std": float(null_gaps.std()),
            "null_q05": float(np.quantile(null_gaps, 0.05)),
            "null_q50": float(np.quantile(null_gaps, 0.50)),
            "null_q95": float(np.quantile(null_gaps, 0.95)),
            "observed_cap_gap": cap_gap,
            "p_value_null_le_observed": pct_more_negative_than_observed,
        },
        "leave_one_out": loo.to_dict("records"),
    }
    g = manifest.read_json("manifest_global") or {}
    g["day22_cohort_robustness"] = payload
    manifest.write_json("manifest_global", g)
    print("\n[cohort_rob] done")
    return 0


if __name__ == "__main__":
    sys.exit(main())
