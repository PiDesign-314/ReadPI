"""Persistent settings for BabelDOC Studio.

Secrets (API keys) are encrypted with Windows DPAPI so they can only be
decrypted by the current Windows user.  On non-Windows hosts the value falls
back to base64 with an explicit ``plain:`` marker.
"""

from __future__ import annotations

import base64
import contextvars
import ctypes
import json
import os
import sys
from ctypes import wintypes
from pathlib import Path

APP_NAME = "BabelDOC-Studio"
BASE_APP_DIR = Path(os.environ.get("APPDATA") or Path.home()) / APP_NAME
DEFAULT_OUTPUT = Path.home() / "Documents" / "BabelDOC-Studio"

#: The owner keeps the original single-user folder; everyone else gets a
#: subfolder under ``users/``.
OWNER_UID = "owner"

#: Whoever is asking, as resolved from the browser cookie.  ``None`` keeps the
#: historical single-user behaviour (the desktop app never sets it).
_uid: contextvars.ContextVar[str | None] = contextvars.ContextVar(
    "babeldoc_uid", default=None
)


def set_uid(uid: str | None):
    """Bind the current request to ``uid``; returns the reset token."""
    return _uid.set(uid or None)


def reset_uid(token) -> None:
    try:
        _uid.reset(token)
    except (ValueError, LookupError):
        pass


def current_uid() -> str | None:
    return _uid.get()


def user_root() -> Path:
    """Directory holding this identity's data, or the legacy base folder."""
    uid = _uid.get()
    if not uid or uid == OWNER_UID:
        return BASE_APP_DIR
    return BASE_APP_DIR / "users" / uid


class _RequestPath:
    """A path-like value that resolves on every use.

    ``config.APP_DIR`` used to be a plain ``Path`` frozen at import time.  The
    web build serves several people from one process, so the same name has to
    point at a different folder depending on who is asking.  Staying
    path-like means every existing ``config.APP_DIR / "x"`` keeps working and
    becomes per-user without touching the call sites.
    """

    __slots__ = ("_suffix",)

    def __init__(self, *suffix: str) -> None:
        self._suffix = suffix

    def _root(self) -> Path:
        current = globals().get("APP_DIR")
        if isinstance(current, _RequestPath):
            return user_root()
        return Path(current)

    def _path(self) -> Path:
        root = self._root()
        return root.joinpath(*self._suffix) if self._suffix else root

    # -- path protocol ---------------------------------------------------- #
    def __truediv__(self, other) -> "_RequestPath":
        return _RequestPath(*self._suffix, str(other))

    def __rtruediv__(self, other):
        return Path(other) / self._path()

    def __fspath__(self) -> str:
        return str(self._path())

    def __str__(self) -> str:
        return str(self._path())

    def __repr__(self) -> str:  # pragma: no cover - debugging aid
        return f"_RequestPath({self._path()!s})"

    def __eq__(self, other) -> bool:
        return self._path() == other

    def __hash__(self) -> int:
        return hash(self._path())

    def __getattr__(self, name):
        return getattr(self._path(), name)


APP_DIR = _RequestPath()
SETTINGS_FILE = _RequestPath("settings.json")
GLOSSARY_DIR = _RequestPath("glossaries")
UPLOAD_DIR = _RequestPath("uploads")


def default_output_dir() -> Path:
    """Where translations land when the caller did not pick a folder.

    Each identity gets its own subfolder: a shared one would let everyone see
    everyone else's translated papers through the library page.
    """
    uid = _uid.get()
    if not uid or uid == OWNER_UID:
        return DEFAULT_OUTPUT
    return DEFAULT_OUTPUT / "users" / uid

