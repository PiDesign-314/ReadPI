"""Periodic pricing refresh for ReadPI.

Sources, in priority order:

* DeepSeek's official pricing table (the active provider);
* OpenRouter's public models API, which exposes per-token prices;
* models.dev's public catalog for the remaining USD-billed providers.

The first two are parsed directly from the vendor.  models.dev is the fallback
for providers that do not publish a machine-readable price endpoint; each
record keeps the provider's official documentation URL so the UI can link to
the source.  Prices are cached on disk and refreshed twice a day.  A failed
refresh keeps the last good table and never blocks a translation job.
"""

from __future__ import annotations

import gzip
import json
import os
import re
import threading
import time
from datetime import datetime, timezone
from html.parser import HTMLParser
from urllib.request import Request, urlopen

from . import config, pricing

DEEPSEEK_URL = "https://api-docs.deepseek.com/zh-cn/quick_start/pricing/"
OPENROUTER_URL = "https://openrouter.ai/api/v1/models"
MODELSDEV_URL = "https://models.dev/api.json"

REFRESH_SECONDS = 12 * 60 * 60
# Fetching happens in daemon threads.  ``join`` uses this hard deadline so a
# stuck DNS lookup can never leave the UI in a permanent "syncing" state.
REFRESH_TIMEOUT = 12.0
FETCH_TIMEOUT = 8.0
CACHE_FILE = config.BASE_APP_DIR / "pricing-cache.json"

_LOCK = threading.RLock()
_STATE: dict = {
    "loaded": False,
    "refreshing": False,
    "last_attempt_ts": 0.0,
    "last_success_ts": 0.0,
    "sources": {},
}
_PRICES: dict[str, dict[str, dict]] = {}
_THREAD_STARTED = False


def _iso(ts: float | None = None) -> str:
    when = datetime.fromtimestamp(ts or time.time(), tz=timezone.utc)
    return when.replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _clean(text: str) -> str:
    return re.sub(r"\s+", " ", text or "").strip()


def _price_value(text: str) -> float | None:
    value = (
        _clean(text)
        .replace("$", "")
        .replace("¥", "")
        .replace("元", "")
        .replace(",", "")
    )
    if not re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", value):
        return None
    return float(value)


def _per_million(value) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return round(number * 1_000_000, 6)


def _fetch_text(url: str, timeout: float = 20.0) -> str:
    request = Request(
        url,
        headers={
            "User-Agent": "ReadPI pricing sync/1.0 (+https://github.com/PiDesign-314/ReadPI)",
            "Accept": "text/html,application/json;q=0.9,*/*;q=0.8",
            # The catalog is ~7 MB uncompressed; gzip brings it under 1 MB and
            # turns the refresh from tens of seconds into about one.
            "Accept-Encoding": "gzip",
        },
    )
    with urlopen(request, timeout=timeout) as response:
        raw = response.read()
        if response.headers.get("Content-Encoding", "").lower() == "gzip":
            raw = gzip.decompress(raw)
        return raw.decode("utf-8", "replace")


