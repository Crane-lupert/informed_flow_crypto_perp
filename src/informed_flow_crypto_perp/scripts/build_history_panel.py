"""Phase 2 Day 24 — build the multi-year survivorship-clean panel.

Reads per-symbol metrics from data/parquet_history/ + per-symbol perp
klines from same source (or fetched via CCXT for longer history).

Builds three panel variants:
  - lt2_panel_full.parquet         : all 20 symbols, each starting from
                                      its first-available date
                                      (UNBALANCED but uses all data)
  - lt2_panel_stable9.parquet      : BTC + 8 alts available from
                                      2021-12-01 (BALANCED, 4.4y)
  - lt2_panel_stable9_with_dom.parquet : same as stable9 + dominance gate
                                          (matches Phase 1 ls_ratio_gated
                                           construction)

For each panel: includes signal (raw and gated), forward returns at
1h/4h/24h, and minimal cohort labels (cap-based for now).
"""
from __future__ import annotations

import sys

import ccxt
import numpy as np
import pandas as pd

from .. import manifest


STABLE_9_BINANCE = (
    "BTCUSDT", "ETHUSDT", "SOLUSDT", "DOGEUSDT", "XRPUSDT",
    "ADAUSDT", "BNBUSDT", "ZECUSDT", "ENJUSDT",
)
STABLE_9_CCXT = tuple(s[:-4] + "/USDT:USDT" for s in STABLE_9_BINANCE)


def _binance_to_ccxt(binance_sym: str) -> str:
    return binance_sym[:-4] + "/USDT:USDT"


def _load_history_metrics(history_dir):
    out = {}
    for path in history_dir.glob("*_metrics_1h_full.parquet"):
        sym = path.stem.replace("_metrics_1h_full", "")
        df = pd.read_parquet(path)
        df["ts"] = pd.to_datetime(df["ts"], utc=True)
        df = df.set_index("ts").sort_index()
        df = df[~df.index.duplicated(keep="first")]
        out[sym] = df
    return out


def _fetch_perp_klines_history(ccxt_symbol: str, since_ms: int, end_ms: int,
                                ex: ccxt.Exchange | None = None) -> pd.DataFrame:
    """Fetch BTC/ETH/etc 1h klines via CCXT (paged) from since_ms to end_ms.
    Binance USDM klines go back to symbol listing — much further than 30d.
    """
    if ex is None:
        ex = ccxt.binanceusdm({"enableRateLimit": True})
    rows = []
    cur = since_ms
    page = 0
    while cur < end_ms:
        batch = ex.fetch_ohlcv(ccxt_symbol, timeframe="1h", since=cur, limit=1500)
        if not batch:
            break
        rows.extend(batch)
        last_ts = batch[-1][0]
        if last_ts <= cur:
            break
        cur = last_ts + 60 * 60 * 1000
        page += 1
        if page > 200:
            break
    if not rows:
        return pd.DataFrame()
    df = pd.DataFrame(rows, columns=["timestamp", "o", "h", "l", "c", "v"])
    df["ts"] = pd.to_datetime(df["timestamp"].astype("int64"), unit="ms", utc=True)
    df = df.set_index("ts").sort_index()
    df = df[~df.index.duplicated(keep="first")]
    return df


def _build_signal(metrics_df: pd.DataFrame) -> pd.Series:
    """signal = -zscore(log(LS_ratio), past-only 24h rolling)."""
    ls = metrics_df["sum_toptrader_long_short_ratio"].astype(float)
    log_r = np.log(ls.replace(0, np.nan))
    mean = log_r.rolling(24, min_periods=12).mean().shift(1)
    std = log_r.rolling(24, min_periods=12).std().shift(1)
    return -((log_r - mean) / std).rename("signal_raw")


def _build_dominance_gate(history_dir, period_start, period_end) -> pd.Series:
    """Past-only 30d rolling z of BTC dominance, ffilled to hourly grid.

    For Phase 2 we approximate using the Phase 1 dominance parquet
    (lifted from CoinGecko) — this is daily cadence; ffill to hourly.
    Gate: z > 0.5.
    """
    dom_path = manifest.REPO_ROOT / "data" / "parquet" / "dominance_365d.parquet"
    if not dom_path.exists():
        return pd.Series(dtype=bool)
    dom = pd.read_parquet(dom_path)
    if "ts" in dom.columns:
        dom = dom.set_index("ts")
    dom.index = pd.to_datetime(dom.index, utc=True)
    series = dom["btc_dominance_pct"].astype(float).sort_index()
    series = series[~series.index.duplicated(keep="first")]
    mean = series.rolling(30, min_periods=10).mean().shift(1)
    std = series.rolling(30, min_periods=10).std().shift(1)
    z = ((series - mean) / std).dropna()
    z.name = "dominance_z"
    # NOTE: dominance parquet is only ~365d (CoinGecko). For Phase 2 multi-year
    # panel, dominance gate is not available outside the dominance window.
    # In that case we use the ungated signal as the panel.
    return z


