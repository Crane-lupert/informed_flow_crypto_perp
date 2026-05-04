"""TS multi-asset implementation (Q3 from user 2026-05-04).

Each coin trades on its OWN time-series IC sign:
  - In-sample IC sign < 0  → top traders correct → FOLLOW: trade with sign(z(LS))
  - In-sample IC sign > 0  → top traders contrarian → FADE: trade against
  - Threshold: |z(log(LS))| > 1.0 → only active when positioning is extreme
  - Equal-weight active positions, market-neutral if both long and short active

Sign-determination has look-ahead bias risk → split sample 50/50:
  - In-sample (first 14d)  → determine each coin's TS IC sign
  - Out-of-sample (last 14d) → trade per the in-sample sign, measure Sharpe

Compare against:
  (a) cross-section sort strategy (this paper's headline)
  (b) "naive follow all" — trade WITH top traders on every coin (ignore TS IC sign)
  (c) "naive fade all" — trade AGAINST top traders on every coin
"""
from __future__ import annotations

import sys
from typing import Literal

import numpy as np
import pandas as pd
from scipy import stats

from .. import manifest


THRESHOLD = 1.0
LARGE_CAP = ("BTC/USDT:USDT", "ETH/USDT:USDT", "SOL/USDT:USDT",
             "BNB/USDT:USDT", "XRP/USDT:USDT")


def _per_symbol_ic_sign(panel_in: pd.DataFrame, target_col: str = "ret_24h_fwd") -> dict:
    """In-sample TS IC sign per symbol; +1 if FOLLOW (negative IC), -1 if FADE (positive IC)."""
    out = {}
    for sym, sub in panel_in.groupby("symbol"):
        s = sub["signal_gated"].astype(float).values
        f = sub[target_col].astype(float).values
        if len(s) < 30:
            out[sym] = 0
            continue
        r, _ = stats.pearsonr(s, f)
        # FOLLOW (IC negative) → sign-with: trade direction = -sign(signal_gated) (Q5 long for high signal? no)
        # Wait — re-derive.
        # signal_gated = -z. If IC negative: high signal -> low ret. So we want SHORT when signal high.
        # Trade direction multiplier = -1 → short on signal_high, long on signal_low → matches "follow" of original ls_ratio_gated.
        # Better expressed as: trade weight = + signal × (-sign(IC))  ⟹ if IC<0, weight = +signal (long if signal>0).
        # But signal>0 means top short → we want to short (follow) → that's "long signal" but actually "short coin".
        # The cleanest framing: trade direction = sign(IC) × signal sign (with raw signal).
        # If IC<0: trade_dir = -1 * (positive signal) = negative → SHORT coin. Matches BTC follow.
        # If IC>0: trade_dir = +1 * (positive signal) = positive → LONG coin. Matches mid-cap fade (signal high = top-short, we long).
        # So: trade_weight = sign(IC) * signal_gated.  Multiply this by |signal|>threshold mask.
        out[sym] = float(np.sign(r))  # store sign(IC); zero if degenerate
    return out


def _backtest(panel_oos: pd.DataFrame, ic_signs: dict, threshold: float = THRESHOLD,
              target_col: str = "ret_24h_fwd") -> pd.DataFrame:
    """Backtest per-coin time-series strategy on OOS panel."""
    p = panel_oos.copy()
    p["abs_signal"] = p["signal_gated"].abs()
    p["ic_sign"] = p["symbol"].map(ic_signs).astype(float)
    # active mask: |signal| > threshold AND ic_sign != 0
    p["active"] = (p["abs_signal"] > threshold) & (p["ic_sign"] != 0)
    # weight (raw, equal per active position; sign inverted by ic_sign)
    p["trade_weight"] = np.where(
        p["active"], p["ic_sign"] * np.sign(p["signal_gated"]), 0.0
    )
    # per-position return contribution: weight × forward return
    p["pos_pnl"] = p["trade_weight"] * p[target_col]
    return p


def _portfolio_returns(p: pd.DataFrame) -> pd.Series:
    """Aggregate to portfolio-level returns: equal-weight across active positions per ts."""
    def agg(g):
        active = g[g["active"]]
        if len(active) == 0:
            return 0.0
        long_n = int((active["trade_weight"] > 0).sum())
        short_n = int((active["trade_weight"] < 0).sum())
        long_pnl = active.loc[active["trade_weight"] > 0, "pos_pnl"].mean() if long_n else 0.0
        short_pnl = active.loc[active["trade_weight"] < 0, "pos_pnl"].mean() if short_n else 0.0
        # Market-neutral if both sides active; else single-side
        if long_n and short_n:
            return (long_pnl + short_pnl) / 2
        return long_pnl + short_pnl
    return p.groupby("ts").apply(agg)


def _stats(ret: pd.Series, bars_per_year: int) -> dict:
    r = ret.dropna()
    r = r[r != 0]  # treat zero-return ts (no active positions) as separate
    if len(r) < 5:
        return {"n_active_ts": 0}
    sh = float(r.mean() / r.std() * np.sqrt(bars_per_year)) if r.std() > 0 else 0.0
    return {
        "n_active_ts": int(len(r)),
        "mean_per_bar": float(r.mean()),
        "std_per_bar": float(r.std()),
        "sharpe_annualized": sh,
        "win_rate": float((r > 0).mean()),
    }


