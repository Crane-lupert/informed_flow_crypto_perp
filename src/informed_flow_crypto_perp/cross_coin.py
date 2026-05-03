"""Cross-coin per-symbol ls_ratio_gated signal compute.

Reuses the BTC-derived dominance gate (BTC dominance is global, applies
to every coin's "alts vs BTC" regime) and the per-symbol LS ratio
z-score logic from ls_ratio.py. Signal := -zscore(log(LS_ratio), 24h)
masked by `dominance_z > 0.5`.

Returns DataFrame[symbol -> hourly signal Series], indexed by ts.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from . import manifest
from .data_cache.load import CACHE_DIR, load
from .ls_ratio_gated import _DOMINANCE_Z_GATE, _DOM_MIN_PERIODS, _DOM_WINDOW_DAYS

LS_WINDOW = 24
LS_MIN_PERIODS = 12


def _ls_ratio_signal(binance_sym: str) -> pd.Series:
    """-zscore(log(LS_ratio), 24h, past-only) for one symbol."""
    df = load(f"ls_top_pos_{binance_sym}_1h_30d")
    ratio = df["long_short_ratio"].astype(float).sort_index()
    ratio = ratio[~ratio.index.duplicated(keep="first")]
    log_r = np.log(ratio)
    mean = log_r.rolling(LS_WINDOW, min_periods=LS_MIN_PERIODS).mean().shift(1)
    std = log_r.rolling(LS_WINDOW, min_periods=LS_MIN_PERIODS).std().shift(1)
    return -(log_r - mean) / std


def _dominance_z_hourly(target_index: pd.DatetimeIndex) -> pd.Series:
    """Past-only 30d dominance z, ffilled onto hourly index."""
    dom = load("dominance_365d")
    series = dom["btc_dominance_pct"].astype(float).sort_index()
    series = series[~series.index.duplicated(keep="first")]
    mean = series.rolling(_DOM_WINDOW_DAYS, min_periods=_DOM_MIN_PERIODS).mean().shift(1)
    std = series.rolling(_DOM_WINDOW_DAYS, min_periods=_DOM_MIN_PERIODS).std().shift(1)
    dom_z = ((series - mean) / std).dropna()

    left_t = pd.to_datetime(pd.Index(target_index), utc=True).astype("datetime64[ns, UTC]")
    right_t = pd.to_datetime(pd.Index(dom_z.index), utc=True).astype("datetime64[ns, UTC]")
    left = pd.DataFrame({"t": left_t, "_pos": np.arange(len(left_t))})
    right = pd.DataFrame({"t": right_t, "z": dom_z.values})
    merged = pd.merge_asof(
        left.sort_values("t"), right.sort_values("t"), on="t", direction="backward"
    )
    merged = merged.sort_values("_pos")
    return pd.Series(merged["z"].values, index=target_index, name="dominance_z")


def per_symbol_gated_signal(ccxt_symbol: str) -> pd.Series:
    binance_sym = ccxt_symbol.split("/")[0] + ccxt_symbol.split("/")[1].split(":")[0]
    base_signal = _ls_ratio_signal(binance_sym)
    dom_z = _dominance_z_hourly(base_signal.index)
    gate = dom_z > _DOMINANCE_Z_GATE
    gated = base_signal.where(gate)
    return gated.dropna().rename(ccxt_symbol)


def panel(symbols: list[str]) -> pd.DataFrame:
    """Hourly DataFrame of gated signals across symbols (NaN where missing)."""
    sigs: dict[str, pd.Series] = {}
    for sym in symbols:
        try:
            sigs[sym] = per_symbol_gated_signal(sym)
        except FileNotFoundError as e:
            print(f"  [panel] skip {sym}: {e}")
        except Exception as e:
            print(f"  [panel] error {sym}: {type(e).__name__}: {e}")
    if not sigs:
        return pd.DataFrame()
    df = pd.concat(sigs.values(), axis=1).sort_index()
    return df


def panel_ungated(symbols: list[str]) -> pd.DataFrame:
    """Hourly DataFrame of *ungated* base ls_ratio signals — fallback for
    when the dominance gate retains too few rows for per-pair correlation."""
    sigs: dict[str, pd.Series] = {}
    for sym in symbols:
        binance_sym = sym.split("/")[0] + sym.split("/")[1].split(":")[0]
        try:
            sigs[sym] = _ls_ratio_signal(binance_sym).dropna().rename(sym)
        except FileNotFoundError as e:
            print(f"  [panel] skip {sym}: {e}")
    if not sigs:
        return pd.DataFrame()
    return pd.concat(sigs.values(), axis=1).sort_index()
