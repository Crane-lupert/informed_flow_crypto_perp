"""Day 3 — per-symbol BTC perp 1h klines fetch (~30d).

CCXT binanceusdm.fetch_ohlcv(symbol, '1h', limit=720). Free public REST.
Persists to data/parquet/perp_<SYMBOL>_1h_30d.parquet per symbol.
"""
from __future__ import annotations

import sys
import time
from typing import Any

import ccxt
import pandas as pd

from .. import manifest

WINDOW_HOURS = 720  # 30d × 24h


def main() -> int:
    universe = manifest.read_json("manifest_universe")
    if not universe:
        print("[fetch_perp] manifest_universe missing")
        return 1
    symbols_ccxt = list(universe["selected_symbols"])
    print(f"[fetch_perp] {len(symbols_ccxt)} symbols × {WINDOW_HOURS}h klines")

    ex = ccxt.binanceusdm({"enableRateLimit": True})
    out_dir = manifest.REPO_ROOT / "data" / "parquet"
    out_dir.mkdir(parents=True, exist_ok=True)

    summary: list[dict[str, Any]] = []
    t0 = time.time()
    for sym in symbols_ccxt:
        ts0 = time.time()
        try:
            ohlcv = ex.fetch_ohlcv(sym, timeframe="1h", limit=WINDOW_HOURS)
            df = pd.DataFrame(ohlcv, columns=["timestamp", "o", "h", "l", "c", "v"])
            df["ts"] = pd.to_datetime(df["timestamp"].astype("int64"), unit="ms", utc=True)
            df = df.set_index("ts").sort_index()
            df = df[~df.index.duplicated(keep="first")]
            sym_clean = sym.replace("/", "_").replace(":", "_")
            out_path = out_dir / f"perp_{sym_clean}_1h_30d.parquet"
            df.reset_index().to_parquet(out_path, index=False)
            elapsed = time.time() - ts0
            row = {"symbol": sym, "n_rows": int(len(df)), "elapsed_s": round(elapsed, 2)}
            summary.append(row)
            print(f"  {sym:<22} n={len(df):>4}  {elapsed:.1f}s")
        except Exception as e:
            row = {"symbol": sym, "error": f"{type(e).__name__}:{str(e)[:120]}"}
            summary.append(row)
            print(f"  {sym:<22} ERR {row['error']}")

    print(f"[fetch_perp] done in {time.time()-t0:.0f}s")
    manifest.append_jsonl("manifest_features", {"event": "fetch_perp_klines", "n_symbols": len(summary), "summary": summary})
    return 0


if __name__ == "__main__":
    sys.exit(main())
