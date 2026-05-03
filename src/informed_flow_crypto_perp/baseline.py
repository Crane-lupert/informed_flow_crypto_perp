"""Day 5 — strict baseline factors per CLAUDE.md §1.

Composition (locked Day 5):
  CTREND  trend factor (50h-vs-200h MA crossover sign)
  market  cross-section equal-weighted return
  size    small-minus-big (lower 30d ADV minus higher 30d ADV)
  rev     1-week reversal (signed past return, sign-flipped)
  mom     1-month momentum (signed past return, no flip)
  illiq   Amihud-style illiquidity (|return| / dollar volume)

Each factor returns a hourly DataFrame[symbol -> exposure] aligned to
the perp price grid. The cross-section panel for Day 17-18 absorption
gate stacks (signal, factor1..factor6, fwd_return) per (ts, symbol).

This is a *minimal defensible* baseline for Phase 0 dry-run; Phase 1
Day 17-18 will swap in production-quality factor implementations
(Liu-Tsyvinski-Wu 2022 + Cong et al CTREND).
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from . import manifest


def _load_perp(ccxt_symbol: str) -> pd.DataFrame:
    sym_clean = ccxt_symbol.replace("/", "_").replace(":", "_")
    path = manifest.REPO_ROOT / "data" / "parquet" / f"perp_{sym_clean}_1h_30d.parquet"
    df = pd.read_parquet(path)
    df = df.set_index("ts").sort_index()
    df = df[~df.index.duplicated(keep="first")]
    for c in ("o", "h", "l", "c", "v"):
        df[c] = df[c].astype(float)
    return df


def per_symbol_factors(ccxt_symbol: str) -> pd.DataFrame:
    p = _load_perp(ccxt_symbol)
    c = p["c"]
    v = p["v"]
    ret_1h = np.log(c / c.shift(1))

    # CTREND: 50h - 200h MA crossover sign (1 long, -1 short)
    ma50 = c.rolling(50, min_periods=10).mean()
    ma200 = c.rolling(200, min_periods=20).mean()
    ctrend = np.sign(ma50 - ma200).shift(1)

    # Past returns
    ret_1w = np.log(c / c.shift(24 * 7))
    ret_1mo = np.log(c / c.shift(24 * 30 - 1))  # cap by available data

    # Reversal (sign-flip past short-window return)
    rev = -ret_1w.shift(1)
    # Momentum (no flip past 1-month)
    mom = ret_1mo.shift(1)

    # Amihud illiquidity: |return| / dollar volume, rolled over 24h
    dollar_vol = c * v
    amihud_unit = ret_1h.abs() / dollar_vol.where(dollar_vol > 0, np.nan)
    illiq = amihud_unit.rolling(24, min_periods=12).mean().shift(1)

    out = pd.DataFrame({
        "close": c,
        "ret_1h": ret_1h,
        "ret_24h_fwd": np.log(c.shift(-24) / c),
        "ctrend": ctrend,
        "rev_1w": rev,
        "mom_1mo": mom,
        "illiq_amihud_24h": illiq,
        "dollar_vol": dollar_vol,
    })
    return out


def cross_section_factors(symbols: list[str]) -> pd.DataFrame:
    """Stacked panel — long format (ts, symbol, columns)."""
    frames = []
    for s in symbols:
        try:
            df = per_symbol_factors(s)
            df["symbol"] = s
            frames.append(df.reset_index())
        except FileNotFoundError as e:
            print(f"  [baseline] miss {s}: {e}")
    if not frames:
        return pd.DataFrame()
    panel = pd.concat(frames, ignore_index=True)

    # Add cross-section computed factors:
    #  market = ts-mean ret_1h across symbols
    #  size   = ts-rank of dollar_vol (low minus high group, post-hoc)
    panel["market"] = panel.groupby("ts")["ret_1h"].transform("mean").shift(1)
    panel["size_xs_rank"] = panel.groupby("ts")["dollar_vol"].rank(method="average")
    return panel
