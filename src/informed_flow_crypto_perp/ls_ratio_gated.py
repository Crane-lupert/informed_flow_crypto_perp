"""Gated long/short-ratio reversal (§2.2b + §3.3 overlay).

Composed signal: the base `ls_ratio` signal masked by the dominance
regime gate from the §3.3 overlay experiment
(`research/backtests/dominance_overlay_ic.md`). On that experiment the
24h horizon of ls_ratio showed a 1.60x IC lift
(base -0.263 -> -0.420) on the "dominance rising" subset
(`dominance_z > +0.5`, n=334, ~49% of the base window). Filters B
(z < -0.5) and C (|z| < 0.5) did NOT clear the 1.5x gate for ls_ratio
and so are not included here.

Construction
------------
1. Reuse `research.signals.ls_ratio.compute()` -> (signal, fwd_dict).
2. Reconstruct the past-only 30-day rolling z of
   `btc_dominance_pct` (same window / min_periods as the overlay
   experiment, matching `research.signals.dominance`).
3. Align the daily dominance z onto the ls_ratio signal's hourly
   DatetimeIndex by forward-fill so every hourly bar inside a UTC day
   carries the same z.
4. Gate: set the signal to NaN on rows where `dominance_z <= 0.5`.
   Keep the rest.
5. Drop the rows where either the signal or any forward-return entry is
   NaN so downstream consumers (IC check, backtest) get aligned series.

Honesty flags
-------------
- The dominance series used here was **reconstructed** from top-20
  `/coins/{id}/market_chart` market caps, not from
  `/global/market_cap_chart` (paywalled). That proxy misses the long
  tail (~5-10% of true total mcap) so the absolute dominance level is
  biased upward by a few percentage points. The 30-day rolling z
  absorbs that slowly-drifting multiplicative bias; the gate only
  cares about "today's dominance vs recent trend", not the level.
- The gate threshold `_DOMINANCE_Z_GATE = 0.5` is **not tuned**. It is
  inherited verbatim from the overlay experiment's bucket boundary
  (`dominance_overlay_ic.py:Z_THRESHOLD`). Future work should sweep
  it before promoting -- at n=334 retained samples the headline IC is
  already in max-over-small-grid territory; moving the gate risks
  overfitting further.
- Dominance is a daily print ffilled onto the hourly grid, so 24
  consecutive hourly bars share the same gate decision. Effective
  independent-sample n is roughly `len(signal) / 24`.

Sign convention matches the base module: emitted signal is
`-zscore(log(long_short_ratio))` on retained rows. Backtests read
"negative IC = signal points wrong way"; the cost-aware backtest
flips the sign via `-sign(signal)` = `sign(z)`.

Past-only throughout: base signal uses `.shift(1)` on its rolling
stats, and the dominance z uses `.shift(1)` on its 30-day rolling
mean/std before dividing into the current print.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .data_cache.load import load
from .ls_ratio import compute as _ls_compute

NAME = "ls_ratio_gated"
HORIZONS: dict[str, int] = {"1h": 1, "4h": 4, "24h": 24}

# Gate threshold inherited from the overlay experiment (filter A band).
# NOT tuned — see module docstring. Move as a scalar if future work
# sweeps it.
_DOMINANCE_Z_GATE = 0.5

# Dominance rolling-window parameters -- kept in sync with
# research/signals/dominance.py and research/backtests/dominance_overlay_ic.py
# so the regime definition is identical across the three entrypoints.
_DOM_WINDOW_DAYS = 30
_DOM_MIN_PERIODS = 10


def _dominance_z_hourly(target_index: pd.DatetimeIndex) -> pd.Series:
    """Build past-only 30-day dominance z and ffill onto ``target_index``.

    Returns a Series indexed by ``target_index`` (may contain NaN on
    rows before the rolling window fills).
    """
    dom = load("dominance_365d")
    series = dom["btc_dominance_pct"].astype(float).sort_index()
    series = series[~series.index.duplicated(keep="first")]

    mean = series.rolling(_DOM_WINDOW_DAYS, min_periods=_DOM_MIN_PERIODS).mean().shift(1)
    std = series.rolling(_DOM_WINDOW_DAYS, min_periods=_DOM_MIN_PERIODS).std().shift(1)
    dom_z = ((series - mean) / std).dropna()
    dom_z.name = "dominance_z"

    # merge_asof to ffill daily z onto the (generally hourly) target
    # index. Normalise both sides to UTC-ns so the merge doesn't trip on
    # resolution mismatches.
    left_t = pd.to_datetime(pd.Index(target_index), utc=True).astype("datetime64[ns, UTC]")
    right_t = pd.to_datetime(pd.Index(dom_z.index), utc=True).astype("datetime64[ns, UTC]")
    left = pd.DataFrame({"t": left_t, "_pos": np.arange(len(left_t))})
    right = pd.DataFrame({"t": right_t, "dominance_z": dom_z.values})
    merged = pd.merge_asof(
        left.sort_values("t"),
        right.sort_values("t"),
        on="t",
        direction="backward",
    )
    merged = merged.sort_values("_pos")
    return pd.Series(
        merged["dominance_z"].values, index=target_index, name="dominance_z"
    )


def compute() -> tuple[pd.Series, dict[str, pd.Series]]:
    base_signal, base_fwd = _ls_compute()

    # Defensive: ensure DatetimeIndex so the merge_asof alignment works.
    if not isinstance(base_signal.index, pd.DatetimeIndex):
        raise TypeError(
            "ls_ratio base signal must carry a DatetimeIndex for gating"
        )

    dom_z = _dominance_z_hourly(base_signal.index)

    # Mask: keep rows where dominance_z > gate. Everything else -> NaN.
    gate_mask = dom_z > _DOMINANCE_Z_GATE
    gated = base_signal.where(gate_mask)

    # Align and drop rows that are NaN in the gated signal or any
    # forward-return column.
    pieces = [gated.rename("s")] + [
        base_fwd[h].rename(h) for h in HORIZONS
    ]
    df = pd.concat(pieces, axis=1).dropna()
    return df["s"], {h: df[h] for h in HORIZONS}
