"""Sequential batch translation queue.

The runner deliberately runs one BabelDOC process at a time on the K60.  A
batch is therefore a queue of one-file jobs: the next paper starts as soon as
the previous job reaches a terminal state.  Keeping each paper in its own job
also isolates failures and gives the UI per-paper progress, token usage and a
retry target without touching BabelDOC's command line.

Queue state lives in memory only.  It is intentionally not written to disk:
the batch request may carry a one-off API key, and a half-finished queue is
meaningless after the server process that owned its child process exits.
"""

from __future__ import annotations

import copy
import threading
import time
import uuid
from pathlib import Path
from typing import Any, Callable

from .pricing import CURRENCY_SYMBOLS

TERMINAL_JOB = {"succeeded", "failed", "cancelled"}
TERMINAL_BATCH = {"succeeded", "partial", "failed", "cancelled"}


class BatchManager:
    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._batches: dict[str, dict[str, Any]] = {}
        self._current_id = ""
        self._last_id = ""
        self._starter: Callable[[dict[str, Any], dict[str, Any], dict[str, Any]], Any] | None = None
        self._canceller: Callable[[str], bool] | None = None

    def attach(
        self,
        starter: Callable[[dict[str, Any], dict[str, Any], dict[str, Any]], Any],
        canceller: Callable[[str], bool],
    ) -> None:
        self._starter = starter
        self._canceller = canceller

    def _new_batch(
        self,
        payload: dict[str, Any],
        files: list[str],
        uid: str,
        host: str,
    ) -> dict[str, Any]:
        now = time.time()
        batch_id = uuid.uuid4().hex[:12]
        items = []
        for index, path in enumerate(files):
            items.append(
                {
                    "index": index,
                    "name": Path(str(path)).name,
                    "path": str(path),
                    "status": "queued",
                    "progress": 0.0,
                    "stage": "等待中",
                    "job_id": "",
                    "error": "",
                    "started_at": None,
                    "finished_at": None,
                    "duration_seconds": 0.0,
                    "usage": {},
                    "cost": {},
                    "result_count": 0,
                    "results": [],
                }
            )
        return {
            "id": batch_id,
            "uid": uid,
            "host": host,
            "payload": payload,
            "status": "queued",
            "created_at": now,
            "started_at": None,
            "finished_at": None,
            "items": items,
            "current_index": -1,
            "current_job_id": "",
            "cancel_requested": False,
            "results": [],
        }

    def create(
        self,
        payload: dict[str, Any],
        files: list[str],
        uid: str,
        host: str = "",
    ) -> dict[str, Any]:
        if not files:
            raise ValueError("请先选择要翻译的 PDF")
        if self._starter is None:
            raise RuntimeError("批量翻译队列尚未就绪")
        with self._lock:
            if self._current_id:
                current = self._batches.get(self._current_id)
                if current and current["status"] in {"queued", "running"}:
                    raise RuntimeError("已有翻译任务在运行，请先等待完成或取消。")
            clean = copy.deepcopy(payload)
            clean.pop("files", None)
            clean.pop("_host", None)
            batch = self._new_batch(clean, [str(path) for path in files], str(uid or "owner"), host)
            self._batches[batch["id"]] = batch
            self._current_id = batch["id"]
            self._last_id = batch["id"]
        thread = threading.Thread(target=self._worker, args=(batch["id"],), daemon=True)
        thread.start()
        return self.snapshot(batch["id"]) or {}

    def get(self, batch_id: str) -> dict[str, Any] | None:
        with self._lock:
            return self._batches.get(str(batch_id))

    def current(self) -> dict[str, Any] | None:
        with self._lock:
            if self._last_id:
                return self._batches.get(self._last_id)
            return None

    def active(self) -> dict[str, Any] | None:
        with self._lock:
            batch = self._batches.get(self._current_id)
            if batch and batch["status"] in {"queued", "running"}:
                return batch
            return None

    def cancel(self, batch_id: str) -> bool:
        job_id = ""
        with self._lock:
            batch = self._batches.get(str(batch_id))
            if not batch:
                return False
            if batch["status"] in TERMINAL_BATCH:
                return False
            batch["cancel_requested"] = True
            job_id = str(batch.get("current_job_id") or "")
            for item in batch["items"]:
                if item["status"] == "queued":
                    item["status"] = "cancelled"
                    item["stage"] = "已取消"
                    item["finished_at"] = item["finished_at"] or time.time()
        if job_id and self._canceller:
            try:
                self._canceller(job_id)
            except Exception:
                pass
        return True

    def _aggregate(self, batch: dict[str, Any]) -> None:
        totals = {
            "prompt_tokens": 0,
            "completion_tokens": 0,
            "cached_tokens": 0,
            "total_tokens": 0,
            "term_prompt_tokens": 0,
            "term_completion_tokens": 0,
        }
        amount = 0.0
        known = False
        currency = ""
        source = ""
        results: list[dict[str, Any]] = []
        for item in batch["items"]:
            usage = item.get("usage") or {}
            for key in totals:
                try:
                    totals[key] += max(0, int(usage.get(key) or 0))
                except (TypeError, ValueError):
                    pass
            cost = item.get("cost") or {}
            if isinstance(cost, dict) and cost.get("known"):
                known = True
                try:
                    amount += float(cost.get("amount") or 0)
                except (TypeError, ValueError):
                    pass
                currency = currency or str(cost.get("currency") or "")
                source = source or str(cost.get("source_label") or "")
            if item.get("status") == "succeeded":
                results.extend(item.get("results") or [])
        batch["results"] = results
        batch["usage"] = totals
        if known:
            currency = currency or "CNY"
            batch["cost"] = {
                "known": True,
                "amount": round(amount, 6),
                "currency": currency,
                "symbol": CURRENCY_SYMBOLS.get(currency, ""),
                "source": "batch",
                "source_label": source or "逐次估算合计",
                "stale": False,
            }
        else:
            currency = currency or "CNY"
            batch["cost"] = {
                "known": False,
                "amount": 0.0,
                "currency": currency,
                "symbol": CURRENCY_SYMBOLS.get(currency, ""),
                "source": "unknown",
                "source_label": "暂无可用价格",
                "stale": False,
            }

    def snapshot(self, batch_id: str) -> dict[str, Any] | None:
        with self._lock:
            batch = self._batches.get(str(batch_id))
            if not batch:
                return None
            items = copy.deepcopy(batch["items"])
            payload = copy.deepcopy(batch["payload"])
            aggregate = copy.deepcopy(batch.get("results") or [])
            usage = copy.deepcopy(batch.get("usage") or {})
            cost = copy.deepcopy(batch.get("cost") or {})
            status = batch["status"]
            created_at = batch["created_at"]
            started_at = batch["started_at"]
            finished_at = batch["finished_at"]
            current_index = batch["current_index"]
            cancel_requested = batch["cancel_requested"]
        total = len(items)
        succeeded = sum(1 for item in items if item["status"] == "succeeded")
        failed = sum(1 for item in items if item["status"] == "failed")
        cancelled = sum(1 for item in items if item["status"] == "cancelled")
        done = succeeded + failed + cancelled
        progress = 0.0
        for item in items:
            if item["status"] in {"succeeded", "failed", "cancelled"}:
                progress += 1.0
            elif item["status"] == "running":
                progress += max(0.0, min(100.0, float(item.get("progress") or 0))) / 100.0
        progress = round(min(100.0, progress / max(1, total) * 100.0), 1) if total else 0.0
        end = finished_at or time.time()
        start = started_at or created_at
        return {
            "id": batch["id"],
            "status": status,
            "created_at": created_at,
            "started_at": started_at,
            "finished_at": finished_at,
            "elapsed_seconds": round(max(0.0, end - start), 1),
            "total": total,
            "done": done,
            "succeeded": succeeded,
            "failed": failed,
            "cancelled": cancelled,
            "progress": progress,
            "current_index": current_index,
            "current_job_id": batch.get("current_job_id") or "",
            "cancel_requested": cancel_requested,
            "items": items,
            "results": aggregate,
            "usage": usage,
            "cost": cost,
            "detail_count": payload.get("_detail_count", 0),
        }

    def _worker(self, batch_id: str) -> None:
        with self._lock:
            batch = self._batches.get(batch_id)
            if not batch:
                return
            batch["status"] = "running"
            batch["started_at"] = time.time()
        assert self._starter is not None
        try:
            for index, item in enumerate(batch["items"]):
                if batch["cancel_requested"]:
                    break
                if item["status"] != "queued":
                    continue
                with self._lock:
                    batch["current_index"] = index
                    item["status"] = "running"
                    item["progress"] = 0.0
                    item["stage"] = "准备启动"
                    item["started_at"] = time.time()
                    batch["current_job_id"] = ""
                try:
                    job = self._starter(batch, item, index)
                except Exception as exc:
                    with self._lock:
                        item["status"] = "failed"
                        item["stage"] = "启动失败"
                        item["error"] = str(exc)[:500]
                        item["finished_at"] = time.time()
                        batch["current_job_id"] = ""
                    continue
                with self._lock:
                    item["job_id"] = str(getattr(job, "id", "") or "")
                    batch["current_job_id"] = item["job_id"]
                if not item["job_id"]:
                    with self._lock:
                        item["status"] = "failed"
                        item["stage"] = "启动失败"
                        item["error"] = "任务没有返回编号"
                        item["finished_at"] = time.time()
                    continue
                while True:
                    state = str(getattr(job, "status", "") or "")
                    try:
                        snap = job.snapshot(getattr(job, "seq", 0))
                    except Exception:
                        snap = {}
                    with self._lock:
                        if batch["cancel_requested"] and state not in TERMINAL_JOB:
                            item["stage"] = "正在取消"
                        else:
                            item["progress"] = float(snap.get("progress") or 0)
                            item["stage"] = str(snap.get("stage") or "")
                        item["usage"] = copy.deepcopy(snap.get("usage") or item.get("usage") or {})
                        item["cost"] = copy.deepcopy(snap.get("cost") or item.get("cost") or {})
                        # Keep the batch-level usage/cost live for the UI while
                        # the current paper is still translating.
                        self._aggregate(batch)
                    if state in TERMINAL_JOB:
                        break
                    time.sleep(0.3)
                with self._lock:
                    item["status"] = state
                    item["progress"] = 100.0 if state == "succeeded" else float(snap.get("progress") or 0)
                    item["stage"] = str(snap.get("stage") or ("完成" if state == "succeeded" else state))
                    item["error"] = str(snap.get("error") or "")[:500]
                    item["results"] = copy.deepcopy(snap.get("results") or [])
                    item["result_count"] = len(item["results"])
                    item["finished_at"] = snap.get("finished_at") or time.time()
                    started = item.get("started_at") or batch["started_at"] or time.time()
                    item["duration_seconds"] = round(max(0.0, time.time() - started), 1)
                    item["usage"] = copy.deepcopy(snap.get("usage") or item.get("usage") or {})
                    item["cost"] = copy.deepcopy(snap.get("cost") or item.get("cost") or {})
            with self._lock:
                if batch["cancel_requested"]:
                    for item in batch["items"]:
                        if item["status"] == "queued":
                            item["status"] = "cancelled"
                            item["stage"] = "已取消"
                            item["finished_at"] = item["finished_at"] or time.time()
                self._aggregate(batch)
                statuses = [item["status"] for item in batch["items"]]
                if batch["cancel_requested"] or any(status == "cancelled" for status in statuses):
                    batch["status"] = "cancelled"
                elif statuses and all(status == "succeeded" for status in statuses):
                    batch["status"] = "succeeded"
                elif any(status == "succeeded" for status in statuses):
                    batch["status"] = "partial"
                else:
                    batch["status"] = "failed"
                batch["finished_at"] = time.time()
                batch["current_job_id"] = ""
                batch["progress"] = 100.0
                with self._lock:
                    if self._current_id == batch["id"]:
                        self._current_id = ""
                    # Do not keep the request template (which may contain a
                    # one-off key) after the queue has finished.
                    batch["payload"] = {}
        except Exception as exc:  # keep the queue inspectable even on an internal bug
            with self._lock:
                batch["status"] = "failed"
                batch["finished_at"] = time.time()
                batch["current_job_id"] = ""
                batch["payload"] = {}
                for item in batch["items"]:
                    if item["status"] in {"queued", "running"}:
                        item["status"] = "failed"
                        item["stage"] = "队列异常"
                        item["error"] = str(exc)[:500]
                        item["finished_at"] = item["finished_at"] or time.time()
                self._aggregate(batch)
                if self._current_id == batch["id"]:
                    self._current_id = ""
