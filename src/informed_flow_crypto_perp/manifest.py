"""Manifest registry — 16 manifest files per CLAUDE.md §4 Resumability.

Each manifest is either:
- json (single-document state, e.g. manifest_global.json)
- jsonl (append-only event log, e.g. manifest_first_fetch.jsonl)

All writes go through atomic_io with FileLock; manifests are bounded
under data/ so .gitignore patterns ignore them.
"""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from . import atomic_io

REPO_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = REPO_ROOT / "data"
MANIFEST_DIR = DATA_DIR  # flat under data/ so .gitignore catches them


JSON_MANIFESTS: tuple[str, ...] = (
    "manifest_global",
    "manifest_btc_base_reproduction",
    "manifest_universe",
    "manifest_cross_coin_independence",
    "manifest_baseline",
    "manifest_sample_power",
    "manifest_cohort_heterogeneity",
    "manifest_absorption",
    "manifest_block_null",
    "manifest_walkforward_4fold",
)

JSONL_MANIFESTS: tuple[str, ...] = (
    "manifest_first_fetch",
    "manifest_ls_ratio_coverage",
    "manifest_features",
    "manifest_classify",
    "manifest_car",
    "manifest_api_health",
)


def _path(name: str, ext: str) -> Path:
    return MANIFEST_DIR / f"{name}.{ext}"


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def write_json(name: str, payload: dict[str, Any]) -> None:
    if name not in JSON_MANIFESTS:
        raise ValueError(f"unknown json manifest {name!r}; add to JSON_MANIFESTS")
    payload = {**payload, "_updated_at": now_iso()}
    atomic_io.atomic_write_json(_path(name, "json"), payload)


def append_jsonl(name: str, event: dict[str, Any]) -> None:
    if name not in JSONL_MANIFESTS:
        raise ValueError(f"unknown jsonl manifest {name!r}; add to JSONL_MANIFESTS")
    event = {"_ts": now_iso(), **event}
    atomic_io.atomic_append_jsonl(_path(name, "jsonl"), event)


def read_json(name: str) -> dict[str, Any] | None:
    if name not in JSON_MANIFESTS:
        raise ValueError(f"unknown json manifest {name!r}")
    return atomic_io.read_json(_path(name, "json"))


def read_jsonl(name: str) -> list[dict[str, Any]]:
    if name not in JSONL_MANIFESTS:
        raise ValueError(f"unknown jsonl manifest {name!r}")
    return atomic_io.read_jsonl(_path(name, "jsonl"))


def initialize_global(phase: str = "phase_0", day: int = 1) -> None:
    """Idempotent — create manifest_global.json on first run."""
    existing = read_json("manifest_global") or {}
    payload = {
        "project": "informed_flow_crypto_perp",
        "version": "0.1.0",
        "phase": phase,
        "day": day,
        "created_at": existing.get("created_at", now_iso()),
        "spend_cap_usd": 20.0,
        "openrouter_client_id": "informed_flow_crypto_perp",
        "data_default": "ccxt_numeric",
        "constraints_relaxed_2026_05_03": True,
        "live_bot_separation": "research_artifact_only",
        "tasks_done": existing.get("tasks_done", []),
    }
    write_json("manifest_global", payload)


def mark_task_done(task: str) -> None:
    g = read_json("manifest_global") or {}
    done = list(g.get("tasks_done", []))
    if task not in done:
        done.append(task)
    g["tasks_done"] = done
    write_json("manifest_global", g)
