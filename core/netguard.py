"""Outbound URL checks for untrusted visitors of the public shared build.

The phone owner may legitimately connect to local model servers over loopback,
LAN or Tailscale. Anonymous visitors of the public mount get
the same setting fields for ordinary cloud providers, but must not be able to
turn an API base URL into a request to a loopback/private service.
"""

from __future__ import annotations

import ipaddress
import socket
from urllib.parse import urlsplit

from flask import has_request_context, request

PUBLIC_HEADER = "X-ReadPI-Public"


def is_public_guest() -> bool:
    """True only on requests tagged by the public Nginx mount.

    The tag is overwritten by nginx, and direct desktop / Tailscale / internal
    BabelDOC requests never carry it, so local model endpoints stay usable for
    the owner and the built-in Google shim.
    """
    return bool(has_request_context() and request.headers.get(PUBLIC_HEADER) == "1")


def assert_provider_url(url: str) -> str:
    """Validate a guest-supplied LLM API base URL; raise ValueError if unsafe."""
    value = str(url or "").strip()
    parsed = urlsplit(value)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise ValueError("API 地址必须是有效的 http(s) 地址")
    if parsed.username or parsed.password:
        raise ValueError("API 地址不能包含用户名或密码")
    host = parsed.hostname.rstrip(".").lower()
    if host in {"localhost", "localhost.localdomain"} or host.endswith(
        (".localhost", ".local", ".internal")
    ):
        raise ValueError("公网共享入口不支持访问本机或内网 API 地址")
    try:
        port = parsed.port or (443 if parsed.scheme == "https" else 80)
    except ValueError as exc:
        raise ValueError("API 地址端口无效") from exc
    try:
        addresses = {
            info[4][0].split("%", 1)[0]
            for info in socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
            if info[0] in {socket.AF_INET, socket.AF_INET6}
        }
    except OSError as exc:
        raise ValueError("API 地址无法解析，请检查域名") from exc
    if not addresses:
        raise ValueError("API 地址没有可用的网络地址")
    for raw in addresses:
        try:
            ip = ipaddress.ip_address(raw)
        except ValueError:
            continue
        # is_global=False covers loopback, RFC1918, CGNAT/Tailscale, link-local,
        # multicast, unspecified and reserved ranges on current Python.
        if not ip.is_global or ip.is_private or ip.is_loopback or ip.is_link_local:
            raise ValueError("公网共享入口不支持访问本机、回环或内网 API 地址")
    return value
