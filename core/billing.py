"""Persistent, per-identity translation ledger.

Every terminal translation job is folded into one compact JSON document under
the identity that started it.  The ledger is intentionally about translation
usage only: token counters, the price estimate that accompanied the run, the
files, and the timing.  API keys and request headers are never written here.

The file is small enough to rewrite atomically (a few thousand jobs at most).
All operations are idempotent by job id, so the runner may call ``record_job``
from its completion hook without creating duplicates.
"""

from __future__ import annotations

import json
import os
import tempfile
import threading
import time
from pathlib import Path
from typing import Any

from . import config, pricing

LEDGER_VERSION = 1
MAX_RECORDS = 3000
_LOCK = threading.RLock()

_USAGE_KEYS = (
    "prompt_tokens",
    "completion_tokens",
    "cached_tokens",
    "total_tokens",
    "term_prompt_tokens",
    "term_completion_tokens",
    "term_cached_tokens",
)
_COST_TEXT_KEYS = ("currency", "symbol", "source", "source_label", "source_url", "updated_at", "note")
_COST_NUMBER_KEYS = ("amount", "input_price", "output_price", "cached_price")


def _owner_dir(uid: str | None) -> Path:
    uid = str(uid or config.OWNER_UID)
    if uid == config.OWNER_UID:
        return Path(config.BASE_APP_DIR)
    return Path(config.BASE_APP_DIR) / "users" / uid


def ledger_path(uid: str | None = None) -> Path:
    return _owner_dir(uid) / "billing.json"


def _empty() -> dict[str, Any]:
    return {"version": LEDGER_VERSION, "budget": {}, "records": []}


def _read(uid: str | None = None) -> dict[str, Any]:
    path = ledger_path(uid)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return _empty()
    if not isinstance(data, dict):
        return _empty()
    budgets: dict[str, float] = {}
    raw_budget = data.get("budget")
    if isinstance(raw_budget, dict):
        for currency, amount in raw_budget.items():
            try:
                value = float(amount)
            except (TypeError, ValueError):
                continue
            code = _currency(currency)
            if code and value > 0:
                budgets[code] = round(value, 2)
    records: list[dict[str, Any]] = []
    raw_records = data.get("records")
    if isinstance(raw_records, list):
        seen: set[str] = set()
        for item in raw_records:
            if not isinstance(item, dict):
                continue
            job_id = str(item.get("id") or "")
            if not job_id or job_id in seen:
                continue
            seen.add(job_id)
            records.append(item)
    return {"version": LEDGER_VERSION, "budget": budgets, "records": records}


