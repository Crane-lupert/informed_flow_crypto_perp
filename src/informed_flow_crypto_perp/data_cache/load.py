"""Parquet cache reader (lifted minimal from personal_bot_crypto).

Signal modules call ``load(name)`` -> DataFrame with UTC ts index.
"""
from __future__ import annotations

from pathlib import Path

import pandas as pd

REPO_ROOT = Path(__file__).resolve().parents[3]
CACHE_DIR = REPO_ROOT / "data" / "parquet"


def load(name: str) -> pd.DataFrame:
    path = CACHE_DIR / f"{name}.parquet"
    if not path.exists():
        raise FileNotFoundError(
            f"cache miss: {path}. "
            "Run scripts/lift_parquet.py to copy from personal_bot_crypto, "
            "or scripts/build_universe.py for cross-coin caches."
        )
    df = pd.read_parquet(path)
    if "ts" in df.columns and not isinstance(df.index, pd.DatetimeIndex):
        df = df.set_index("ts").sort_index()
    return df


def exists(name: str) -> bool:
    return (CACHE_DIR / f"{name}.parquet").exists()
