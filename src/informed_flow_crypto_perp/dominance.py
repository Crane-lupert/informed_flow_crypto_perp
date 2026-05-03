"""§3.3 BTC-dominance regime signal (Coingecko platform data).

Signal: past-only z-score of BTC dominance (btc_mcap / total_crypto_mcap)
over a rolling 30-day window. The hypothesis is that dominance *level*
relative to its recent mean predicts the next-bar direction of BTC itself:

    - dominance rising above its recent mean  -> capital rotating INTO
      BTC from alts -> risk-off inside crypto -> BTC tends to hold up or
      lead short-term.
    - dominance falling below its recent mean -> alt season -> capital
      leaving BTC -> BTC underperforms.

IC sign should therefore be *positive* if dominance is a useful
directional predictor of BTC perp forward returns.

Implementation notes
--------------------
Source parquet is `dominance_365d.parquet` from `research/data_cache/build.py`
(`build_dominance_history`), which reconstructs daily dominance from
`/coins/{id}/market_chart` per-coin market caps (top-20 universe). Free
Coingecko resolution is **daily**, so we resample to hourly by forward
fill -- the intraday points are artificially constant within a UTC day.
The IC read below should be interpreted as "yesterday's dominance print
predicts today's BTC move" rather than as a high-frequency signal.

Past-only: z-score uses a 30-period (30-day) rolling mean/std shifted by
one period before dividing into the current print. Forward returns are
BTC perp log return across the horizon.

This module is included in the standard IC sweep interface; the overlay
backtest in `research/backtests/dominance_overlay_ic.py` reuses the same
dominance series (not `compute()`'s z-score) so it can build its own
regime buckets.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .data_cache.load import load

NAME = "dominance"
HORIZONS: dict[str, int] = {"1h": 1, "4h": 4, "24h": 24}

_WINDOW = 30   # days, matched to the rolling window in the overlay backtest
_MIN_PERIODS = 10


def compute() -> tuple[pd.Series, dict[str, pd.Series]]:
    dom = load("dominance_365d")
    # Daily series indexed by UTC midnight; column 'btc_dominance_pct'.
    series = dom["btc_dominance_pct"].astype(float).sort_index()
    series = series[~series.index.duplicated(keep="first")]

    # Past-only rolling stats.
    mean = series.rolling(_WINDOW, min_periods=_MIN_PERIODS).mean().shift(1)
    std = series.rolling(_WINDOW, min_periods=_MIN_PERIODS).std().shift(1)
    dom_z = (series - mean) / std
    dom_z.name = "dominance_z"

    # Resample dominance z-score to hourly by ffill so it aligns with the
    # 1h BTC perp grid. Daily cadence means every hour inside a UTC day
    # carries the same z; dropna on the join below keeps only the hours
    # where dominance has actually been stamped.
    perp = load("perp_BTC_USDT_1h_365d")
    price = perp["c"].astype(float).sort_index()
    price = price[~price.index.duplicated(keep="first")]

    # Build hourly grid spanning the dominance range and ffill the daily z.
    hourly_idx = price.index.intersection(
        pd.date_range(series.index.min(), series.index.max() + pd.Timedelta(hours=23),
                      freq="1h", tz="UTC")
    )
    dom_z_hourly = dom_z.reindex(price.index, method="ffill")

    fwd: dict[str, pd.Series] = {}
    for label, hours in HORIZONS.items():
        fwd[label] = np.log(price.shift(-hours) / price)

    df = pd.concat(
        [dom_z_hourly.rename("s")] + [v.rename(k) for k, v in fwd.items()],
        axis=1,
    ).dropna()
    return df["s"], {h: df[h] for h in HORIZONS}
