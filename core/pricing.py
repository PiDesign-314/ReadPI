"""Token pricing used to estimate the cost of a translation run.

The built-in table is only a fallback.  ``pricing_sync`` periodically downloads
official prices (DeepSeek docs, OpenRouter's public models API, and the
models.dev catalog for the remaining USD-billed providers) and installs them
with :func:`set_auto`.  The UI defaults to those synced prices; users can still
switch to a manual override for private gateways or unlisted models.
"""

from __future__ import annotations

import threading

CURRENCY_SYMBOLS = {"CNY": "¥", "USD": "$"}

# model prefix -> (input, output, cached_input, currency)
PRICES: dict[str, tuple[float, float, float, str]] = {
    # 智谱 GLM（元 / 百万 tokens）
    "glm-4-flash": (0.0, 0.0, 0.0, "CNY"),
    "glm-4.5-flash": (0.0, 0.0, 0.0, "CNY"),
    "glm-4-air": (0.5, 0.5, 0.5, "CNY"),
    "glm-4-plus": (5.0, 5.0, 5.0, "CNY"),
    "glm-4.6": (4.0, 16.0, 4.0, "CNY"),
    # DeepSeek（元 / 百万 tokens；按中文官网高峰价，空闲时段约为一半）
    "deepseek-flash": (2.0, 8.0, 0.04, "CNY"),
    "deepseek-v4-pro": (9.0, 27.0, 0.30, "CNY"),
    # 旧模型名（deepseek-chat / deepseek-reasoner）仅用于兼容历史配置。
    "deepseek-chat": (2.0, 8.0, 0.5, "CNY"),
    "deepseek-reasoner": (4.0, 16.0, 1.0, "CNY"),
    # 阿里云百炼 Qwen（元 / 百万 tokens）
    "qwen-flash": (0.3, 0.6, 0.3, "CNY"),
    "qwen-plus": (0.8, 2.0, 0.8, "CNY"),
    "qwen-max": (2.4, 9.6, 2.4, "CNY"),
    "qwen3-max": (6.0, 24.0, 6.0, "CNY"),
    # Moonshot（元 / 百万 tokens）
    "moonshot-v1-8k": (12.0, 12.0, 12.0, "CNY"),
    "moonshot-v1-32k": (24.0, 24.0, 24.0, "CNY"),
    "kimi-k2-turbo-preview": (4.0, 16.0, 4.0, "CNY"),
    # OpenAI（美元 / 百万 tokens）
    "gpt-4o-mini": (0.15, 0.60, 0.075, "USD"),
    "gpt-4.1-mini": (0.40, 1.60, 0.10, "USD"),
    "gpt-4.1": (2.00, 8.00, 0.50, "USD"),
    "gpt-4o": (2.50, 10.00, 1.25, "USD"),
    # OpenRouter
    "openai/gpt-4o-mini": (0.15, 0.60, 0.075, "USD"),
    "openai/gpt-4o": (2.50, 10.00, 1.25, "USD"),
    "anthropic/claude-sonnet-4": (3.00, 15.00, 0.30, "USD"),
    "google/gemini-2.5-flash": (0.30, 2.50, 0.075, "USD"),
}

PROVIDER_CURRENCY = {
    "zhipu": "CNY",
    "deepseek": "CNY",
    "qwen": "CNY",
    "moonshot": "CNY",
    "openai": "USD",
    "openrouter": "USD",
    "gemini": "USD",
    "custom": "USD",
}

FREE_PROVIDERS = {"google_free", "openrouter_free", "ollama"}

SOURCE_LABELS = {
    "official": "官网同步",
    "catalog": "官方目录",
    "free": "免费",
    "table": "内置参考价",
    "override": "手动单价",
    "unknown": "未知",
}

# provider -> model -> record installed by core.pricing_sync.
_AUTO: dict[str, dict[str, dict]] = {}
_AUTO_LOCK = threading.RLock()


def set_auto(providers: dict | None) -> None:
    """Replace the synced price table (thread-safe).

    ``providers`` is ``{provider_id: {model_id: record}}``; unknown shapes are
    ignored rather than crashing a translation job.
    """
    clean: dict[str, dict[str, dict]] = {}
    if isinstance(providers, dict):
        for provider, models in providers.items():
            if not isinstance(models, dict):
                continue
            bucket: dict[str, dict] = {}
            for model, record in models.items():
                if isinstance(record, dict) and record.get("input") is not None:
                    bucket[str(model).strip().lower()] = dict(record)
            if bucket:
                clean[str(provider)] = bucket
    with _AUTO_LOCK:
        _AUTO.clear()
        _AUTO.update(clean)


def auto_snapshot() -> dict:
    with _AUTO_LOCK:
        return {p: {m: dict(r) for m, r in models.items()} for p, models in _AUTO.items()}


def _auto_match(provider: str, model: str) -> dict | None:
    provider_id = (provider or "").strip()
    name = (model or "").strip().lower()
    if not provider_id or not name:
        return None
    with _AUTO_LOCK:
        models = _AUTO.get(provider_id) or {}
        record = models.get(name)
        if record is None:
            for key in sorted(models, key=len, reverse=True):
                if name.startswith(key):
                    record = models[key]
                    break
        return dict(record) if record else None


def _match(model: str) -> tuple[float, float, float, str] | None:
    name = (model or "").strip().lower()
    if not name:
        return None
    if name in PRICES:
        return PRICES[name]
    for key in sorted(PRICES, key=len, reverse=True):
        if name.startswith(key):
            return PRICES[key]
    return None


