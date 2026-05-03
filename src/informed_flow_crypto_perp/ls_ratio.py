"""§2.2b Top-trader long/short position-ratio — DIRECTIONAL (follow, not fade).

Signal: -zscore(log(long_short_ratio), rolling 24h).
Correlation with forward BTC perp return is **negative** at 1h / 4h / 24h
(IC -0.10 / -0.19 / -0.26). The economic reading of that negative IC,
given the `-z` construction, is: **top-trader position extremes are
informative, and you should trade WITH them, not against them.** See
research/backtests/ls_ratio_backtest.md — the "flip" (follow) sign
convention wins cleanly; the naive "fade" sign loses.

Keeping the signal as `-zscore(...)` here so the IC sweep table reads
"negative IC = signal points wrong way" (standard quant convention) —
downstream backtests are responsible for choosing the trade sign
(= -sign(signal) for this one).

Construction:
  1. Log transform — makes the ratio symmetric around log(1)=0 so a shift
     from 0.9 to 1.0 matters as much as 1.0 to 1.11.
  2. 24h detrend window — the positioning mean-reversion half-life is
     well under a day; daily z captures "extreme vs recent norm" without
     inheriting the 168h drift that previously broke ADF.

Past-only rolling stats via .shift(1). 30-day data cap (Binance REST).
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .data_cache.load import load

NAME = "ls_ratio"
HORIZONS: dict[str, int] = {"1h": 1, "4h": 4, "24h": 24}

_WINDOW = 24  # hours: short detrend window to ensure stationarity
_MIN_PERIODS = 12


def compute() -> tuple[pd.Series, dict[str, pd.Series]]:
    ls = load("ls_top_pos_BTC_USDT_1h_30d")
    perp = load("perp_BTC_USDT_1h_365d")

    ratio = ls["long_short_ratio"].sort_index()
    price = perp["c"].sort_index()

    idx = ratio.index.intersection(price.index)
    ratio = ratio.reindex(idx)
    price = price.reindex(idx)

    log_ratio = np.log(ratio)
    mean = log_ratio.rolling(_WINDOW, min_periods=_MIN_PERIODS).mean().shift(1)
    std = log_ratio.rolling(_WINDOW, min_periods=_MIN_PERIODS).std().shift(1)
    signal = -((log_ratio - mean) / std)

    fwd: dict[str, pd.Series] = {}
    for label, hours in HORIZONS.items():
        fwd[label] = np.log(price.shift(-hours) / price)

    df = pd.concat([signal.rename("s")] + [v.rename(k) for k, v in fwd.items()], axis=1).dropna()
    return df["s"], {h: df[h] for h in HORIZONS}