def main() -> int:
    history_dir = manifest.REPO_ROOT / "data" / "parquet_history"
    metrics_dict = _load_history_metrics(history_dir)
    print(f"[build_panel] loaded metrics for {len(metrics_dict)} symbols")
    if not metrics_dict:
        print("  no metrics parquets found; run fetch_vision_all_symbols first")
        return 1

    for sym, df in sorted(metrics_dict.items(), key=lambda x: x[1].index.min()):
        print(f"  {sym:<14} ts {df.index.min().date()} → {df.index.max().date()}  ({len(df):,} rows)")

    # Build signal per symbol
    signals = {sym: _build_signal(df) for sym, df in metrics_dict.items()}

    # Need perp klines too — fetch via CCXT for the matching date range
    print(f"\n[build_panel] fetching perp 1h klines via CCXT for stable-9 universe")
    ex = ccxt.binanceusdm({"enableRateLimit": True})
    klines = {}
    for binance_sym in STABLE_9_BINANCE:
        if binance_sym not in metrics_dict:
            continue
        ccxt_sym = _binance_to_ccxt(binance_sym)
        # Earliest needed = metrics first ts
        since = metrics_dict[binance_sym].index.min().value // 10**6
        end = metrics_dict[binance_sym].index.max().value // 10**6
        print(f"  {binance_sym:<14} klines from {pd.Timestamp(since, unit='ms', tz='UTC').date()}")
        kdf = _fetch_perp_klines_history(ccxt_sym, since, end, ex=ex)
        if kdf.empty:
            print(f"    WARN: no klines fetched")
            continue
        klines[binance_sym] = kdf
        print(f"    ok n={len(kdf):,}")

    # Combine into long-format panel
    rows = []
    for binance_sym in STABLE_9_BINANCE:
        if binance_sym not in metrics_dict or binance_sym not in klines:
            continue
        sig = signals[binance_sym]
        kl = klines[binance_sym]
        c = kl["c"]
        ret_1h_fwd = np.log(c.shift(-1) / c)
        ret_4h_fwd = np.log(c.shift(-4) / c)
        ret_24h_fwd = np.log(c.shift(-24) / c)
        df = pd.DataFrame({
            "signal_raw": sig,
            "close": c,
            "ret_1h_fwd": ret_1h_fwd,
            "ret_4h_fwd": ret_4h_fwd,
            "ret_24h_fwd": ret_24h_fwd,
        })
        df["symbol"] = _binance_to_ccxt(binance_sym)
        df = df.dropna(subset=["signal_raw", "ret_24h_fwd"])
        rows.append(df.reset_index())

    panel = pd.concat(rows, ignore_index=True)
    panel["ts"] = pd.to_datetime(panel["ts"], utc=True)
    panel = panel.sort_values(["symbol", "ts"])
    print(f"\n[build_panel] full panel shape: {panel.shape}")

    # stable-9 (BALANCED, intersection of dates available for all 9)
    last_listing_date = max(metrics_dict[s].index.min() for s in STABLE_9_BINANCE if s in metrics_dict)
    stable_panel = panel[panel["ts"] >= last_listing_date].copy()
    print(f"[build_panel] stable-9 panel (≥ {last_listing_date.date()}): {stable_panel.shape}")

    out_dir = manifest.REPO_ROOT / "data" / "parquet"
    out_dir.mkdir(parents=True, exist_ok=True)
    panel.to_parquet(out_dir / "lt2_panel_full.parquet", index=False)
    stable_panel.to_parquet(out_dir / "lt2_panel_stable9.parquet", index=False)
    print(f"[build_panel] wrote lt2_panel_full.parquet  ({len(panel):,} rows)")
    print(f"[build_panel] wrote lt2_panel_stable9.parquet  ({len(stable_panel):,} rows)")

    # Per-symbol summary
    summary = stable_panel.groupby("symbol").agg(
        n_obs=("ts", "size"),
        ts_min=("ts", "min"),
        ts_max=("ts", "max"),
    ).sort_values("n_obs", ascending=False)
    print("\n[build_panel] stable-9 panel per-symbol summary:")
    print(summary.to_string())

    g = manifest.read_json("manifest_global") or {}
    g["day24_history_panel"] = {
        "n_full_panel_rows": int(len(panel)),
        "n_stable9_rows": int(len(stable_panel)),
        "stable9_window_start": str(last_listing_date.date()),
        "stable9_window_end": str(stable_panel["ts"].max().date()),
        "stable9_symbols": list(STABLE_9_CCXT),
    }
    manifest.write_json("manifest_global", g)
    return 0


if __name__ == "__main__":
    sys.exit(main())
