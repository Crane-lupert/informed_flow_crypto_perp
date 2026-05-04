"""Phase 2 Day 23 — Multi-year Binance Vision fetch for all universe symbols.

Fetches each symbol from its first-available date on Vision through 2026-05-03.
Outputs per-symbol parquet under data/parquet_history/ + listing-date manifest.

Per-symbol-date-range (verified earlier):
  BTCUSDT          2020-09-01  → present  (~5.7 years)
  ETH/SOL/DOGE/XRP/ADA/BNB/ZEC/ENJ  2021-12-01  (~4.4 years)
  1000PEPE         2023-05-05  (~3.0 years)
  ORDI             2023-11-07  (~2.5 years)
  TAO              2024-04-11  (~2.1 years)
  SIREN            2025-03-22  (~1.1 years)
  HYPE             2025-05-30  (~1.0 year)
  RAVE             2025-12-14  (~0.4 year)
  CHIPUSDT         2026-04-16  (~18 days)

For unknown first-date symbols (LAB, ARIA, BSB, '币安人생'), probe the S3
listing first.

Resumable: per-symbol parquet is checkpointed; if rerun, only fetches
days not yet present in cache.
"""
from __future__ import annotations

import io
import re
import sys
import time
import zipfile
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, timedelta

import httpx
import pandas as pd

from .. import manifest
from .fetch_binance_vision import _fetch_one_day, _resample_5m_to_1h


END_DATE = date(2026, 5, 3)


def _ccxt_to_binance_symbol(ccxt_symbol: str) -> str:
    base = ccxt_symbol.split("/")[0]
    quote = ccxt_symbol.split("/")[1].split(":")[0]
    return f"{base}{quote}"


def _probe_first_date(client: httpx.Client, symbol: str) -> date | None:
    """Find earliest available date by querying S3 listing."""
    r = client.get(
        "https://s3-ap-northeast-1.amazonaws.com/data.binance.vision",
        params={"prefix": f"data/futures/um/daily/metrics/{symbol}/", "max-keys": 3},
        timeout=20,
    )
    if r.status_code != 200:
        return None
    m = re.search(rf"<Key>data/futures/um/daily/metrics/{re.escape(symbol)}/{re.escape(symbol)}-metrics-(\d{{4}}-\d{{2}}-\d{{2}})\.zip</Key>", r.text)
    if m:
        return date.fromisoformat(m.group(1))
    return None


def fetch_symbol_full(symbol: str, start_date: date, end_date: date,
                      parallel: int = 8, existing_path: str | None = None) -> pd.DataFrame:
    days = []
    d = start_date
    while d <= end_date:
        days.append(d)
        d += timedelta(days=1)

    # If existing parquet present, skip dates already covered
    existing_idx: set = set()
    if existing_path:
        try:
            ex = pd.read_parquet(existing_path)
            ex["ts"] = pd.to_datetime(ex["ts"], utc=True)
            existing_idx = set(ex["ts"].dt.date)
        except Exception:
            pass
    days = [d for d in days if d not in existing_idx]
    if not days:
        print(f"  [{symbol}] cache up-to-date ({len(existing_idx)} existing days)")
        return pd.read_parquet(existing_path) if existing_path else pd.DataFrame()

    print(f"  [{symbol}] fetching {len(days)} days ({days[0]} → {days[-1]}); cache has {len(existing_idx)}")
    t0 = time.time()
    results: dict = {}
    n_404 = 0
    n_err = 0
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
                    n_err += 1
                else:
                    results[day] = df
                if done % 200 == 0:
                    print(f"    [{symbol}] {done}/{len(days)} elapsed={time.time()-t0:.0f}s ok={len(results)} 404={n_404} err={n_err}")

    print(f"  [{symbol}] fetch done {time.time()-t0:.0f}s; ok={len(results)} 404={n_404} err={n_err}")
    if not results:
        return pd.DataFrame()

    full_5m = pd.concat([r for d, r in sorted(results.items())], ignore_index=True)
    hourly = _resample_5m_to_1h(full_5m).reset_index()
    return hourly


def main() -> int:
    universe = manifest.read_json("manifest_universe") or {}
    symbols_ccxt = list(universe.get("selected_symbols") or [])
    if not symbols_ccxt:
        print("[multi_fetch] manifest_universe missing")
        return 1

    out_dir = manifest.REPO_ROOT / "data" / "parquet_history"
    out_dir.mkdir(parents=True, exist_ok=True)

    print(f"[multi_fetch] probing first-available date for {len(symbols_ccxt)} symbols")
    listing_dates = {}
    with httpx.Client() as client:
        for ccxt_sym in symbols_ccxt:
            binance_sym = _ccxt_to_binance_symbol(ccxt_sym)
            d = _probe_first_date(client, binance_sym)
            listing_dates[binance_sym] = d.isoformat() if d else None
            print(f"  {binance_sym:<14}  first available: {d}")

    print(f"\n[multi_fetch] starting fetches (sequential per symbol, parallel within)")
    summary = []
    for ccxt_sym in symbols_ccxt:
        binance_sym = _ccxt_to_binance_symbol(ccxt_sym)
        first_d = listing_dates.get(binance_sym)
        if not first_d:
            print(f"  {binance_sym}: skipping (no data)")
            continue
        out_path = out_dir / f"{binance_sym}_metrics_1h_full.parquet"
        df = fetch_symbol_full(
            binance_sym,
            start_date=date.fromisoformat(first_d),
            end_date=END_DATE,
            parallel=8,
            existing_path=str(out_path) if out_path.exists() else None,
        )
        if df.empty:
            continue
        df.to_parquet(out_path, index=False)
        summary.append({
            "symbol": binance_sym,
            "ccxt_symbol": ccxt_sym,
            "first_date": first_d,
            "last_date": str(df["ts"].max().date()),
            "n_hourly_obs": int(len(df)),
            "file_size_mb": round(out_path.stat().st_size / 1e6, 2),
        })

    df_summary = pd.DataFrame(summary).sort_values("n_hourly_obs", ascending=False)
    print("\n[multi_fetch] summary:")
    print(df_summary.to_string(index=False))

    g = manifest.read_json("manifest_global") or {}
    g["day23_multi_year_fetch"] = {
        "end_date": str(END_DATE),
        "n_symbols_fetched": len(summary),
        "total_hourly_obs": int(df_summary["n_hourly_obs"].sum()) if len(df_summary) else 0,
        "per_symbol": summary,
        "listing_dates": listing_dates,
    }
    manifest.write_json("manifest_global", g)
    print(f"\n[multi_fetch] total {df_summary['n_hourly_obs'].sum() if len(df_summary) else 0:,} hourly bar-coin observations across {len(summary)} symbols")
    return 0


if __name__ == "__main__":
    sys.exit(main())
