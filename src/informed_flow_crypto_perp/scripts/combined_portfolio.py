"""Combined portfolio Sharpe: BTC/ETH TS-follow + mid-cap XS-fade (Q5 from user 2026-05-04).

Two disjoint alpha sources:
  A) BTC + ETH time-series FOLLOW: trade WITH top traders on each large coin individually.
     Per-coin: -sign(signal_gated) when |signal| > 1.0
  B) Mid-cap (15 alts) cross-section FADE: this paper's headline strategy
     Q5 (highest signal) long, Q1 (lowest signal) short

Combine 50/50 weight, measure:
  - Each strategy's standalone Sharpe (24h cell)
  - Pairwise correlation of returns
  - Combined portfolio Sharpe
  - Net Sharpe with cost (24h cadence)
"""
from __future__ import annotations

import sys
from typing import Iterable

import numpy as np
import pandas as pd
from scipy import stats

from .. import manifest


LARGE_FOLLOW = ("BTC/USDT:USDT", "ETH/USDT:USDT")  # strict follow set per TS IC
MID_CAP_15 = (
    "RAVE/USDT:USDT", "DOGE/USDT:USDT", "ZEC/USDT:USDT", "CHIP/USDT:USDT",
    "1000PEPE/USDT:USDT", "HYPE/USDT:USDT", "SIREN/USDT:USDT",
    "币安人生/USDT:USDT", "TAO/USDT:USDT", "ORDI/USDT:USDT", "LAB/USDT:USDT",
    "ARIA/USDT:USDT", "ADA/USDT:USDT", "ENJ/USDT:USDT", "BSB/USDT:USDT",
)
THRESHOLD_FOLLOW = 1.0
COST_BP_PER_REBAL = 30  # consistent with cost_aware_multi_horizon.py


def _strat_a_btc_eth_follow(panel: pd.DataFrame) -> pd.Series:
    """Per-coin TS-follow: trade WITH top traders. Returns ts-indexed portfolio return series."""
    p = panel[panel["symbol"].isin(LARGE_FOLLOW)].copy()
    p["abs_signal"] = p["signal_gated"].abs()
    p["active"] = p["abs_signal"] > THRESHOLD_FOLLOW
    # FOLLOW: trade direction = -sign(signal_gated)
    p["trade_weight"] = np.where(p["active"], -np.sign(p["signal_gated"]), 0.0)
    p["pos_pnl"] = p["trade_weight"] * p["ret_24h_fwd"]

    def agg(g):
        active = g[g["active"]]
        if len(active) == 0:
            return 0.0
        return float(active["pos_pnl"].mean())  # equal-weight active positions

    return p.groupby("ts").apply(agg)


def _strat_b_midcap_xs_fade(panel: pd.DataFrame, n_q: int = 5) -> pd.Series:
    """Cross-section quintile L/S on mid-cap-only universe."""
    p = panel[panel["symbol"].isin(MID_CAP_15)].copy()

    def assign(g):
        s = g["signal_gated"].dropna()
        out = pd.Series(np.nan, index=g.index, dtype=float)
        if len(s) >= n_q:
            q = pd.qcut(s.rank(method="first"), n_q, labels=False) + 1
            out.loc[s.index] = q.astype(float).values
        return out

    p["q"] = p.groupby("ts", group_keys=False).apply(assign)
    ls = p.dropna(subset=["q", "ret_24h_fwd"]).groupby(["ts", "q"])["ret_24h_fwd"].mean().unstack("q")
    if 5 not in ls.columns or 1 not in ls.columns:
        return pd.Series(dtype=float)
    return (ls[5] - ls[1]).dropna()


def _annualized_sharpe(ret: pd.Series, bars_per_year: int = 365) -> float:
    daily = ret.resample("24h").first().dropna()
    if daily.std() == 0 or len(daily) < 5:
        return 0.0
    return float(daily.mean() / daily.std() * np.sqrt(bars_per_year))


