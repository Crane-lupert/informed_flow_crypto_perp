"""Day 1 first-fetch dry-run — 5 endpoints (CLAUDE.md §C2).

CRITICAL gate: 1 endpoint federated identity wall -> ABANDONED.
Cloudflare 1020 / cf-mitigated -> retry via curl_cffi (mandatory).

Endpoints:
  1. CCXT Binance USDM perp markets (binanceusdm.fetch_markets)
  2. Binance Top Trader Long/Short Position Ratio (BTCUSDT, 24h sample, public REST)
  3. CoinGecko market cap top-50 (free public)
  4. yfinance BTC-USD daily (1mo)
  5. CCXT websocket health (ccxt.pro.binanceusdm.watchTicker, 1 tick)

Result -> manifest_first_fetch.jsonl (one event per endpoint), and
manifest_api_health.jsonl (status row). Aggregate verdict written to
manifest_global.json.tasks_done.
"""
from __future__ import annotations

import json
import sys
import time
import traceback
from typing import Any

from .. import manifest


def _fetch_ccxt_binance_perp_markets() -> dict[str, Any]:
    import ccxt

    ex = ccxt.binanceusdm({"enableRateLimit": True})
    t0 = time.time()
    markets = ex.fetch_markets()
    perp = [m for m in markets if m.get("swap") and m.get("quote") == "USDT"]
    return {
        "ok": True,
        "elapsed_s": round(time.time() - t0, 3),
        "n_markets": len(markets),
        "n_perp_usdt": len(perp),
        "sample": [m["symbol"] for m in perp[:5]],
    }


def _fetch_binance_top_trader_ls_position_ratio() -> dict[str, Any]:
    """Binance public REST — /futures/data/topLongShortPositionRatio.

    Public endpoint, no auth needed. period=1h, limit=24 -> 24 hourly bars.
    """
    import httpx

    url = "https://fapi.binance.com/futures/data/topLongShortPositionRatio"
    params = {"symbol": "BTCUSDT", "period": "1h", "limit": 24}

    t0 = time.time()
    try:
        with httpx.Client(timeout=20.0, follow_redirects=True) as client:
            r = client.get(url, params=params)
            r.raise_for_status()
            data = r.json()
        return {
            "ok": True,
            "via": "httpx",
            "elapsed_s": round(time.time() - t0, 3),
            "n_rows": len(data),
            "sample": data[:1] if data else None,
        }
    except httpx.HTTPStatusError as e:
        body = e.response.text[:300] if e.response is not None else ""
        if e.response is not None and e.response.status_code in (403, 451, 1020):
            return _retry_curl_cffi(url, params, reason=f"httpx HTTP {e.response.status_code}")
        return {"ok": False, "via": "httpx", "error": f"HTTP {e.response.status_code}", "body": body}
    except Exception as e:
        return _retry_curl_cffi(url, params, reason=f"httpx {type(e).__name__}: {e}")


def _retry_curl_cffi(url: str, params: dict, *, reason: str) -> dict[str, Any]:
    """Cloudflare/edge fallback (CLAUDE.md mandatory)."""
    try:
        from curl_cffi import requests as cc_requests
    except ImportError:
        return {"ok": False, "via": "curl_cffi", "error": "curl_cffi not installed", "reason": reason}

    t0 = time.time()
    try:
        r = cc_requests.get(url, params=params, impersonate="chrome", timeout=20)
        if r.status_code != 200:
            return {
                "ok": False,
                "via": "curl_cffi",
                "status": r.status_code,
                "reason": reason,
                "body": r.text[:300],
            }
        data = r.json()
        return {
            "ok": True,
            "via": "curl_cffi",
            "elapsed_s": round(time.time() - t0, 3),
            "n_rows": len(data) if isinstance(data, list) else None,
            "reason": reason,
        }
    except Exception as e:
        return {"ok": False, "via": "curl_cffi", "error": f"{type(e).__name__}: {e}", "reason": reason}


def _fetch_coingecko_top50() -> dict[str, Any]:
    import httpx

    url = "https://api.coingecko.com/api/v3/coins/markets"
    params = {
        "vs_currency": "usd",
        "order": "market_cap_desc",
        "per_page": 50,
        "page": 1,
        "sparkline": "false",
    }
    t0 = time.time()
    try:
        with httpx.Client(timeout=20.0, follow_redirects=True) as client:
            r = client.get(url, params=params)
            r.raise_for_status()
            data = r.json()
        return {
            "ok": True,
            "via": "httpx",
            "elapsed_s": round(time.time() - t0, 3),
            "n_rows": len(data),
            "sample": [(d["symbol"], d["market_cap"]) for d in data[:5]],
        }
    except httpx.HTTPStatusError as e:
        if e.response is not None and e.response.status_code in (403, 451, 429, 1020):
            return _retry_curl_cffi(url, params, reason=f"httpx HTTP {e.response.status_code}")
        return {"ok": False, "via": "httpx", "error": f"HTTP {e.response.status_code}"}
    except Exception as e:
        return _retry_curl_cffi(url, params, reason=f"httpx {type(e).__name__}: {e}")


