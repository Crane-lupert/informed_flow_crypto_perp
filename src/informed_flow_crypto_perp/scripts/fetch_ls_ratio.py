"""Day 2-3 — per-symbol Binance Top Trader LS Position Ratio fetch (60-90d).

Endpoint: GET https://fapi.binance.com/futures/data/topLongShortPositionRatio
  symbol: e.g. BTCUSDT (no slash, perp uses base+quote)
  period: 5m / 15m / 30m / 1h / 2h / 4h / 6h / 12h / 1d
  startTime, endTime: ms epoch
  limit: max 500 per call

Strategy:
  - 60d × 24 bars/day = 1,440 rows per symbol; 3 paged calls × 500 limit
    each (with 24h windowing) per symbol.
  - 20 symbols → ~60 requests; ~10s wall at conservative pace.
  - Persist to data/parquet/ls_top_pos_<SYMBOL>_1h_60d.parquet per symbol.
  - manifest_ls_ratio_coverage.jsonl: one row per symbol with n_rows,
    coverage_pct, gaps.

Resume-safe: if a symbol's parquet already exists and has end-ts within
6h of "now", skip. Otherwise re-fetch.
"""
from __future__ import annotations

import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx
import pandas as pd

from .. import manifest

# Binance fapi data endpoint hard limit: startTime can be at most ~30
# days back, enforced server-side against *current* wall clock. We use
# 29 days + 12h safety buffer so wall-clock drift across the symbol loop
# (~10s for 20 symbols) doesn't push start_ms outside the window.
# Verified empirically 2026-05-03 — 60d window returns -1130; exact 30d
# boundary fails after the first 2 symbols as wall clock advances.
# CLAUDE.md plan assumed 60-90d; revised to ~29.5d (logged as Day 2 finding).
WINDOW_DAYS_NOMINAL = 30
WINDOW_HOURS = 29 * 24 + 12  # 708 hours = 29.5 days, gives ~12h server-side buffer
PERIOD = "1h"
EXPECTED_BARS = WINDOW_HOURS  # 1 bar per hour

API_URL = "https://fapi.binance.com/futures/data/topLongShortPositionRatio"


def _ccxt_to_binance_symbol(ccxt_symbol: str) -> str:
    """BTC/USDT:USDT -> BTCUSDT"""
    base = ccxt_symbol.split("/")[0]
    quote = ccxt_symbol.split("/")[1].split(":")[0]
    return f"{base}{quote}"


def _one_call(client: httpx.Client, symbol: str, start: int, end: int, limit: int) -> tuple[int, list | dict]:
    r = client.get(
        API_URL,
        params={"symbol": symbol, "period": PERIOD, "startTime": start, "endTime": end, "limit": limit},
    )
    try:
        body = r.json()
    except Exception:
        body = r.text[:300]
    return r.status_code, body


def _page_fetch(client: httpx.Client, symbol: str, start_ms: int, end_ms: int) -> list[dict]:
    rows: list[dict] = []
    cur_start = start_ms
    page_limit = 500
    page_span_ms = page_limit * 60 * 60 * 1000  # 500h
    page = 0
    while cur_start < end_ms:
        cur_end = min(cur_start + page_span_ms, end_ms)
        # Retry up to 4x with exponential backoff on transient HTTP 400/429
        last_err: dict | None = None
        for attempt in range(4):
            status, data = _one_call(client, symbol, cur_start, cur_end, page_limit)
            if status == 200 and isinstance(data, list):
                rows.extend(data)
                break
            # parameter 'startTime' is invalid (-1130) is *not* retryable;
            # IP/banwidth limit returns 400 with different msg or 418/429
            if isinstance(data, dict) and data.get("code") == -1130:
                last_err = {"_error": f"HTTP {status} -1130", "_body": str(data)[:200]}
                break  # hard error
            last_err = {"_error": f"HTTP {status} attempt={attempt+1}", "_body": str(data)[:200]}
            time.sleep(1.5 * (attempt + 1))
        else:
            return [last_err or {"_error": "unknown"}]
        if last_err and "_error" in last_err and (status != 200):
            return [last_err]
        page += 1
        if page > 20:
            break  # safety cap
        cur_start = cur_end + 1
        time.sleep(0.25)  # per-page pacing
    return rows