def main() -> int:
    panel = pd.read_parquet(manifest.REPO_ROOT / "data" / "parquet" / "lt1_panel.parquet")
    panel["ts"] = pd.to_datetime(panel["ts"], utc=True)

    print("[combo] Two disjoint alpha sources:")
    print(f"  Strategy A (BTC/ETH TS FOLLOW, threshold |z|>{THRESHOLD_FOLLOW})")
    print(f"  Strategy B (Mid-cap 15 XS FADE quintile L/S)")

    ret_a = _strat_a_btc_eth_follow(panel)
    ret_b = _strat_b_midcap_xs_fade(panel)

    ret_a.index = pd.to_datetime(ret_a.index, utc=True)
    ret_b.index = pd.to_datetime(ret_b.index, utc=True)

    # Align on shared timestamps
    df = pd.concat({"A_btceth_follow": ret_a, "B_midcap_fade": ret_b}, axis=1).dropna()
    print(f"\n[combo] aligned panel shape: {df.shape}")

    sharpe_a = _annualized_sharpe(df["A_btceth_follow"])
    sharpe_b = _annualized_sharpe(df["B_midcap_fade"])
    corr = float(df.corr().loc["A_btceth_follow", "B_midcap_fade"])

    print(f"\n[combo] Standalone (gross, daily-resampled annualized Sharpe):")
    print(f"  A — BTC/ETH follow:    Sharpe = {sharpe_a:+.2f}")
    print(f"  B — Mid-cap XS fade:   Sharpe = {sharpe_b:+.2f}")
    print(f"  Correlation A vs B:    ρ = {corr:+.3f}")

    # 50/50 combined
    df["combo_50_50"] = 0.5 * df["A_btceth_follow"] + 0.5 * df["B_midcap_fade"]
    sharpe_combo_50 = _annualized_sharpe(df["combo_50_50"])
    print(f"\n[combo] 50/50 combined Sharpe (gross, daily resample): {sharpe_combo_50:+.2f}")

    # Risk-parity combined (weights inversely proportional to vol)
    vol_a = df["A_btceth_follow"].std()
    vol_b = df["B_midcap_fade"].std()
    if vol_a > 0 and vol_b > 0:
        w_a = (1 / vol_a) / (1 / vol_a + 1 / vol_b)
        w_b = 1 - w_a
        df["combo_riskparity"] = w_a * df["A_btceth_follow"] + w_b * df["B_midcap_fade"]
        sharpe_combo_rp = _annualized_sharpe(df["combo_riskparity"])
        print(f"[combo] Risk-parity weights: w_A={w_a:.3f}, w_B={w_b:.3f}")
        print(f"[combo] Risk-parity combined Sharpe (gross): {sharpe_combo_rp:+.2f}")
    else:
        sharpe_combo_rp = float("nan")
        w_a, w_b = float("nan"), float("nan")

    # Theoretical max Sharpe under uncorrelated assumption: sqrt(SR_A^2 + SR_B^2)
    sharpe_theoretical = float(np.sqrt(sharpe_a ** 2 + sharpe_b ** 2))
    print(f"\n[combo] Theoretical sqrt(SR_A^2 + SR_B^2) = {sharpe_theoretical:+.2f}  "
          f"(upper bound assuming ρ=0)")

    # ───── Cost-after net analysis ─────
    print(f"\n[combo] Net-of-cost analysis ({COST_BP_PER_REBAL} bp/rebal × daily cadence):")
    cost_per_period = COST_BP_PER_REBAL / 1e4
    df["combo_50_50_net"] = df["combo_50_50"] - 0.5 * cost_per_period  # approximate: combo trades both legs
    sharpe_combo_50_net = _annualized_sharpe(df["combo_50_50_net"])
    print(f"  50/50 combo NET Sharpe: {sharpe_combo_50_net:+.2f}")

    payload = {
        "strategy_a_btceth_follow": {
            "universe": list(LARGE_FOLLOW),
            "threshold_abs_signal": THRESHOLD_FOLLOW,
            "sharpe_gross_24h_daily_resample": sharpe_a,
        },
        "strategy_b_midcap_fade": {
            "universe": list(MID_CAP_15),
            "sharpe_gross_24h_daily_resample": sharpe_b,
        },
        "correlation_a_vs_b": corr,
        "combined_50_50_sharpe": sharpe_combo_50,
        "combined_riskparity_sharpe": sharpe_combo_rp,
        "riskparity_weights": {"w_a": w_a, "w_b": w_b},
        "theoretical_max_uncorrelated": sharpe_theoretical,
        "combined_50_50_net_sharpe": sharpe_combo_50_net,
        "cost_bp_per_rebal_assumed": COST_BP_PER_REBAL,
    }
    g = manifest.read_json("manifest_global") or {}
    g["day22_combined_portfolio"] = payload
    manifest.write_json("manifest_global", g)
    print("\n[combo] done")
    return 0


if __name__ == "__main__":
    sys.exit(main())