class _TableParser(HTMLParser):
    """Collect HTML tables as ``[[cell, cell], ...]`` strings."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.tables: list[list[list[list[str]]]] = []
        self._table: list[list[list[str]]] | None = None
        self._row: list[list[str]] | None = None
        self._cell: list[str] | None = None

    def handle_starttag(self, tag: str, attrs) -> None:
        tag = tag.lower()
        if tag == "table":
            self._table = []
            self.tables.append(self._table)
        elif tag == "tr" and self._table is not None:
            self._row = []
            self._table.append(self._row)
        elif tag in {"td", "th"} and self._row is not None:
            self._cell = []
            self._row.append(self._cell)
        elif tag == "br" and self._cell is not None:
            self._cell.append(" ")

    def handle_startendtag(self, tag: str, attrs) -> None:
        if tag.lower() == "br" and self._cell is not None:
            self._cell.append(" ")

    def handle_data(self, data: str) -> None:
        if self._cell is not None:
            self._cell.append(data)

    def handle_endtag(self, tag: str) -> None:
        tag = tag.lower()
        if tag in {"td", "th"}:
            self._cell = None
        elif tag == "tr":
            self._row = None
        elif tag == "table":
            self._table = None
            self._row = None
            self._cell = None


def _table_text(table) -> list[list[str]]:
    return [[_clean("".join(cell)) for cell in row] for row in table]


def parse_deepseek(html: str, updated_at: str | None = None) -> dict[str, dict]:
    """Parse the official DeepSeek model/pricing table (peak prices)."""
    parser = _TableParser()
    parser.feed(html or "")
    table = None
    for candidate in parser.tables:
        text = " ".join(" ".join(row) for row in _table_text(candidate)).upper()
        has_pricing = "PRICING" in text or "价格" in text
        has_cache = "CACHE HIT" in text or "缓存命中" in text
        has_output = "OUTPUT" in text or "输出" in text
        if has_pricing and has_cache and has_output:
            table = candidate
            break
    if table is None:
        raise ValueError("DeepSeek pricing table not found")

    rows = _table_text(table)
    models: list[str] = []
    for row in rows:
        if row and (row[0].upper().startswith("MODEL") or row[0].startswith("模型")):
            models = [
                re.sub(r"\s*\(\d+\)$", "", cell).strip()
                for cell in row[1:]
                if cell.strip()
            ]
            break
    if not models:
        raise ValueError("DeepSeek model names not found")

    buckets = {model: {"peak": {}, "off_peak": {}} for model in models}
    last_field = ""
    for row in rows:
        joined = " ".join(row).upper()
        if "CACHE HIT" in joined or "缓存命中" in joined:
            field = "cached"
        elif "CACHE MISS" in joined or "缓存未命中" in joined:
            field = "input"
        elif ("OUTPUT TOKENS" in joined) or ("输出" in joined and "TOKENS" in joined):
            field = "output"
        else:
            # The second row of each price pair only has the period
            # ("OFF-PEAK" / "PEAK") because the label cell uses rowspan.
            field = last_field
        if field not in {"cached", "input", "output"}:
            continue
        last_field = field
        if "OFF-PEAK" in joined or "空闲时段" in joined:
            period = "off_peak"
        elif "PEAK" in joined or "高峰时段" in joined:
            period = "peak"
        else:
            continue

        values: list[float] = []
        for cell in reversed(row):
            value = _price_value(cell)
            if value is None:
                break
            values.append(value)
        values.reverse()
        if len(values) < len(models):
            continue
        for model, value in zip(models, values[-len(models):]):
            buckets[model][period][field] = value

    stamp = updated_at or _iso()
    # The Chinese docs quote CNY (元); the English docs quote USD ($).  The
    # parser is shared, so detect the unit from the page itself.
    currency = "CNY" if ("元" in (html or "") or "¥" in (html or "")) else "USD"
    records: dict[str, dict] = {}
    for model in models:
        peak = buckets[model]["peak"]
        off_peak = buckets[model]["off_peak"]
        if not all(key in peak for key in ("input", "output", "cached")):
            continue
        records[model] = {
            "input": peak["input"],
            "output": peak["output"],
            "cached": peak["cached"],
            "currency": currency,
            "source": "official",
            "source_label": "DeepSeek 官网",
            "source_url": DEEPSEEK_URL,
            "updated_at": stamp,
            "stale": False,
            "note": "按高峰价估算（空闲时段约半价）",
            "off_peak": {
                "input": off_peak.get("input"),
                "output": off_peak.get("output"),
                "cached": off_peak.get("cached"),
            },
        }
    if not records:
        raise ValueError("DeepSeek prices not found")
    # The official page explicitly lists these retired aliases at the Flash
    # price; keeping them mapped avoids a false "unknown model" estimate.
    if "deepseek-flash" in records:
        for alias in ("deepseek-v4-flash", "deepseek-v4-flash-vision-exp"):
            records[alias] = dict(records["deepseek-flash"])
    return records


def parse_openrouter(text: str, updated_at: str | None = None) -> dict[str, dict]:
    """Parse OpenRouter's public ``/api/v1/models`` response."""
    payload = json.loads(text)
    items = payload.get("data") if isinstance(payload, dict) else None
    if not isinstance(items, list):
        raise ValueError("OpenRouter models payload is not a list")

    stamp = updated_at or _iso()
    records: dict[str, dict] = {}
    for item in items:
        if not isinstance(item, dict):
            continue
        model = str(item.get("id") or "").strip()
        prices = item.get("pricing") or {}
        if not model or not isinstance(prices, dict):
            continue
        input_price = _per_million(prices.get("prompt"))
        output_price = _per_million(prices.get("completion"))
        if input_price is None and output_price is None:
            continue
        cached = _per_million(prices.get("input_cache_read"))
        records[model] = {
            "input": input_price if input_price is not None else 0.0,
            "output": output_price if output_price is not None else 0.0,
            "cached": cached if cached is not None else 0.0,
            "currency": "USD",
            "source": "official_api",
            "source_label": "OpenRouter 官方 API",
            "source_url": OPENROUTER_URL,
            "updated_at": stamp,
            "stale": False,
            "note": "按 OpenRouter 公开模型价格",
        }
    return records


