"""Reading position per document, per identity.

The viewer already remembered where you stopped — but in ``localStorage``, which
means each browser had its own idea.  On a shared phone deployment that is the
one piece that does not follow you between machines, so the position lives here
instead: one small JSON file per identity, keyed by document path.

Nothing about the document's content is stored, only "this file, that page, when".
"""

from __future__ import annotations

import hashlib
import json
import threading
import time
from pathlib import Path
from typing import Any

from . import config

#: Old entries are dropped once the map grows past this, so the file cannot
#: grow without bound on a long-lived deployment.
MAX_ENTRIES = 2000

_lock = threading.Lock()


def _file() -> Path:
    return Path(config.APP_DIR) / "progress.json"


def _key(path: str | Path) -> str:
    text = str(Path(str(path)).expanduser())
    return hashlib.sha1(text.encode("utf-8")).hexdigest()[:16]


def _load() -> dict[str, dict[str, Any]]:
    try:
        data = json.loads(_file().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(data, dict):
        return {}
    return {
        str(key): value
        for key, value in data.items()
        if isinstance(value, dict) and isinstance(value.get("page"), (int, float))
    }


def _save(data: dict[str, dict[str, Any]]) -> None:
    target = _file()
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp = target.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(target)
    except OSError:
        pass


def get(path: str | Path) -> dict[str, Any] | None:
    with _lock:
        entry = _load().get(_key(path))
    return dict(entry) if entry else None


def set_position(path: str | Path, page: int, pages: int = 0) -> dict[str, Any]:
    """Remember ``page`` for ``path``; returns the stored entry."""
    try:
        page = max(1, int(page))
    except (TypeError, ValueError):
        page = 1
    try:
        pages = max(0, int(pages or 0))
    except (TypeError, ValueError):
        pages = 0

    with _lock:
        data = _load()
        # ``time.time()`` on Windows can return the same value for two quick
        # calls.  Keep the timestamp strictly increasing so ``recent()`` still
        # puts the latest position first when that happens.
        now = time.time()
        latest = max(
            (float(item.get("updated_at") or 0) for item in data.values()),
            default=0.0,
        )
        if now <= latest:
            now = latest + 0.000001
        entry = {
            "path": str(Path(str(path)).expanduser()),
            "page": page,
            "pages": pages,
            "updated_at": now,
        }
        data[_key(path)] = entry
        if len(data) > MAX_ENTRIES:
            keep = sorted(
                data.items(), key=lambda item: item[1].get("updated_at") or 0, reverse=True
            )[:MAX_ENTRIES]
            data = dict(keep)
        _save(data)
    return entry


def recent(limit: int = 20) -> list[dict[str, Any]]:
    """Most recently read documents first — for a future "继续阅读" list."""
    with _lock:
        data = _load()
    entries = sorted(
        data.values(), key=lambda item: item.get("updated_at") or 0, reverse=True
    )
    return entries[: max(1, int(limit))]


def forget(path: str | Path) -> bool:
    with _lock:
        data = _load()
        key = _key(path)
        if key not in data:
            return False
        data.pop(key)
        _save(data)
    return True