def _write(data: dict[str, Any], uid: str | None = None) -> None:
    path = ledger_path(uid)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp_name = tempfile.mkstemp(prefix="billing-", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(data, handle, ensure_ascii=False, separators=(",", ":"))
            handle.flush()
            try:
                os.fsync(handle.fileno())
            except OSError:
                pass
        os.replace(temp_name, path)
    finally:
        try:
            os.unlink(temp_name)
        except OSError:
            pass


def _currency(value: Any) -> str:
    code = str(value or "").strip().upper()
    if 2 <= len(code) <= 8 and code.isalnum():
        return code
    return ""


def _int(value: Any) -> int:
    try:
        return max(0, int(value or 0))
    except (TypeError, ValueError):
        return 0


def _number(value: Any) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return 0.0
    return number if number == number and abs(number) != float("inf") else 0.0


def _usage(raw: Any) -> dict[str, int]:
    source = raw if isinstance(raw, dict) else {}
    usage = {key: _int(source.get(key)) for key in _USAGE_KEYS}
    if not usage["total_tokens"]:
        usage["total_tokens"] = usage["prompt_tokens"] + usage["completion_tokens"]
    return usage


def _cost(raw: Any) -> dict[str, Any]:
    source = raw if isinstance(raw, dict) else {}
    known = bool(source.get("known"))
    cost: dict[str, Any] = {
        "known": known,
        "amount": round(max(0.0, _number(source.get("amount"))), 6) if known else 0.0,
        "currency": _currency(source.get("currency")) or "CNY",
        "source": str(source.get("source") or ("unknown" if not known else "table"))[:40],
        "source_label": str(source.get("source_label") or ("未知" if not known else "参考价"))[:80],
        "stale": bool(source.get("stale")),
    }
    for key in _COST_NUMBER_KEYS:
        if key == "amount":
            continue
        if source.get(key) is not None:
            cost[key] = _number(source.get(key))
    for key in _COST_TEXT_KEYS:
        if key == "currency":
            continue
        if key in source and source.get(key) is not None:
            cost[key] = str(source.get(key))[:300]
    return cost


def record_job(job: Any) -> dict[str, Any] | None:
    """Record one terminal job.  Safe to call more than once."""
    status = str(getattr(job, "status", "") or "")
    if status not in {"succeeded", "failed", "cancelled"}:
        return None
    uid = str(getattr(job, "owner_uid", None) or config.OWNER_UID)
    job_id = str(getattr(job, "id", "") or "")
    if not job_id:
        return None
    finished_at = getattr(job, "finished_at", None) or time.time()
    started_at = getattr(job, "started_at", None) or finished_at
    job_config = getattr(job, "config", None)
    if not isinstance(job_config, dict):
        job_config = {}
    files = [Path(str(path)).name for path in (getattr(job, "files", None) or [])]
    try:
        raw_usage = job.total_usage()
    except Exception:
        raw_usage = getattr(job, "usage", None)
    manual_prices = job_config.get("price_mode") == "manual"
    overrides = (
        {
            "input": job_config.get("price_input"),
            "output": job_config.get("price_output"),
            "currency": job_config.get("price_currency"),
        }
        if manual_prices
        else {}
    )
    try:
        raw_cost = pricing.estimate(
            raw_usage if isinstance(raw_usage, dict) else {},
            str(job_config.get("model") or ""),
            str(job_config.get("provider") or ""),
            overrides,
        )
    except Exception:
        raw_cost = getattr(job, "cost", None)
    record = {
        "id": job_id,
        "batch_id": str(getattr(job, "batch_id", "") or ""),
        "created_at": float(started_at),
        "started_at": float(started_at),
        "finished_at": float(finished_at),
        "duration_seconds": round(max(0.0, float(finished_at) - float(started_at)), 3),
        "status": status,
        "files": files[:80],
        "file_count": len(files),
        "provider": str(job_config.get("provider") or ""),
        "model": str(job_config.get("model") or ""),
        "lang_in": str(job_config.get("lang_in") or ""),
        "lang_out": str(job_config.get("lang_out") or ""),
        "dual_mode": str(job_config.get("dual_mode") or ""),
        "page_mode": str(job_config.get("page_mode") or ""),
        "page_range": str(job_config.get("page_range") or ""),
        "usage": _usage(raw_usage),
        "cost": _cost(raw_cost),
        "error": str(getattr(job, "error", "") or "")[:500],
        "result_count": len(getattr(job, "results", None) or []),
        "source": "translation",
    }
    with _LOCK:
        data = _read(uid)
        existing = next((item for item in data["records"] if item.get("id") == job_id), None)
        if existing is not None:
            return existing
        data["records"].append(record)
        if len(data["records"]) > MAX_RECORDS:
            data["records"] = data["records"][-MAX_RECORDS:]
        _write(data, uid)
    return record


def snapshot(uid: str | None = None) -> dict[str, Any]:
    """Return the saved ledger for one identity (never another user's)."""
    with _LOCK:
        data = _read(uid or config.current_uid())
    records = sorted(
        data["records"],
        key=lambda item: (_number(item.get("finished_at")), _number(item.get("started_at"))),
        reverse=True,
    )
    return {
        "records": records,
        "budget": data["budget"],
        "updated_at": time.time(),
        "storage_version": LEDGER_VERSION,
    }


def set_budget(currency: str, amount: Any, uid: str | None = None) -> dict[str, float]:
    code = _currency(currency)
    if not code:
        raise ValueError("请选择有效的币种")
    value = _number(amount)
    if value < 0 or value > 1_000_000_000:
        raise ValueError("预算金额需在 0 到 10 亿之间")
    target_uid = uid if uid is not None else config.current_uid()
    with _LOCK:
        data = _read(target_uid)
        if value > 0:
            data["budget"][code] = round(value, 2)
        else:
            data["budget"].pop(code, None)
        _write(data, target_uid)
        return dict(data["budget"])