def parse_modelsdev(text: str, updated_at: str | None = None) -> dict[str, dict[str, dict]]:
    """Map models.dev prices onto ReadPI providers billed in USD.

    models.dev values are USD per 1M tokens and include the provider's official
    documentation URL.  Chinese-platform providers keep their CNY fallback
    table unless an official CNY parser is added, so we do not silently switch
    their currency here.
    """
    payload = json.loads(text)
    if not isinstance(payload, dict):
        raise ValueError("models.dev payload is not an object")
    mapping = {
        "openai": "openai",
        "google": "gemini",
        "openrouter": "openrouter",
    }
    stamp = updated_at or _iso()
    result: dict[str, dict[str, dict]] = {}
    for catalog_id, provider_id in mapping.items():
        provider = payload.get(catalog_id)
        if not isinstance(provider, dict):
            continue
        doc = str(provider.get("doc") or "")
        provider_name = str(provider.get("name") or catalog_id)
        models = provider.get("models") or {}
        if not isinstance(models, dict):
            continue
        bucket: dict[str, dict] = {}
        for model, item in models.items():
            if not isinstance(item, dict):
                continue
            if item.get("type") in {"embedding", "transcription", "speech"}:
                continue
            cost = item.get("cost") or {}
            if not isinstance(cost, dict):
                continue
            input_price = cost.get("input")
            output_price = cost.get("output")
            if input_price is None and output_price is None:
                continue
            bucket[str(model).strip().lower()] = {
                "input": float(input_price or 0.0),
                "output": float(output_price or 0.0),
                "cached": float(cost.get("cache_read") or 0.0),
                "currency": "USD",
                "source": "catalog",
                "source_label": f"{provider_name} 官方目录",
                "source_url": doc or MODELSDEV_URL,
                "updated_at": stamp,
                "stale": False,
                "note": "官方目录价格；如与账单不同以账单为准",
            }
        if bucket:
            result[provider_id] = bucket
    return result


def _merge(previous: dict[str, dict[str, dict]], incoming: dict[str, dict[str, dict]]) -> dict:
    merged = {
        provider: {model: dict(record) for model, record in models.items()}
        for provider, models in (previous or {}).items()
    }
    for provider, models in (incoming or {}).items():
        bucket = merged.setdefault(provider, {})
        for model, record in models.items():
            current = bucket.get(model)
            # Official parser output wins over the catalog, and the catalog
            # wins over a stale record from an older cache.
            if current is None or record.get("source") in {"official", "official_api"}:
                bucket[model] = dict(record)
            elif current.get("source") in {"catalog", "table"}:
                bucket[model] = dict(record)
    return merged


