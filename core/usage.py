"""Per-identity usage counters.

Deliberately poor in detail: an identity, when it was first and last seen, how
many requests it made and how many translations it started.  No IP address, no
user agent, no visited paths, no document names — the workbench only needs
"who is still around and how much did they use", and anything more would turn a
small favour into surveillance.

One file per identity (``users/<uid>/usage.json``), written at most every few
seconds, so a busy page cannot turn this into a disk hammer.
"""

from __future__ import annotations

import json
import threading
import time
from pathlib import Path
from typing import Any

from . import config

FLUSH_INTERVAL = 5.0
#: Daily buckets older than this are dropped, so the file cannot grow forever.
DAY_RETENTION = 60

_lock = threading.Lock()
_state: dict[str, dict[str, Any]] = {}
_dirty: set[str] = set()
_last_flush = 0.0


def _path_for(uid: str) -> Path:
    if uid == config.OWNER_UID:
        return config.BASE_APP_DIR / "usage.json"
    return config.BASE_APP_DIR / "users" / uid / "usage.json"


def _today() -> str:
    return time.strftime("%Y-%m-%d", time.localtime())


def _blank(uid: str) -> dict[str, Any]:
    now = time.time()
    return {
        "uid": uid,
        "first_seen": now,
        "last_seen": now,
        "requests": 0,
        "jobs_started": 0,
        "days": {},
    }


def _load(uid: str) -> dict[str, Any]:
    path = _path_for(uid)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return _blank(uid)
    if not isinstance(data, dict):
        return _blank(uid)
    record = _blank(uid)
    for key in ("first_seen", "last_seen", "requests", "jobs_started"):
        value = data.get(key)
        if isinstance(value, (int, float)):
            record[key] = value
    raw_days = data.get("days")
    if isinstance(raw_days, dict):
        for day, bucket in raw_days.items():
            if not isinstance(bucket, dict):
                continue
            record["days"][str(day)[:10]] = {
                "requests": int(bucket.get("requests") or 0),
                "jobs": int(bucket.get("jobs") or 0),
            }
    return record


def _write(uid: str, record: dict[str, Any]) -> None:
    path = _path_for(uid)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")
    except OSError:
        pass


def flush() -> None:
    """Persist every pending record.  Safe to call from a request."""
    global _last_flush
    with _lock:
        pending = list(_dirty)
        _dirty.clear()
        _last_flush = time.monotonic()
        for uid in pending:
            record = _state.get(uid)
            if record:
                _write(uid, record)


def record(uid: str | None, *, job_started: bool = False) -> None:
    """Account for one request from ``uid``."""
    global _last_flush
    if not uid:
        return
    now = time.time()
    with _lock:
        entry = _state.get(uid)
        if entry is None:
            entry = _load(uid)
            _state[uid] = entry
        entry["last_seen"] = now
        entry["requests"] = int(entry.get("requests") or 0) + 1
        days = entry.setdefault("days", {})
        bucket = days.setdefault(_today(), {"requests": 0, "jobs": 0})
        bucket["requests"] = int(bucket.get("requests") or 0) + 1
        if job_started:
            entry["jobs_started"] = int(entry.get("jobs_started") or 0) + 1
            bucket["jobs"] = int(bucket.get("jobs") or 0) + 1
        if len(days) > DAY_RETENTION:
            for stale in sorted(days)[:-DAY_RETENTION]:
                days.pop(stale, None)
        _dirty.add(uid)
        due = time.monotonic() - _last_flush >= FLUSH_INTERVAL
    if due:
        flush()


def _all_files() -> list[Path]:
    files: list[Path] = []
    owner_file = config.BASE_APP_DIR / "usage.json"
    if owner_file.is_file():
        files.append(owner_file)
    users_dir = config.BASE_APP_DIR / "users"
    try:
        # pathlib 的 * 会匹配以 . 开头的目录（和 glob 模块不同），
        # 退役的身份用 .old-<uid> 藏着，这里必须跳过。
        for path in sorted(users_dir.glob("*/usage.json")):
            if path.parent.name.startswith("."):
                continue
            files.append(path)
    except OSError:
        pass
    return files


def snapshot() -> list[dict[str, Any]]:
    """Every identity that has used the app, most recently active first."""
    flush()
    records: list[dict[str, Any]] = []
    for path in _all_files():
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(data, dict) and data.get("uid"):
            records.append(data)
    records.sort(key=lambda item: -(item.get("last_seen") or 0))
    return records


def forget(uid: str) -> bool:
    """Delete one identity's counters (used by the admin endpoint)."""
    with _lock:
        _state.pop(uid, None)
        _dirty.discard(uid)
    path = _path_for(uid)
    try:
        path.unlink()
        return True
    except OSError:
        return False