def _record_result(
    record: dict,
    prompt: int,
    completion: int,
    cached: int,
) -> dict:
    input_price = float(record["input"])
    output_price = float(record["output"])
    cached_price = float(record.get("cached") if record.get("cached") is not None else input_price)
    currency = record.get("currency") or "CNY"
    billable = max(0, prompt - cached)
    amount = (
        billable / 1_000_000 * input_price
        + cached / 1_000_000 * cached_price
        + completion / 1_000_000 * output_price
    )
    return {
        "known": True,
        "prompt_tokens": prompt,
        "completion_tokens": completion,
        "cached_tokens": cached,
        "input_price": input_price,
        "output_price": output_price,
        "cached_price": cached_price,
        "currency": currency,
        "symbol": CURRENCY_SYMBOLS.get(currency, ""),
        "amount": round(amount, 6),
        "source": record.get("source") or "table",
        "source_label": record.get("source_label")
        or SOURCE_LABELS.get(record.get("source") or "table", ""),
        "source_url": record.get("source_url") or "",
        "updated_at": record.get("updated_at") or "",
        "stale": bool(record.get("stale")),
        "note": record.get("note") or "",
    }


def price_for(provider: str = "", model: str = "") -> dict | None:
    """Best available per-1M-token prices for the settings panel."""
    auto = _auto_match(provider, model)
    if auto:
        return {
            "input": float(auto["input"]),
            "output": float(auto["output"]),
            "cached": float(auto.get("cached") or 0),
            "currency": auto.get("currency") or "USD",
            "symbol": CURRENCY_SYMBOLS.get(auto.get("currency") or "USD", ""),
            "source": auto.get("source") or "official",
            "source_label": auto.get("source_label")
            or SOURCE_LABELS.get(auto.get("source") or "official", ""),
            "source_url": auto.get("source_url") or "",
            "updated_at": auto.get("updated_at") or "",
            "stale": bool(auto.get("stale")),
            "note": auto.get("note") or "",
            "unit": "1M tokens",
        }

    name = (model or "").strip().lower()
    if (provider or "") in FREE_PROVIDERS or name.endswith(":free") or name == "google-translate":
        currency = PROVIDER_CURRENCY.get(provider or "", "CNY")
        return {
            "input": 0.0,
            "output": 0.0,
            "cached": 0.0,
            "currency": currency,
            "symbol": CURRENCY_SYMBOLS.get(currency, ""),
            "source": "free",
            "source_label": SOURCE_LABELS["free"],
            "source_url": "",
            "updated_at": "",
            "stale": False,
            "note": "免费接口",
            "unit": "1M tokens",
        }

    rule = _match(model)
    if rule:
        input_price, output_price, cached_price, currency = rule
        return {
            "input": float(input_price),
            "output": float(output_price),
            "cached": float(cached_price),
            "currency": currency,
            "symbol": CURRENCY_SYMBOLS.get(currency, ""),
            "source": "table",
            "source_label": SOURCE_LABELS["table"],
            "source_url": "",
            "updated_at": "",
            "stale": False,
            "note": "未能连接官网，使用内置参考价",
            "unit": "1M tokens",
        }
    return None


def estimate(
    usage: dict,
    model: str,
    provider: str = "",
    overrides: dict | None = None,
) -> dict:
    """Estimate cost from token usage.

    ``usage`` keys: prompt_tokens, completion_tokens, cached_tokens.
    ``overrides`` keys: input, output, currency (price per 1M tokens).  Passing
    overrides means the user explicitly chose manual pricing; otherwise the
    synced official/catalog price is preferred, then the built-in table.
    """
    prompt = int(usage.get("prompt_tokens") or 0)
    completion = int(usage.get("completion_tokens") or 0)
    cached = min(int(usage.get("cached_tokens") or 0), prompt)

    override = overrides or {}
    input_price = override.get("input")
    output_price = override.get("output")
    currency = override.get("currency") or PROVIDER_CURRENCY.get(provider) or "CNY"

    if input_price not in (None, "") and output_price not in (None, ""):
        return _record_result(
            {
                "input": float(input_price),
                "output": float(output_price),
                "cached": float(override.get("cached") or input_price),
                "currency": currency,
                "source": "override",
                "source_label": SOURCE_LABELS["override"],
                "note": "手动覆盖单价",
            },
            prompt,
            completion,
            cached,
        )

    auto = _auto_match(provider, model)
    if auto:
        return _record_result(auto, prompt, completion, cached)

    name = (model or "").strip().lower()
    if (provider or "") in FREE_PROVIDERS or name.endswith(":free") or name == "google-translate":
        return _record_result(
            {
                "input": 0.0,
                "output": 0.0,
                "cached": 0.0,
                "currency": currency,
                "source": "free",
                "source_label": SOURCE_LABELS["free"],
            },
            prompt,
            completion,
            cached,
        )

    rule = _match(model)
    if not rule:
        return {
            "known": False,
            "prompt_tokens": prompt,
            "completion_tokens": completion,
            "cached_tokens": cached,
            "currency": currency,
            "symbol": CURRENCY_SYMBOLS.get(currency, ""),
            "amount": 0.0,
            "source": "unknown",
            "source_label": SOURCE_LABELS["unknown"],
        }

    input_price, output_price, cached_price, rule_currency = rule
    return _record_result(
        {
            "input": input_price,
            "output": output_price,
            "cached": cached_price,
            "currency": rule_currency,
            "source": "table",
            "source_label": SOURCE_LABELS["table"],
            "note": "内置参考价",
        },
        prompt,
        completion,
        cached,
    )
