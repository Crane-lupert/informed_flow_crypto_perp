"""Atomic JSON / JSONL writer with FileLock.

Used by manifest.py to make manifest writes resume-safe across crashes.
Strategy: write to <path>.tmp, fsync, os.replace -> <path>. Always under
a sibling .lock file via filelock.FileLock.
"""
from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Any

from filelock import FileLock


def _lock_path(path: Path) -> Path:
    return path.with_suffix(path.suffix + ".lock")


def atomic_write_json(path: str | os.PathLike, obj: Any, *, indent: int = 2) -> None:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    lock = FileLock(str(_lock_path(p)))
    with lock:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=p.parent, delete=False, prefix=p.name + ".", suffix=".tmp"
        ) as tmp:
            json.dump(obj, tmp, indent=indent, default=str, ensure_ascii=False)
            tmp.flush()
            os.fsync(tmp.fileno())
            tmp_name = tmp.name
        os.replace(tmp_name, p)


def atomic_append_jsonl(path: str | os.PathLike, obj: Any) -> None:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    lock = FileLock(str(_lock_path(p)))
    line = json.dumps(obj, default=str, ensure_ascii=False) + "\n"
    with lock:
        with open(p, "a", encoding="utf-8") as fh:
            fh.write(line)
            fh.flush()
            os.fsync(fh.fileno())


def read_json(path: str | os.PathLike) -> Any:
    p = Path(path)
    if not p.exists():
        return None
    return json.loads(p.read_text(encoding="utf-8"))


def read_jsonl(path: str | os.PathLike) -> list[Any]:
    p = Path(path)
    if not p.exists():
        return []
    out: list[Any] = []
    for line in p.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line:
            out.append(json.loads(line))
    return out