DEFAULTS: dict = {
    "exe_path": "",
    "active_provider": "zhipu",
    "providers": {},
    "lang_in": "en",
    "lang_out": "zh",
    "page_mode": "all",
    "page_range": "",
    "dual_mode": "side",
    "glossary_ids": [],
    "auto_glossary": True,
    "save_glossary": True,
    "skip_references": True,
    "reference_page": "",
    "output_dir": str(DEFAULT_OUTPUT),
    "watermark": "no_watermark",
    "open_when_done": True,
    "qps": 4,
    # Worker threads for BabelDOC's batch requests.  Wall-clock time scales with
    # this, not with ``qps`` (which only spaces request starts): a batch is one
    # round trip, so 8 in flight instead of 4 roughly halves the wait.
    "pool_workers": 8,
    # "auto" keeps the model's own default.  "off" asks providers that document
    # a thinking switch to skip hidden reasoning; measured on one 2-paragraph
    # batch it cut completion tokens from 338 to 89 with the same translation,
    # which is the cheapest large win on both latency and cost.
    "thinking_mode": "off",
    "custom_prompt": "",
    "price_input": "",
    "price_output": "",
    "price_currency": "",
    # "auto" uses the periodically synced official price table; "manual" is
    # the explicit escape hatch for private gateways and unlisted models.
    "price_mode": "auto",
    "skip_scanned": False,
    "ocr_workaround": False,
    # Long/rich-text-heavy papers sometimes produce large blank translated
    # areas; this passes --disable-rich-text-translate to BabelDOC.
    "compat_first": False,
    "term_model": "",
    "term_model_enabled": False,
    # In-app update check (GitHub Releases); see core/update.py.
    "update_auto_check": True,
    "update_skip_version": "",
    "ai": {
        "provider": "auto",
        "model": "",
        "base_url": "",
        "preset": "moonshot",
        "api_key_enc": "",
    },
}


def defaults() -> dict:
    """``DEFAULTS`` with the identity-aware output folder applied."""
    data = dict(DEFAULTS)
    data["output_dir"] = str(default_output_dir())
    return data


# --------------------------------------------------------------------------- #
# Windows DPAPI helpers
# --------------------------------------------------------------------------- #
class _DataBlob(ctypes.Structure):
    _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_byte))]


def _blob(data: bytes):
    buffer = ctypes.create_string_buffer(data)
    blob = _DataBlob(len(data), ctypes.cast(buffer, ctypes.POINTER(ctypes.c_byte)))
    return blob, buffer


def _dpapi_available() -> bool:
    return sys.platform == "win32"


def protect(secret: str) -> str:
    if not secret:
        return ""
    if not _dpapi_available():
        return "plain:" + base64.b64encode(secret.encode("utf-8")).decode("ascii")
    in_blob, _buf = _blob(secret.encode("utf-8"))
    out_blob = _DataBlob()
    ok = ctypes.windll.crypt32.CryptProtectData(
        ctypes.byref(in_blob), "BabelDOC-Studio", None, None, None, 0,
        ctypes.byref(out_blob),
    )
    if not ok:
        raise ctypes.WinError()
    try:
        encrypted = ctypes.string_at(out_blob.pbData, out_blob.cbData)
        return "dpapi:" + base64.b64encode(encrypted).decode("ascii")
    finally:
        ctypes.windll.kernel32.LocalFree(out_blob.pbData)


def unprotect(token: str) -> str:
    if not token:
        return ""
    try:
        if token.startswith("plain:"):
            return base64.b64decode(token[6:]).decode("utf-8")
        if token.startswith("dpapi:"):
            if not _dpapi_available():
                return ""
            raw = base64.b64decode(token[6:])
            in_blob, _buf = _blob(raw)
            out_blob = _DataBlob()
            ok = ctypes.windll.crypt32.CryptUnprotectData(
                ctypes.byref(in_blob), None, None, None, None, 0,
                ctypes.byref(out_blob),
            )
            if not ok:
                return ""
            try:
                return ctypes.string_at(out_blob.pbData, out_blob.cbData).decode("utf-8")
            finally:
                ctypes.windll.kernel32.LocalFree(out_blob.pbData)
    except Exception:
        return ""
    return ""