def _fetch_yfinance_btc_usd() -> dict[str, Any]:
    import yfinance as yf

    t0 = time.time()
    try:
        df = yf.download("BTC-USD", period="1mo", interval="1d", progress=False, auto_adjust=False)
        if df is None or len(df) == 0:
            return {"ok": False, "via": "yfinance", "error": "empty frame"}
        return {
            "ok": True,
            "via": "yfinance",
            "elapsed_s": round(time.time() - t0, 3),
            "n_rows": int(len(df)),
            "head_date": str(df.index[0].date()),
            "tail_date": str(df.index[-1].date()),
        }
    except Exception as e:
        return {"ok": False, "via": "yfinance", "error": f"{type(e).__name__}: {e}"}


def _fetch_ccxt_websocket_health() -> dict[str, Any]:
    """ccxt.pro websocket — try watchTicker once. ccxt.pro requires async."""
    t0 = time.time()
    try:
        import asyncio

        try:
            import ccxt.pro as ccxtpro
        except ImportError:
            return {
                "ok": False,
                "via": "ccxt.pro",
                "error": "ccxt.pro not available (pip install 'ccxt[pro]') — graceful skip",
                "skip": True,
            }

        async def _one():
            ex = ccxtpro.binanceusdm()
            try:
                ticker = await asyncio.wait_for(ex.watch_ticker("BTC/USDT:USDT"), timeout=15.0)
                return ticker
            finally:
                await ex.close()

        ticker = asyncio.run(_one())
        return {
            "ok": True,
            "via": "ccxt.pro",
            "elapsed_s": round(time.time() - t0, 3),
            "symbol": ticker.get("symbol"),
            "last": ticker.get("last"),
        }
    except Exception as e:
        return {"ok": False, "via": "ccxt.pro", "error": f"{type(e).__name__}: {e}"}


ENDPOINTS: tuple[tuple[str, callable], ...] = (
    ("ccxt_binance_perp_markets", _fetch_ccxt_binance_perp_markets),
    ("binance_top_trader_ls_position_ratio", _fetch_binance_top_trader_ls_position_ratio),
    ("coingecko_top50", _fetch_coingecko_top50),
    ("yfinance_btc_usd_1mo", _fetch_yfinance_btc_usd),
    ("ccxt_pro_websocket_btc_perp", _fetch_ccxt_websocket_health),
)


def _classify_failure(name: str, result: dict[str, Any]) -> str:
    """federated_identity_wall vs cloudflare vs other. Federated -> ABANDONED."""
    if result.get("ok"):
        return "ok"
    if result.get("skip"):
        return "skip"
    body = (result.get("body") or "").lower()
    err = (result.get("error") or "").lower()
    blob = body + " " + err
    if any(k in blob for k in ("forbidden", "401", "403", "unauthorized", "auth", "signin", "login")) and "binance" not in name:
        # Binance public endpoints can return 403 from geofencing, not federated
        return "federated_identity_wall_suspect"
    if "1020" in blob or "cloudflare" in blob or "cf-ray" in blob or "cf-mitigated" in blob:
        return "cloudflare"
    return "other_failure"


def main() -> int:
    print("[first_fetch] Day 1 dry-run starting (5 endpoints)")
    results: list[dict[str, Any]] = []
    federated_block = False

    for name, fn in ENDPOINTS:
        print(f"\n--- {name} ---")
        try:
            r = fn()
        except Exception as e:
            r = {"ok": False, "error": f"uncaught {type(e).__name__}: {e}", "tb": traceback.format_exc()[:600]}

        cls = _classify_failure(name, r)
        event = {"endpoint": name, "result": r, "classification": cls}
        results.append(event)
        manifest.append_jsonl("manifest_first_fetch", event)
        manifest.append_jsonl("manifest_api_health", {"endpoint": name, "ok": bool(r.get("ok")), "classification": cls})
        print(json.dumps(r, default=str)[:400])
        if cls == "federated_identity_wall_suspect":
            federated_block = True

    n_ok = sum(1 for r in results if r["result"].get("ok"))
    n_skip = sum(1 for r in results if r["result"].get("skip"))
    n_fail = len(results) - n_ok - n_skip

    print(f"\n[first_fetch] verdict: {n_ok} ok / {n_skip} skip / {n_fail} fail")

    summary = {
        "n_endpoints": len(results),
        "n_ok": n_ok,
        "n_skip": n_skip,
        "n_fail": n_fail,
        "federated_identity_wall": federated_block,
        "endpoints": [{"name": r["endpoint"], "classification": r["classification"]} for r in results],
    }
    g = manifest.read_json("manifest_global") or {}
    g["day1_first_fetch_summary"] = summary
    manifest.write_json("manifest_global", g)

    if federated_block:
        print("[first_fetch] CRITICAL: federated identity wall detected -> ABANDONED candidate")
        manifest.mark_task_done("day1_first_fetch")
        return 2

    manifest.mark_task_done("day1_first_fetch")
    return 0 if n_fail == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
