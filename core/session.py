"""Anonymous per-browser identities for the shared web build.

The desktop app has exactly one user, so it never needs an identity.  When the
same build is reachable by other people, every visitor needs their own settings
(above all their own API key) and their own documents.  Rather than inventing
accounts — passwords to store, resets to support, a credential database on a
phone — each browser gets a random id kept in a cookie.  It carries no personal
information and is never derived from an IP address or user agent.

The machine owner is not locked out: visiting ``/?owner=<token>`` once binds
that browser to the original, pre-existing data folder.  The token comes from
``READPI_OWNER_TOKEN`` in the launch script, so only someone who can read the
phone's filesystem can claim it.
"""

from __future__ import annotations

import hmac
import os
import re
import secrets

from .config import OWNER_UID

COOKIE_NAME = "bd_uid"
COOKIE_MAX_AGE = 400 * 24 * 3600

_UID_RE = re.compile(r"^[0-9a-f]{16}$")


def new_uid() -> str:
    """A fresh identity. 16 hex chars, no information content."""
    return secrets.token_hex(8)


def looks_like_uid(value: str | None) -> bool:
    return bool(value) and bool(_UID_RE.match(value))


def owner_token() -> str:
    return (os.environ.get("READPI_OWNER_TOKEN") or "").strip()


def resolve_uid(cookie_value: str | None, owner_value: str | None) -> tuple[str, bool]:
    """Work out who is asking.

    Returns ``(uid, must_set_cookie)``.  ``cookie_value`` is the raw cookie,
    ``owner_value`` the ``owner`` query parameter if present.
    """
    token = owner_token()
    if token and owner_value and hmac.compare_digest(owner_value, token):
        return OWNER_UID, True
    if looks_like_uid(cookie_value):
        return str(cookie_value), False
    return new_uid(), True
