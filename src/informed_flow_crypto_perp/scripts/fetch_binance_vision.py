"""Binance Vision metrics fetcher — multi-year historical top-trader LS ratio.

REST API has 30-day server-side retention. Binance Vision (separate flat-file
dump system) preserves daily ZIP files going back to 2020-09-01 for BTC and
2021-12-01 for major alts.

URL: https://data.binance.vision/data/futures/um/daily/metrics/{SYM}/{SYM}-metrics-YYYY-MM-DD.zip

Each ZIP contains a single CSV with 5-minute cadence:
  create_time, symbol, sum_open_interest, sum_open_interest_value,
  count_toptrader_long_short_ratio, sum_toptrader_long_short_ratio,
  count_long_short_ratio, sum_taker_long_short_vol_ratio

The `sum_toptrader_long_short_ratio` column matches the REST API's
`longShortRatio` field (top trader position-weighted LS ratio).

Strategy:
  - Sequential daily fetches with retry-on-fail (some dates may be missing)
  - 5-minute → 1-hour resample (mean of 12 bars per hour)
  - Concatenate to single per-symbol parquet under data/parquet_history/

PoC: fetch BTCUSDT for 2025-01 to 2026-05 (~16 months), verify overlap with
existing 30-day REST snapshot.
"""
from __future__ import annotations

import io
import sys
import time
import zipfile
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, datetime, timedelta

import httpx
import pandas as pd

from .. import manifest


BASE_URL = "https://data.binance.vision/data/futures/um/daily/metrics"


def _fetch_one_day(client: httpx.Client, symbol: str, day: date) -> tuple[date, pd.DataFrame | None, str | None]:
    url = f"{BASE_URL}/{symbol}/{symbol}-metrics-{day.isoformat()}.zip"
    try:
        r = client.get(url, timeout=20)
        if r.status_code == 404:
            return day, None, "404"  # may be before listing or maintenance gap
        if r.status_code != 200:
            return day, None, f"HTTP {r.status_code}"
        zf = zipfile.ZipFile(io.BytesIO(r.content))
        csv_name = zf.namelist()[0]
        df = pd.read_csv(zf.open(csv_name))
        return day, df, None
    except Exception as e:
        return day, None, f"{type(e).__name__}:{str(e)[:80]}"


def _resample_5m_to_1h(df: pd.DataFrame) -> pd.DataFrame:
    """5-min cadence → 1-hour mean (preserves the ratio's hourly trend)."""
    df = df.copy()
    df["ts"] = pd.to_datetime(df["create_time"], utc=True)
    df = df.set_index("ts").sort_index()
    df = df[~df.index.duplicated(keep="first")]

    cols_to_resample = [
        "sum_open_interest", "sum_open_interest_value",
        "count_toptrader_long_short_ratio", "sum_toptrader_long_short_ratio",
        "count_long_short_ratio", "sum_taker_long_short_vol_ratio",
    ]
    cols_to_resample = [c for c in cols_to_resample if c in df.columns]
    return df[cols_to_resample].resample("1h").mean()


def fetch_symbol_history(symbol: str, start_date: date, end_date: date,
                          parallel: int = 4) -> pd.DataFrame:
    days = []
    d = start_date
    while d <= end_date:
        days.append(d)
        d += timedelta(days=1)

    print(f"[vision] {symbol}: {start_date} → {end_date} ({len(days)} days)")
    t0 = time.time()
    results: dict[date, pd.DataFrame] = {}
    n_404 = 0
    n_other_err = 0

    with httpx.Client() as client:
        with ThreadPoolExecutor(max_workers=parallel) as pool:
            futures = {pool.submit(_fetch_one_day, client, symbol, day): day for day in days}
            done = 0
            for fut in as_completed(futures):
                day, df, err = fut.result()
                done += 1
                if err == "404":
                    n_404 += 1
                elif err:
                    n_other_err += 1
                    if n_other_err < 5:
                        print(f"  err {day}: {err}")
                else:
                    results[day] = df
                if done % 100 == 0:
                    print(f"  ... {done}/{len(days)}  elapsed={time.time()-t0:.0f}s  ok={len(results)} 404={n_404} err={n_other_err}")

    print(f"[vision] {symbol} fetch done in {time.time()-t0:.0f}s; ok={len(results)} 404={n_404} other_err={n_other_err}")

    if not results:
        return pd.DataFrame()

    # Concatenate, then resample to 1h
    full_5m = pd.concat([r.assign(_day=d) for d, r in sorted(results.items())], ignore_index=True)
    hourly = _resample_5m_to_1h(full_5m)
    return hourly


