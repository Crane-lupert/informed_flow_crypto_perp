"""Day 1 lift: copy 3 parquet caches from a private upstream to data/parquet/.

Lift list (Q3 boundary — research artifact only):
  - ls_top_pos_BTC_USDT_1h_30d.parquet  (Binance Top Trader LS Position Ratio)
  - perp_BTC_USDT_1h_365d.parquet       (BTC perp 1h klines)
  - dominance_365d.parquet              (CoinGecko top-20 reconstructed dominance)

This is a one-time bootstrap script — the resulting parquets are already
committed under data/parquet/ for reproducibility. New users do not need to
run this. Set PRIVATE_LIFT_SRC_ROOT to a directory containing the source
parquets if you want to re-run the lift from a private upstream.

Idempotent: re-running overwrites with the latest source mtime if newer.
"""
from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

from .. import manifest

SRC_ROOT = Path(os.environ.get("PRIVATE_LIFT_SRC_ROOT", "/__not_set__"))

LIFT_NAMES = (
    "ls_top_pos_BTC_USDT_1h_30d",
    "perp_BTC_USDT_1h_365d",
    "dominance_365d",
)


def lift() -> int:
    dst_root = manifest.REPO_ROOT / "data" / "parquet"
    dst_root.mkdir(parents=True, exist_ok=True)

    summary: list[dict] = []
    for name in LIFT_NAMES:
        src = SRC_ROOT / f"{name}.parquet"
        dst = dst_root / f"{name}.parquet"
        if not src.exists():
            print(f"[lift] MISS source {src}")
            summary.append({"name": name, "status": "miss_src", "src": str(src)})
            continue

        copy = True
        if dst.exists():
            sm, dm = src.stat().st_mtime, dst.stat().st_mtime
            if dm >= sm:
                copy = False
        if copy:
            shutil.copy2(src, dst)
            print(f"[lift] copied {src.name} ({src.stat().st_size} B)")
            summary.append(
                {"name": name, "status": "copied", "src_bytes": src.stat().st_size}
            )
        else:
            print(f"[lift] up-to-date {dst.name}")
            summary.append({"name": name, "status": "uptodate"})

    manifest.append_jsonl(
        "manifest_features",
        {"event": "lift_parquet", "lift_list": LIFT_NAMES, "summary": summary},
    )
    manifest.mark_task_done("day1_lift_parquet")

    missed = [s for s in summary if s["status"] == "miss_src"]
    return 1 if missed else 0


if __name__ == "__main__":
    sys.exit(lift())