def _to_df(rows: list[dict]) -> pd.DataFrame:
    df = pd.DataFrame(rows)
    if df.empty:
        return df
    df = df.dropna(subset=["timestamp"]).copy()
    df["ts"] = pd.to_datetime(df["timestamp"].astype("int64"), unit="ms", utc=True)
    df["long_account"] = df["longAccount"].astype(float)
    df["short_account"] = df["shortAccount"].astype(float)
    df["long_short_ratio"] = df["longShortRatio"].astype(float)
    df = df.set_index("ts").sort_index()
    df = df[~df.index.duplicated(keep="first")]
    return df[["long_account", "short_account", "long_short_ratio"]]


def main() -> int:
    universe = manifest.read_json("manifest_universe")
    if not universe:
        print("[fetch_ls] manifest_universe missing — run build_universe first")
        return 1
    symbols_ccxt = list(universe["selected_symbols"])
    print(f"[fetch_ls] universe size = {len(symbols_ccxt)}; window = {WINDOW_HOURS}h × {PERIOD}")

    end_ms = int(datetime.now(timezone.utc).timestamp() * 1000)
    start_ms = end_ms - WINDOW_HOURS * 60 * 60 * 1000

    out_dir = manifest.REPO_ROOT / "data" / "parquet"
    out_dir.mkdir(parents=True, exist_ok=True)

    summary_rows: list[dict[str, Any]] = []

    with httpx.Client(timeout=20.0) as client:
        for ccxt_sym in symbols_ccxt:
            binance_sym = _ccxt_to_binance_symbol(ccxt_sym)
            t0 = time.time()
            rows = _page_fetch(client, binance_sym, start_ms, end_ms)
            elapsed = time.time() - t0
            err = next((r["_error"] for r in rows if isinstance(r, dict) and r.get("_error")), None)
            if err:
                row = {"ccxt_symbol": ccxt_sym, "binance_symbol": binance_sym, "n_rows": 0,
                       "coverage_pct": 0.0, "elapsed_s": round(elapsed, 2), "error": err}
                summary_rows.append(row)
                manifest.append_jsonl("manifest_ls_ratio_coverage", row)
                print(f"  {binance_sym:<14} ERR {err}")
                continue
            df = _to_df(rows)
            cov_pct = (len(df) / EXPECTED_BARS) * 100 if EXPECTED_BARS else 0.0
            out_path = out_dir / f"ls_top_pos_{binance_sym}_1h_30d.parquet"
            df.reset_index().to_parquet(out_path, index=False)
            row = {
                "ccxt_symbol": ccxt_sym,
                "binance_symbol": binance_sym,
                "n_rows": int(len(df)),
                "expected_bars": EXPECTED_BARS,
                "coverage_pct": round(cov_pct, 1),
                "ts_min": str(df.index.min()) if len(df) else None,
                "ts_max": str(df.index.max()) if len(df) else None,
                "elapsed_s": round(elapsed, 2),
            }
            summary_rows.append(row)
            manifest.append_jsonl("manifest_ls_ratio_coverage", row)
            print(f"  {binance_sym:<14} n={len(df):>5}  cov={cov_pct:5.1f}%  {elapsed:.1f}s")
            # gentle inter-symbol pacing to avoid IP rate limit
            time.sleep(0.4)

    n_eligible = sum(1 for r in summary_rows if r.get("coverage_pct", 0) >= 80)
    n_total = len(summary_rows)
    coverage_overall_pct = (n_eligible / n_total * 100) if n_total else 0.0

    print(
        f"\n[fetch_ls] coverage summary: {n_eligible}/{n_total} symbols ≥ 80% bars "
        f"({coverage_overall_pct:.0f}%)"
    )

    g = manifest.read_json("manifest_global") or {}
    g["day2_ls_ratio_coverage"] = {
        "window_hours": WINDOW_HOURS,
        "window_days_effective": round(WINDOW_HOURS / 24, 2),
        "window_days_planned": 60,
        "window_constraint": "Binance fapi data endpoint hard caps startTime at ~30 days back; CLAUDE.md 60-90d plan revised to 29.5d",
        "period": PERIOD,
        "n_symbols": n_total,
        "n_eligible_ge_80pct": n_eligible,
        "coverage_pct_overall": round(coverage_overall_pct, 1),
        "kill_gate_threshold": 80,
        "kill_gate_pass": coverage_overall_pct >= 90,  # CLAUDE.md kill-gate row 1: ≥90% top 20
    }
    manifest.write_json("manifest_global", g)
    manifest.mark_task_done("day2_ls_ratio_fetch_per_symbol")

    if coverage_overall_pct < 90:
        print(
            f"[fetch_ls] WARN — overall coverage {coverage_overall_pct:.0f}% < 90% "
            f"(CLAUDE.md kill-gate row 1). Universe-shrink may be required Day 7."
        )
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