def _read_cache() -> None:
    global _PRICES
    if _STATE["loaded"]:
        return
    with _LOCK:
        if _STATE["loaded"]:
            return
        _STATE["loaded"] = True
        try:
            raw = json.loads(CACHE_FILE.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return
        if not isinstance(raw, dict):
            return
        prices = raw.get("prices")
        if isinstance(prices, dict):
            _PRICES = _merge({}, {p: m for p, m in prices.items() if isinstance(m, dict)})
            pricing.set_auto(_PRICES)
        sources = raw.get("sources")
        if isinstance(sources, dict):
            _STATE["sources"] = sources
        try:
            _STATE["last_success_ts"] = float(raw.get("last_success_ts") or 0)
        except (TypeError, ValueError):
            _STATE["last_success_ts"] = 0.0


def _write_cache() -> None:
    payload = {
        "schema": 1,
        "updated_at": _iso(_STATE["last_attempt_ts"] or None),
        "last_success_ts": _STATE["last_success_ts"],
        "sources": _STATE["sources"],
        "prices": _PRICES,
    }
    try:
        CACHE_FILE.parent.mkdir(parents=True, exist_ok=True)
        temp = CACHE_FILE.with_name(CACHE_FILE.name + ".tmp")
        temp.write_text(
            json.dumps(payload, ensure_ascii=False, separators=(",", ":")),
            encoding="utf-8",
        )
        os.replace(temp, CACHE_FILE)
    except OSError:
        pass


def _status_locked() -> dict:
    now = time.time()
    last_success = float(_STATE.get("last_success_ts") or 0)
    stale = not last_success or (now - last_success > REFRESH_SECONDS * 2)
    return {
        "refreshing": bool(_STATE.get("refreshing")),
        "last_attempt": _iso(_STATE["last_attempt_ts"]) if _STATE.get("last_attempt_ts") else "",
        "last_success": _iso(last_success) if last_success else "",
        "stale": stale,
        "ttl_seconds": REFRESH_SECONDS,
        "sources": json.loads(json.dumps(_STATE.get("sources") or {})),
    }


def status() -> dict:
    _read_cache()
    with _LOCK:
        return _status_locked()


def describe(provider: str = "", model: str = "") -> dict:
    _read_cache()
    price = pricing.price_for(provider, model)
    with _LOCK:
        state = _status_locked()
    if price and price.get("source") in {"official", "official_api", "catalog"}:
        price["stale"] = bool(price.get("stale") or state["stale"])
    return {
        "ok": price is not None,
        "provider": provider,
        "model": model,
        "price": price,
        "status": state,
    }


def sources_for_provider(provider: str) -> set[str]:
    """Only refresh the source that can answer this provider's prices."""
    provider = (provider or "").strip()
    if provider == "deepseek":
        return {"deepseek"}
    if provider in {"openrouter", "openrouter_free"}:
        return {"openrouter"}
    if provider in {"openai", "gemini"}:
        return {"modelsdev"}
    # Zhipu / Qwen / Moonshot keep the CNY fallback table for now; refreshing
    # the USD catalog would silently change the displayed currency.
    return set()


def refresh(force: bool = False, providers: set[str] | None = None) -> dict:
    """Fetch the requested sources and update the cache.

    ``providers`` is a set of source names (``deepseek`` / ``openrouter`` /
    ``modelsdev``); ``None`` refreshes all sources for the background job.
    Safe to call concurrently.
    """
    global _PRICES
    _read_cache()
    with _LOCK:
        if _STATE["refreshing"]:
            return _status_locked()
        last_success = float(_STATE.get("last_success_ts") or 0)
        if not force and last_success and time.time() - last_success < REFRESH_SECONDS:
            return _status_locked()
        _STATE["refreshing"] = True
        _STATE["last_attempt_ts"] = time.time()
        previous = {p: {m: dict(r) for m, r in models.items()} for p, models in _PRICES.items()}

    all_jobs = {
        "deepseek": (DEEPSEEK_URL, parse_deepseek, 20.0),
        "openrouter": (OPENROUTER_URL, parse_openrouter, 30.0),
        "modelsdev": (MODELSDEV_URL, parse_modelsdev, 35.0),
    }
    wanted = set(all_jobs) if providers is None else set(providers) & set(all_jobs)
    if not wanted:
        with _LOCK:
            _STATE["refreshing"] = False
            return _status_locked()
    jobs = {name: all_jobs[name] for name in wanted}
    results: dict[str, dict] = {}
    errors: dict[str, str] = {}
    result_lock = threading.Lock()

    def fetch_one(name: str, url: str, parser, timeout: float) -> None:
        try:
            text = _fetch_text(url, timeout)
            data = parser(text)
            with result_lock:
                results[name] = data
        except Exception as exc:  # network, JSON or markup change
            with result_lock:
                errors[name] = str(exc)[:240]

    threads = []
    for name, (url, parser, _timeout) in jobs.items():
        thread = threading.Thread(
            target=fetch_one,
            args=(name, url, parser, FETCH_TIMEOUT),
            name=f"readpi-price-{name}",
            daemon=True,
        )
        thread.start()
        threads.append(thread)
    deadline = time.time() + REFRESH_TIMEOUT
    for thread in threads:
        thread.join(max(0.0, deadline - time.time()))
    for name in jobs:
        if name not in results and name not in errors:
            errors[name] = "timeout"

    with _LOCK:
        try:
            incoming: dict[str, dict[str, dict]] = {}
            sources = dict(_STATE.get("sources") or {})
            stamp = _iso()
            for name, (url, _parser, _timeout) in jobs.items():
                data = results.get(name)
                if data is None:
                    sources[name] = {
                        "ok": False,
                        "url": url,
                        "fetched_at": stamp,
                        "error": errors.get(name) or "unknown error",
                    }
                    continue
                if name == "modelsdev":
                    incoming = _merge(incoming, data)
                else:
                    provider = "deepseek" if name == "deepseek" else "openrouter"
                    incoming = _merge(incoming, {provider: data})
                count = sum(
                    len(bucket) for bucket in (data.values() if name == "modelsdev" else [data])
                )
                sources[name] = {
                    "ok": True,
                    "url": url,
                    "fetched_at": stamp,
                    "count": count,
                    "error": "",
                }
            _PRICES = _merge(previous, incoming)
            # A failed source keeps its last good records, but they are marked
            # stale so the settings panel can say "cached" instead of "live".
            failed = {name for name in jobs if not (sources.get(name) or {}).get("ok")}
            for models in _PRICES.values():
                for record in models.values():
                    source = record.get("source")
                    if (
                        ("deepseek" in failed and source == "official")
                        or ("openrouter" in failed and source == "official_api")
                        or ("modelsdev" in failed and source == "catalog")
                    ):
                        record["stale"] = True
            pricing.set_auto(_PRICES)
            if any((sources.get(name) or {}).get("ok") for name in jobs):
                _STATE["last_success_ts"] = time.time()
            _STATE["sources"] = sources
            _write_cache()
        finally:
            _STATE["refreshing"] = False
        return _status_locked()


def _loop() -> None:
    time.sleep(4)
    while True:
        try:
            state = status()
            if not state["last_success"] or time.time() - float(
                _STATE.get("last_success_ts") or 0
            ) >= REFRESH_SECONDS:
                refresh(force=False)
        except Exception:
            pass
        time.sleep(60 * 60)


def start_background() -> None:
    global _THREAD_STARTED
    _read_cache()
    with _LOCK:
        if _THREAD_STARTED:
            return
        _THREAD_STARTED = True
    threading.Thread(target=_loop, name="readpi-pricing-sync", daemon=True).start()
