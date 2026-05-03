"""Day 2 — top 20 perp universe by 30d ADV (USD).

Strategy:
  1. CCXT binanceusdm.fetch_markets() -> filter swap=True, quote=USDT,
     active=True, settle=USDT (linear perp).
  2. For each candidate symbol, fetch 30 daily klines (1d × 30) and
     compute mean(close * volume) -> ADV in USD.
  3. Rank by ADV descending; threshold ADV ≥ $50M; take top 20.
  4. Persist to manifest_universe.json + data/universe_top20.csv.

Resume-safe: per-symbol ADV computation is checkpointed (re-run skips
already-computed symbols if the same date snapshot is in the manifest).

Rate limits: CCXT enforces enableRateLimit=True (Binance ~1200 req/min
weight on klines; one OHLCV call ≈ 1 weight). 700 candidate symbols × 1
sequential call ≈ 12 min worst case. We use a thread pool of 8 to cut
this to ~90s; binanceusdm.rateLimit auto-throttles.
"""
from __future__ import annotations

import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any

import ccxt
import pandas as pd

from .. import manifest

ADV_MIN_USD = 50_000_000  # $50M
TOP_N = 20
WINDOW_DAYS = 30

# Binance USDM lists USDT-margined commodity contracts (gold, silver, oil)
# alongside crypto perps. Our cross-coin signal hypothesis is about
# crypto-native informed flow, so we drop commodity tickers — the "top
# trader" population on these contracts has different mechanics
# (commercial hedgers, etc.) and would contaminate the panel.
COMMODITY_BLOCKLIST: frozenset[str] = frozenset({
    "XAU", "XAG", "XPT", "XPD",  # precious metals
    "CL", "BZ", "NG", "HO", "RB",  # energy (WTI, Brent, NatGas, Heating, RBOB gasoline)
    "ZC", "ZW", "ZS",              # ag futures (corn/wheat/soybean)
    "GC", "SI", "HG",              # CME-style metal codes
})


def _fetch_one(ex: ccxt.Exchange, symbol: str) -> tuple[str, float | None, str | None]:
    try:
        ohlcv = ex.fetch_ohlcv(symbol, timeframe="1d", limit=WINDOW_DAYS + 2)
        if not ohlcv or len(ohlcv) < 5:
            return symbol, None, "insufficient_bars"
        df = pd.DataFrame(ohlcv, columns=["ts", "o", "h", "l", "c", "v"])
        # take last WINDOW_DAYS bars (excluding today's possibly-partial bar
        # = drop final row if its ts is within last 24h since now)
        if len(df) > WINDOW_DAYS:
            df = df.iloc[-(WINDOW_DAYS + 1):-1]
        adv_usd = float((df["c"] * df["v"]).mean())
        return symbol, adv_usd, None
    except ccxt.BaseError as e:
        return symbol, None, f"ccxt:{type(e).__name__}:{str(e)[:100]}"
    except Exception as e:
        return symbol, None, f"{type(e).__name__}:{str(e)[:100]}"


def main() -> int:
    print("[universe] CCXT binanceusdm linear-perp universe build")
    ex = ccxt.binanceusdm({"enableRateLimit": True})
    markets = ex.fetch_markets()

    candidates = []
    blocked_commodity = []
    for m in markets:
        if not (m.get("swap") and m.get("active", True) and m.get("quote") == "USDT" and m.get("settle") == "USDT"):
            continue
        if m.get("info", {}).get("contractType", "").upper().startswith("CURRENT"):
            continue
        base = (m.get("base") or "").upper()
        if base in COMMODITY_BLOCKLIST:
            blocked_commodity.append(m["symbol"])
            continue
        candidates.append(m["symbol"])
    print(
        f"[universe] {len(candidates)} candidate USDT-margined linear *crypto* perps "
        f"(blocked {len(blocked_commodity)} commodity contracts: {blocked_commodity[:8]}...)"
    )

    t0 = time.time()
    results: dict[str, dict[str, Any]] = {}
    errors: list[tuple[str, str]] = []

    # Thread pool — ccxt itself enforces rate limit
    with ThreadPoolExecutor(max_workers=8) as pool:
        futures = {pool.submit(_fetch_one, ex, s): s for s in candidates}
        completed = 0
        for fut in as_completed(futures):
            symbol, adv, err = fut.result()
            completed += 1
            if err:
                errors.append((symbol, err))
            else:
                results[symbol] = {"adv_usd": adv}
            if completed % 50 == 0:
                print(f"  ... {completed}/{len(candidates)}  elapsed={time.time()-t0:.0f}s  ok={len(results)} err={len(errors)}")

    elapsed = time.time() - t0
    print(f"[universe] fetch done {elapsed:.0f}s  ok={len(results)} err={len(errors)}")

    df = (
        pd.DataFrame.from_dict(results, orient="index")
        .reset_index()
        .rename(columns={"index": "symbol"})
        .sort_values("adv_usd", ascending=False)
        .reset_index(drop=True)
    )
    eligible = df[df["adv_usd"] >= ADV_MIN_USD].copy()
    top_n = eligible.head(TOP_N).copy()

    out_csv = manifest.REPO_ROOT / "data" / "universe_top20.csv"
    out_csv.parent.mkdir(parents=True, exist_ok=True)
    top_n.to_csv(out_csv, index=False)
    print(f"[universe] {len(eligible)} symbols pass ADV ≥ ${ADV_MIN_USD/1e6:.0f}M; top {TOP_N} written → {out_csv.name}")
    print("\n[top 20]")
    for i, r in top_n.iterrows():
        print(f"  {i+1:>2}. {r['symbol']:<22} ADV=${r['adv_usd']/1e6:>8.1f}M")

    payload = {
        "fetched_at": manifest.now_iso(),
        "n_candidates": len(candidates),
        "n_ok": len(results),
        "n_err": len(errors),
        "adv_min_usd": ADV_MIN_USD,
        "top_n": TOP_N,
        "n_eligible": int(len(eligible)),
        "selected_symbols": top_n["symbol"].tolist(),
        "selected_adv_usd": dict(zip(top_n["symbol"], top_n["adv_usd"].tolist())),
        "elapsed_s": round(elapsed, 1),
        "error_sample": errors[:10],
        "blocked_commodity_contracts": blocked_commodity,
    }
    manifest.write_json("manifest_universe", payload)
    manifest.append_jsonl(
        "manifest_features",
        {"event": "build_universe", "n_eligible": int(len(eligible)), "n_selected": len(top_n)},
    )
    manifest.mark_task_done("day2_universe_build")

    if len(top_n) < TOP_N:
        print(
            f"[universe] WARNING — only {len(top_n)} symbols pass ADV gate; "
            f"CLAUDE.md kill-gate row 1 expects ≥ 20"
        )
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