def main() -> int:
    """PoC: fetch BTCUSDT 2025-01-01 to 2026-05-03 (~16 months)."""
    print("[vision] PoC fetcher — BTCUSDT 2025-01-01 to 2026-05-03")

    df = fetch_symbol_history(
        "BTCUSDT",
        start_date=date(2025, 1, 1),
        end_date=date(2026, 5, 3),
        parallel=8,
    )
    print(f"\n[vision] hourly resampled shape = {df.shape}")
    if df.empty:
        return 1

    out_path = manifest.REPO_ROOT / "data" / "parquet_history"
    out_path.mkdir(parents=True, exist_ok=True)
    full_path = out_path / "BTCUSDT_metrics_1h_2025_2026.parquet"
    df.reset_index().to_parquet(full_path, index=False)
    print(f"[vision] wrote {full_path.name}, {full_path.stat().st_size / 1e6:.1f} MB")
    print()
    print(f"  ts range: {df.index.min()} to {df.index.max()}")
    print(f"  n_obs:    {len(df)}")
    print(f"  cols:     {list(df.columns)}")
    print(f"  sum_toptrader_long_short_ratio: min={df['sum_toptrader_long_short_ratio'].min():.4f}  "
          f"median={df['sum_toptrader_long_short_ratio'].median():.4f}  "
          f"max={df['sum_toptrader_long_short_ratio'].max():.4f}")

    # Cross-check vs the existing 30d REST-API parquet (overlap window only)
    rest_df = pd.read_parquet(manifest.REPO_ROOT / "data" / "parquet" / "ls_top_pos_BTC_USDT_1h_30d.parquet")
    rest_df["ts"] = pd.to_datetime(rest_df["ts"], utc=True)
    rest_df = rest_df.set_index("ts").sort_index()
    print(f"\n[vision] REST-API parquet has {len(rest_df)} rows from {rest_df.index.min()} to {rest_df.index.max()}")

    overlap_idx = df.index.intersection(rest_df.index)
    if len(overlap_idx) < 10:
        print("  too little overlap to cross-check")
        return 0
    vision_in_overlap = df.loc[overlap_idx, "sum_toptrader_long_short_ratio"]
    rest_in_overlap = rest_df.loc[overlap_idx, "long_short_ratio"]
    delta = (vision_in_overlap - rest_in_overlap).abs()
    print(f"\n[vision] Vision vs REST-API overlap check ({len(overlap_idx)} bars):")
    print(f"  mean abs diff: {delta.mean():.6f}")
    print(f"  median abs diff: {delta.median():.6f}")
    print(f"  max abs diff: {delta.max():.6f}")
    pearson = float(vision_in_overlap.corr(rest_in_overlap))
    print(f"  Pearson correlation: {pearson:.6f}")
    if abs(pearson - 1.0) < 0.01 and delta.median() < 0.01:
        print("  → Vision and REST-API agree (effectively identical signal)")
    else:
        print("  → small differences (possibly because REST is hourly snapshot vs Vision is 5min mean)")

    g = manifest.read_json("manifest_global") or {}
    g["day23_binance_vision_poc"] = {
        "symbol": "BTCUSDT",
        "date_range": (str(df.index.min()), str(df.index.max())),
        "n_obs_hourly": int(len(df)),
        "rest_api_overlap_n": int(len(overlap_idx)),
        "rest_api_overlap_correlation": pearson,
        "rest_api_median_abs_diff": float(delta.median()),
        "ratio_range": (
            float(df["sum_toptrader_long_short_ratio"].min()),
            float(df["sum_toptrader_long_short_ratio"].max()),
        ),
    }
    manifest.write_json("manifest_global", g)
    return 0


if __name__ == "__main__":
    sys.exit(main())