# --------------------------------------------------------------------------- #
# Settings store
# --------------------------------------------------------------------------- #
def _merge(defaults: dict, loaded: dict) -> dict:
    merged = dict(defaults)
    for key, value in loaded.items():
        if key == "providers" and isinstance(value, dict):
            merged["providers"] = {**value}
        elif key == "ai" and isinstance(value, dict):
            # New AI fields must appear even when an old settings file only
            # knows some of them.
            merged["ai"] = {**(defaults.get("ai") or {}), **value}
        else:
            merged[key] = value
    return merged


def load_raw() -> dict:
    try:
        data = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            return _merge(defaults(), data)
    except (OSError, ValueError):
        pass
    return defaults()


def save_raw(settings: dict) -> None:
    APP_DIR.mkdir(parents=True, exist_ok=True)
    SETTINGS_FILE.write_text(
        json.dumps(settings, ensure_ascii=False, indent=2), encoding="utf-8"
    )


def _mask(secret: str) -> str:
    """Enough for a human to recognise a key, not enough to use it."""
    if not secret:
        return ""
    if len(secret) <= 8:
        return "*" * len(secret)
    return f"{secret[:4]}…{secret[-4:]}"


def public_settings() -> dict:
    """Settings safe to hand to a browser.

    API keys are never included: the page only learns whether one is stored and
    a masked hint, so opening the settings panel on someone else's screen (or
    over a public tunnel) cannot leak a usable credential.
    """
    settings = load_raw()
    providers = {}
    for pid, data in (settings.get("providers") or {}).items():
        if not isinstance(data, dict):
            continue
        enc = data.get("api_key_enc", "")
        providers[pid] = {
            "base_url": data.get("base_url", ""),
            "model": data.get("model", ""),
            "api_key_set": bool(enc),
            "api_key_hint": _mask(unprotect(enc)),
            "remember": bool(data.get("remember", False)),
        }
    settings["providers"] = providers
    original_ai = settings.get("ai") or {}
    if isinstance(original_ai, dict):
        public_ai = {
            key: value for key, value in original_ai.items() if key != "api_key_enc"
        }
        public_ai["api_key_set"] = bool(original_ai.get("api_key_enc"))
        settings["ai"] = public_ai
    settings.pop("_raw", None)
    return settings


def provider_api_key(provider_id: str) -> str:
    """Decrypted key for one provider — server side only.

    The browser never receives this; a request that leaves ``api_key`` out is
    treated as "use the stored one".
    """
    data = (load_raw().get("providers") or {}).get(provider_id) or {}
    if not isinstance(data, dict):
        return ""
    return unprotect(str(data.get("api_key_enc") or ""))


