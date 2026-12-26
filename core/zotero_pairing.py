"""Pair a Zotero add-on with one ReadPI visitor workspace.

The browser identity is an HttpOnly cookie.  Zotero is a separate application,
so it cannot use that cookie.  A visitor explicitly issues a long-lived,
random connection code in ReadPI and pastes it into the add-on.  The add-on
sends it in ``X-ReadPI-Zotero-Token``; :mod:`app` resolves it to the same uid
before the normal request handler runs.

Codes are bearer credentials for **that guest workspace only**.  Only their
SHA-256 digests are persisted in ``<base>/zotero/plugin-pairings.json``; the
plaintext is returned once by :func:`issue_token`.  Short-lived, single-use
tickets let an authenticated add-on open the correct workspace in the system
browser without putting the long-lived code in a URL or history.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import secrets
import threading
import time
import urllib.parse
from pathlib import Path

from . import config

TOKEN_HEADER = "X-ReadPI-Zotero-Token"
TOKEN_PREFIX = "rpz_"
TICKET_PREFIX = "rpl_"
TOKEN_LIFETIME = 90 * 24 * 3600
LOGIN_LIFETIME = 120
MAX_TOKENS_PER_UID = 5
MAX_TOKENS_TOTAL = 2000
MAX_TICKETS_TOTAL = 256
LAST_SEEN_WRITE_SECONDS = 30

_UID_RE = re.compile(r"^(?:owner|[0-9a-f]{16})$")
_lock = threading.RLock()


class PairingError(Exception):
    """A connection-code operation that can be shown to the user."""

    def __init__(self, message: str, code: str = "pairing_error", status: int = 400):
        super().__init__(message)
        self.message = message
        self.code = code
        self.status = status

    def payload(self) -> dict:
        return {"ok": False, "error": self.message, "code": self.code}


def _now(now: float | None = None) -> float:
    return float(time.time() if now is None else now)


def _store_path() -> Path:
    # Always the service-wide owner base, never config.APP_DIR: resolving a
    # bearer code has to happen before the request's own uid is known.
    return config.BASE_APP_DIR / "zotero" / "plugin-pairings.json"


def _digest(secret: str) -> str:
    return hashlib.sha256(secret.encode("utf-8")).hexdigest()


def _valid_uid(uid: str) -> bool:
    return isinstance(uid, str) and bool(_UID_RE.fullmatch(uid))


def _blank() -> dict:
    return {"version": 1, "tokens": [], "tickets": []}


def _clean(value) -> dict:
    """Keep only well-formed, unexpired records; a corrupt store is empty."""
    now = time.time()
    data = value if isinstance(value, dict) else {}
    tokens = []
    for raw in data.get("tokens") if isinstance(data.get("tokens"), list) else []:
        if not isinstance(raw, dict):
            continue
        digest = str(raw.get("hash") or "")
        uid = str(raw.get("uid") or "")
        try:
            expires = float(raw.get("expires") or 0)
            last_seen = float(raw.get("last_seen") or 0)
        except (TypeError, ValueError):
            continue
        if not re.fullmatch(r"[0-9a-f]{64}", digest) or not _valid_uid(uid) or expires <= now:
            continue
        tokens.append(
            {"hash": digest, "uid": uid, "expires": expires, "last_seen": max(0.0, last_seen)}
        )
    tickets = []
    for raw in data.get("tickets") if isinstance(data.get("tickets"), list) else []:
        if not isinstance(raw, dict):
            continue
        digest = str(raw.get("hash") or "")
        uid = str(raw.get("uid") or "")
        try:
            expires = float(raw.get("expires") or 0)
        except (TypeError, ValueError):
            continue
        if not re.fullmatch(r"[0-9a-f]{64}", digest) or not _valid_uid(uid) or expires <= now:
            continue
        tickets.append({"hash": digest, "uid": uid, "expires": expires})
    return {"version": 1, "tokens": tokens[-MAX_TOKENS_TOTAL:], "tickets": tickets[-MAX_TICKETS_TOTAL:]}


def _load_locked() -> dict:
    try:
        raw = json.loads(_store_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return _blank()
    return _clean(raw)


def _save_locked(data: dict) -> None:
    target = _store_path()
    temporary = target.with_suffix(".json.tmp-" + secrets.token_hex(4))
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(temporary, target)
        try:
            os.chmod(target, 0o600)
        except OSError:
            pass
    except OSError as exc:
        try:
            temporary.unlink()
        except OSError:
            pass
        raise PairingError("无法保存 Zotero 连接信息，请稍后重试", "pairing_store", 500) from exc


def issue_token(uid: str, now: float | None = None) -> dict:
    """Create one connection code for *uid*; old codes remain valid."""
    if not _valid_uid(uid):
        raise PairingError("当前工作区无法生成 Zotero 连接码", "invalid_identity", 400)
    moment = _now(now)
    with _lock:
        data = _clean(_load_locked())
        mine = [entry for entry in data["tokens"] if entry["uid"] == uid]
        if len(mine) >= MAX_TOKENS_PER_UID:
            raise PairingError(
                f"当前工作区已有 {MAX_TOKENS_PER_UID} 个连接码，请先断开旧连接后再生成",
                "too_many_tokens",
                409,
            )
        if len(data["tokens"]) >= MAX_TOKENS_TOTAL:
            raise PairingError("连接码数量已达上限，请稍后再试", "pairing_capacity", 429)
        token = TOKEN_PREFIX + secrets.token_urlsafe(32)
        entry = {
            "hash": _digest(token),
            "uid": uid,
            "created": moment,
            "last_seen": 0.0,
            "expires": moment + TOKEN_LIFETIME,
        }
        data["tokens"].append(entry)
        _save_locked(data)
        return {"token": token, "expires": entry["expires"], "max_tokens": MAX_TOKENS_PER_UID}


def verify_token(token: str | None, now: float | None = None) -> str | None:
    """Return the workspace uid for an active code, updating last-seen."""
    raw = str(token or "").strip()
    if not raw.startswith(TOKEN_PREFIX) or len(raw) > 160:
        return None
    moment = _now(now)
    digest = _digest(raw)
    with _lock:
        data = _clean(_load_locked())
        for entry in data["tokens"]:
            if not hmac_equal(entry["hash"], digest):
                continue
            if moment - entry["last_seen"] >= LAST_SEEN_WRITE_SECONDS:
                entry["last_seen"] = moment
                try:
                    _save_locked(data)
                except PairingError:
                    # A temporary disk problem must not turn an active Zotero
                    # pairing into a random browser identity.
                    pass
            return entry["uid"]
    return None


def hmac_equal(left: str, right: str) -> bool:
    import hmac

    return hmac.compare_digest(left, right)


def info(uid: str, now: float | None = None) -> dict:
    moment = _now(now)
    with _lock:
        data = _clean(_load_locked())
    mine = [entry for entry in data["tokens"] if entry["uid"] == uid and entry["expires"] > moment]
    last_seen = max((entry["last_seen"] for entry in mine), default=0.0)
    return {
        "paired": bool(mine),
        "token_count": len(mine),
        "last_seen": last_seen,
        "connected": last_seen > 0,
    }


def revoke(uid: str) -> int:
    """Invalidate every connection code and pending browser ticket for *uid*."""
    with _lock:
        data = _clean(_load_locked())
        before = len(data["tokens"])
        tickets_before = len(data["tickets"])
        data["tokens"] = [entry for entry in data["tokens"] if entry["uid"] != uid]
        data["tickets"] = [entry for entry in data["tickets"] if entry["uid"] != uid]
        removed = before - len(data["tokens"])
        tickets_removed = tickets_before - len(data["tickets"])
        if removed or tickets_removed:
            _save_locked(data)
        return removed


def valid_next_path(target: str) -> bool:
    """Only same-app-root paths with no encoded traversal are allowed."""
    value = str(target or "")
    parsed = urllib.parse.urlsplit(value)
    if (
        not value.startswith("/")
        or value.startswith("//")
        or parsed.scheme
        or parsed.netloc
        or "\\" in value
        or any(ord(ch) < 0x20 for ch in value)
    ):
        return False
    decoded_path = urllib.parse.unquote(parsed.path)
    if "\\" in decoded_path or any(part == ".." for part in decoded_path.split("/")):
        return False
    return True


def issue_login(uid: str, next_path: str, now: float | None = None) -> str:
    """Mint a one-time browser login path for *uid* under the app root.

    The path is ``/api/zotero/login?...`` (without a public mount prefix).
    The add-on already knows its base URL and prepends it.  The browser receives
    the normal HttpOnly visitor cookie after the ticket is redeemed.
    """
    if not _valid_uid(uid):
        raise PairingError("当前工作区无法打开 ReadPI", "invalid_identity", 400)
    target = str(next_path or "/")
    if not valid_next_path(target):
        raise PairingError("无效的 ReadPI 跳转地址", "invalid_next", 400)
    moment = _now(now)
    ticket = TICKET_PREFIX + secrets.token_urlsafe(24)
    with _lock:
        data = _clean(_load_locked())
        data["tickets"].append(
            {"hash": _digest(ticket), "uid": uid, "expires": moment + LOGIN_LIFETIME}
        )
        data["tickets"] = data["tickets"][-MAX_TICKETS_TOTAL:]
        _save_locked(data)
    query = urllib.parse.urlencode({"ticket": ticket, "next": target})
    return "/api/zotero/login?" + query


def redeem_login(ticket: str | None, now: float | None = None) -> str | None:
    """Consume a one-time browser ticket and return its workspace uid."""
    raw = str(ticket or "").strip()
    if not raw.startswith(TICKET_PREFIX) or len(raw) > 160:
        return None
    moment = _now(now)
    digest = _digest(raw)
    with _lock:
        data = _clean(_load_locked())
        for index, entry in enumerate(data["tickets"]):
            if not hmac_equal(entry["hash"], digest):
                continue
            del data["tickets"][index]
            _save_locked(data)
            return entry["uid"]
    return None
