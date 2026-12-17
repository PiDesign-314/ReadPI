"""Offline checks for the automatic pricing table.

The parsers are fed small fixtures shaped like the live pages/API responses;
no network is used here.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from core import pricing, pricing_sync  # noqa: E402

DEEPSEEK_HTML = """
<table>
  <tr><td colspan="3">MODEL</td><td>deepseek-flash<sup>(1)</sup></td><td>deepseek-v4-pro</td></tr>
  <tr><td colspan="3">MODEL VERSION</td><td>DeepSeek-V4.1-Flash-1017</td><td>DeepSeek-V4-Pro-0813</td></tr>
  <tr><td colspan="3">MAX OUTPUT</td><td colspan="2">384K</td></tr>
  <tr><td rowspan="2">PRICING</td><td rowspan="2">1M INPUT TOKENS<br>(CACHE HIT)</td>
      <td>OFF-PEAK</td><td>$0.003</td><td>$0.022</td></tr>
  <tr><td>PEAK</td><td>$0.006</td><td>$0.044</td></tr>
  <tr><td rowspan="2">1M INPUT TOKENS<br>(CACHE MISS)</td>
      <td>OFF-PEAK</td><td>$0.15</td><td>$0.66</td></tr>
  <tr><td>PEAK</td><td>$0.30</td><td>$1.32</td></tr>
  <tr><td rowspan="2">1M OUTPUT TOKENS</td><td>OFF-PEAK</td><td>$0.60</td><td>$1.98</td></tr>
  <tr><td>PEAK</td><td>$1.20</td><td>$3.96</td></tr>
</table>
"""

DEEPSEEK_ZH_HTML = """
<table>
  <tr><td colspan="3">模型</td><td>deepseek-flash</td></tr>
  <tr><td rowspan="2">价格</td><td rowspan="2">百万tokens输入<br>（缓存命中）</td>
      <td>空闲时段</td><td>0.02元</td></tr>
  <tr><td>高峰时段</td><td>0.04元</td></tr>
  <tr><td rowspan="2">百万tokens输入<br>（缓存未命中）</td>
      <td>空闲时段</td><td>1元</td></tr>
  <tr><td>高峰时段</td><td>2元</td></tr>
  <tr><td rowspan="2">百万tokens输出</td><td>空闲时段</td><td>4元</td></tr>
  <tr><td>高峰时段</td><td>8元</td></tr>
</table>
"""

OPENROUTER_JSON = json.dumps(
    {
        "data": [
            {
                "id": "openai/gpt-4o-mini",
                "pricing": {
                    "prompt": "0.00000015",
                    "completion": "0.0000006",
                    "input_cache_read": "0.000000075",
                },
            },
            {"id": "meta/free-model", "pricing": {"prompt": "0", "completion": "0"}},
        ]
    }
)

MODELSDEV_JSON = json.dumps(
    {
        "openai": {
            "name": "OpenAI",
            "doc": "https://platform.openai.com/docs/models",
            "models": {
                "gpt-4.1-mini": {
                    "cost": {"input": 0.4, "output": 1.6, "cache_read": 0.1}
                }
            },
        },
        "google": {
            "name": "Google",
            "doc": "https://ai.google.dev/gemini-api/docs/models",
            "models": {
                "gemini-2.5-flash": {
                    "cost": {"input": 0.3, "output": 2.5, "cache_read": 0.075}
                }
            },
        },
    }
)


def test_deepseek_parser() -> None:
    records = pricing_sync.parse_deepseek(DEEPSEEK_HTML, "2026-01-01T00:00:00Z")
    flash = records["deepseek-flash"]
    assert flash["input"] == 0.30 and flash["output"] == 1.20 and flash["cached"] == 0.006
    assert flash["currency"] == "USD" and flash["source"] == "official"
    assert flash["off_peak"] == {"input": 0.15, "output": 0.60, "cached": 0.003}
    pro = records["deepseek-v4-pro"]
    assert pro["input"] == 1.32 and pro["output"] == 3.96
    assert records["deepseek-v4-flash"]["input"] == 0.30
    print("PASS  DeepSeek official table parser")


def test_deepseek_zh_parser() -> None:
    records = pricing_sync.parse_deepseek(DEEPSEEK_ZH_HTML, "2026-01-01T00:00:00Z")
    flash = records["deepseek-flash"]
    assert flash["input"] == 2.0 and flash["output"] == 8.0 and flash["cached"] == 0.04
    assert flash["currency"] == "CNY"
    assert flash["off_peak"] == {"input": 1.0, "output": 4.0, "cached": 0.02}
    print("PASS  DeepSeek Chinese official table parser")


def test_openrouter_parser() -> None:
    records = pricing_sync.parse_openrouter(OPENROUTER_JSON)
    mini = records["openai/gpt-4o-mini"]
    assert mini["input"] == 0.15 and mini["output"] == 0.60 and mini["cached"] == 0.075
    assert mini["currency"] == "USD"
    assert records["meta/free-model"]["input"] == 0.0
    print("PASS  OpenRouter official API parser")


def test_modelsdev_parser() -> None:
    records = pricing_sync.parse_modelsdev(MODELSDEV_JSON)
    assert records["openai"]["gpt-4.1-mini"]["input"] == 0.4
    assert records["gemini"]["gemini-2.5-flash"]["output"] == 2.5
    assert records["gemini"]["gemini-2.5-flash"]["source"] == "catalog"
    print("PASS  models.dev catalog parser")


def test_auto_estimate() -> None:
    try:
        pricing.set_auto(
            {
                "deepseek": {
                    "deepseek-flash": {
                        "input": 0.30,
                        "output": 1.20,
                        "cached": 0.006,
                        "currency": "USD",
                        "source": "official",
                        "source_label": "DeepSeek 官网",
                        "updated_at": "2026-01-01T00:00:00Z",
                    }
                }
            }
        )
        cost = pricing.estimate(
            {"prompt_tokens": 1_000_000, "completion_tokens": 1_000_000, "cached_tokens": 0},
            "deepseek-flash",
            "deepseek",
            {},
        )
        assert cost["known"] and cost["currency"] == "USD" and cost["source"] == "official"
        assert abs(cost["amount"] - 1.50) < 1e-9, cost

        override = pricing.estimate(
            {"prompt_tokens": 1_000_000, "completion_tokens": 1_000_000, "cached_tokens": 0},
            "deepseek-flash",
            "deepseek",
            {"input": 1, "output": 2, "currency": "CNY"},
        )
        assert override["source"] == "override" and abs(override["amount"] - 3.0) < 1e-9
    finally:
        pricing.set_auto({})
    print("PASS  auto price preferred, manual override still works")


def main() -> None:
    test_deepseek_parser()
    test_deepseek_zh_parser()
    test_openrouter_parser()
    test_modelsdev_parser()
    test_auto_estimate()
    print("ALL PRICING TESTS OK")


if __name__ == "__main__":
    main()