def save_public(payload: dict) -> dict:
    """Persist settings coming from the UI, encrypting API keys again."""
    settings = load_raw()
    existing_providers = settings.get("providers") or {}
    providers = {}
    for pid, data in (payload.get("providers") or {}).items():
        if not isinstance(data, dict):
            continue
        remember = bool(data.get("remember"))
        previous = existing_providers.get(pid)
        previous_enc = (
            str(previous.get("api_key_enc") or "") if isinstance(previous, dict) else ""
        )
        raw_key = data.get("api_key")
        if isinstance(raw_key, str) and raw_key.strip():
            enc = protect(raw_key.strip()) if remember else ""
        elif "api_key" in data and raw_key is None:
            enc = ""  # explicit "forget the saved key"
        else:
            # The page never receives the key any more, so "no field" means
            # "leave the stored one alone" rather than "clear it".
            enc = previous_enc if remember else ""
        providers[pid] = {
            "base_url": (data.get("base_url") or "").strip(),
            "model": (data.get("model") or "").strip(),
            "remember": remember,
            "api_key_enc": enc,
            "_plain": unprotect(enc),
        }
    stored = {}
    for key, value in payload.items():
        if key == "providers":
            continue
        if key == "ai" and isinstance(value, dict):
            ai = dict(settings.get("ai") or {})
            for field in ("provider", "model", "base_url", "preset"):
                if field in value and value[field] is not None:
                    ai[field] = str(value[field]).strip()
            if "api_key_enc" in value:
                ai["api_key_enc"] = str(value.get("api_key_enc") or "")
            raw_key = value.get("api_key", "")
            if "api_key" in value and raw_key is None:
                ai["api_key_enc"] = ""
            elif isinstance(raw_key, str) and raw_key.strip():
                ai["api_key_enc"] = protect(raw_key.strip())
            ai.pop("api_key", None)
            stored[key] = ai
        else:
            stored[key] = value
    stored["providers"] = {
        pid: {k: v for k, v in data.items() if k != "_plain"}
        for pid, data in providers.items()
    }
    for key, value in defaults().items():
        if key == "ai":
            stored["ai"] = {
                **DEFAULTS["ai"],
                **(stored.get("ai") or settings.get("ai") or {}),
            }
        else:
            stored.setdefault(key, value)
    save_raw(stored)

    result = dict(stored)
    result["providers"] = {
        pid: {
            "base_url": data["base_url"],
            "model": data["model"],
            "remember": data["remember"],
            "api_key_set": bool(data["api_key_enc"]),
            "api_key_hint": _mask(data["_plain"]),
        }
        for pid, data in providers.items()
    }
    if isinstance(result.get("ai"), dict):
        result["ai"] = {
            key: value for key, value in result["ai"].items() if key != "api_key_enc"
        }
        result["ai"]["api_key_set"] = bool(stored["ai"].get("api_key_enc"))
    return result


# --------------------------------------------------------------------------- #
# AI reader settings
# --------------------------------------------------------------------------- #
_AI_FIELDS = ("provider", "model", "base_url", "preset")


def public_ai_settings() -> dict:
    """AI settings safe for the UI: never returns the plain API key."""
    ai = load_raw().get("ai") or {}
    return {
        "provider": str(ai.get("provider") or "auto"),
        "model": str(ai.get("model") or ""),
        "base_url": str(ai.get("base_url") or ""),
        "preset": str(ai.get("preset") or "moonshot"),
        "api_key_set": bool(ai.get("api_key_enc")),
    }


def ai_api_key() -> str:
    """Decrypted API key for the AI reader (empty when none is saved)."""
    ai = load_raw().get("ai") or {}
    return unprotect(str(ai.get("api_key_enc") or ""))


def save_ai_settings(payload: dict) -> dict:
    """Persist ``settings["ai"]`` from the AI panel.

    ``api_key`` semantics: a non-empty string replaces the saved key, an empty
    string keeps it, and ``null`` clears it.  The GET/POST response only says
    whether a key is stored.
    """
    payload = payload if isinstance(payload, dict) else {}
    settings = load_raw()
    ai = dict(settings.get("ai") or {})
    for field in _AI_FIELDS:
        if field in payload and payload[field] is not None:
            ai[field] = str(payload[field]).strip()
    if "api_key" in payload:
        raw_key = payload.get("api_key")
        if raw_key is None:
            ai["api_key_enc"] = ""
        elif isinstance(raw_key, str) and raw_key.strip():
            ai["api_key_enc"] = protect(raw_key.strip())
        # empty string -> "do not change the saved key"
    ai.pop("api_key", None)
    settings["ai"] = {**DEFAULTS["ai"], **ai}
    save_raw(settings)
    return public_ai_settings()


def ensure_dirs() -> None:
    for path in (APP_DIR, GLOSSARY_DIR, UPLOAD_DIR, default_output_dir()):
        try:
            path.mkdir(parents=True, exist_ok=True)
        except OSError:
            pass