def main() -> int:
    panel = pd.read_parquet(manifest.REPO_ROOT / "data" / "parquet" / "lt1_panel.parquet")
    panel["ts"] = pd.to_datetime(panel["ts"], utc=True)

    # 50/50 split — first half in-sample for IC-sign determination, last half OOS
    ts_unique = panel["ts"].sort_values().unique()
    n_ts = len(ts_unique)
    split_t = ts_unique[n_ts // 2]
    panel_in = panel[panel["ts"] < split_t].copy()
    panel_oos = panel[panel["ts"] >= split_t].copy()
    print(f"[ts_multi] in-sample: {len(panel_in)} rows ({panel_in['ts'].nunique()} ts)")
    print(f"[ts_multi] OOS:       {len(panel_oos)} rows ({panel_oos['ts'].nunique()} ts)")

    ic_signs = _per_symbol_ic_sign(panel_in)
    print(f"\n[ts_multi] in-sample TS IC sign assignments:")
    print(f"  FOLLOW (IC<0): {[s for s, sg in ic_signs.items() if sg < 0]}")
    print(f"  FADE   (IC>0): {[s for s, sg in ic_signs.items() if sg > 0]}")
    print(f"  ZERO   (degenerate): {[s for s, sg in ic_signs.items() if sg == 0]}")

    horizons = [
        ("1h", "ret_1h_fwd", 8760),
        ("4h", "ret_4h_fwd", 2190),
        ("24h", "ret_24h_fwd", 365),
    ]

    print("\n[ts_multi] OOS portfolio Sharpe by horizon (TS multi-asset, IC-sign-adaptive)")
    print(f"{'horizon':<6} {'n_active':>9} {'sharpe':>8} {'win_rate':>10}")

    out = {}
    for h_label, col, bpy in horizons:
        bt = _backtest(panel_oos, ic_signs, target_col=col)
        port = _portfolio_returns(bt)
        st = _stats(port, bpy)
        print(f"{h_label:<6} {st.get('n_active_ts', 0):>9} {st.get('sharpe_annualized', 0):>+8.2f} {st.get('win_rate', 0)*100:>9.1f}%")
        out[h_label] = st

    # ───── Comparison strategies on same OOS window ─────
    print("\n[ts_multi] Comparison alternates on same OOS window @ 24h horizon:")

    def _naive(direction: Literal["follow", "fade"], panel_oos: pd.DataFrame, col: str, bpy: int):
        # All-coin uniform direction: ic_sign = -1 (FOLLOW) or +1 (FADE) for every coin
        sign_val = -1.0 if direction == "follow" else 1.0
        all_signs = {sym: sign_val for sym in panel_oos["symbol"].unique()}
        bt = _backtest(panel_oos, all_signs, target_col=col)
        port = _portfolio_returns(bt)
        return _stats(port, bpy)

    naive_follow = _naive("follow", panel_oos, "ret_24h_fwd", 365)
    naive_fade = _naive("fade", panel_oos, "ret_24h_fwd", 365)
    print(f"  naive 'follow all' (FOLLOW everywhere):  Sharpe = {naive_follow.get('sharpe_annualized', 0):+.2f}, n_active = {naive_follow.get('n_active_ts', 0)}")
    print(f"  naive 'fade all'   (FADE everywhere):    Sharpe = {naive_fade.get('sharpe_annualized', 0):+.2f}, n_active = {naive_fade.get('n_active_ts', 0)}")
    print(f"  IC-sign-adaptive (this strategy) @ 24h:  Sharpe = {out.get('24h', {}).get('sharpe_annualized', 0):+.2f}, n_active = {out.get('24h', {}).get('n_active_ts', 0)}")

    # ───── Compare to cross-section sort on same OOS window ─────
    print("\n[ts_multi] Cross-section sort baseline on same OOS window @ 24h:")
    def _xs_sort_oos(panel_oos, col, bpy, n_q=5):
        p = panel_oos.copy()
        def assign(g):
            s = g["signal_gated"].dropna()
            out_s = pd.Series(np.nan, index=g.index, dtype=float)
            if len(s) >= n_q:
                q = pd.qcut(s.rank(method="first"), n_q, labels=False) + 1
                out_s.loc[s.index] = q.astype(float).values
            return out_s
        p["q"] = p.groupby("ts", group_keys=False).apply(assign)
        ls = p.dropna(subset=["q", col]).groupby(["ts", "q"])[col].mean().unstack("q")
        if 5 not in ls.columns or 1 not in ls.columns:
            return None
        ret = (ls[5] - ls[1]).dropna()
        if ret.std() == 0:
            return None
        return float(ret.mean() / ret.std() * np.sqrt(bpy))
    xs_oos_sharpe = _xs_sort_oos(panel_oos, "ret_24h_fwd", 365)
    print(f"  cross-section Q5-Q1 L/S Sharpe (OOS 24h): {xs_oos_sharpe:+.2f}")

    # Persist
    payload = {
        "split_t": str(split_t),
        "n_in_sample_rows": int(len(panel_in)),
        "n_oos_rows": int(len(panel_oos)),
        "threshold_abs_signal": THRESHOLD,
        "ic_signs_in_sample": ic_signs,
        "ts_multi_asset_oos_sharpe_by_horizon": out,
        "naive_follow_all_24h_oos": naive_follow,
        "naive_fade_all_24h_oos": naive_fade,
        "xs_sort_oos_24h_sharpe": xs_oos_sharpe,
    }
    g = manifest.read_json("manifest_global") or {}
    g["day22_ts_multi_asset"] = payload
    manifest.write_json("manifest_global", g)
    print("\n[ts_multi] done")
    return 0


if __name__ == "__main__":
    sys.exit(main())
