"""Per-identity isolation: each browser gets its own settings and folders.

These tests pin the behaviour the shared web build depends on: two people
hitting the same process must not see each other's API key, translations or
counters, and the machine owner must keep the folder they already had.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core import config, session, usage  # noqa: E402

ALICE = "aaaaaaaaaaaaaaaa"
BOB = "bbbbbbbbbbbbbbbb"


@pytest.fixture()
def store(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "BASE_APP_DIR", tmp_path)
    monkeypatch.setattr(config, "DEFAULT_OUTPUT", tmp_path / "out")
    config.set_uid(None)
    yield tmp_path
    config.set_uid(None)


def _settings_path(store: Path, uid: str) -> Path:
    return store / "users" / uid / "settings.json"


def test_each_identity_gets_its_own_settings(store):
    config.set_uid(ALICE)
    config.save_public(
        {
            "providers": {
                "zhipu": {
                    "base_url": "https://alice.example/v1",
                    "model": "alice-model",
                    "api_key": "alice-key",
                    "remember": True,
                }
            }
        }
    )
    assert _settings_path(store, ALICE).is_file()

    config.set_uid(BOB)
    assert config.load_raw()["providers"] == {}
    assert not _settings_path(store, BOB).exists()


def test_owner_keeps_the_legacy_folder(store):
    config.set_uid(config.OWNER_UID)
    assert config.user_root() == store
    assert config.SETTINGS_FILE == store / "settings.json"


def test_public_settings_never_hand_back_a_usable_key(store):
    config.set_uid(ALICE)
    config.save_public(
        {
            "providers": {
                "zhipu": {
                    "base_url": "https://alice.example/v1",
                    "model": "alice-model",
                    "api_key": "sk-alice-secret-1234",
                    "remember": True,
                }
            }
        }
    )
    public = config.public_settings()
    entry = public["providers"]["zhipu"]
    assert "api_key" not in entry
    assert entry["api_key_set"] is True
    assert "sk-alice-secret-1234" not in json.dumps(public, ensure_ascii=False)
    # ...but the server can still use it
    assert config.provider_api_key("zhipu") == "sk-alice-secret-1234"


def test_saving_again_without_typing_the_key_keeps_it(store):
    config.set_uid(ALICE)
    config.save_public(
        {
            "providers": {
                "zhipu": {
                    "base_url": "https://a/v1",
                    "model": "m1",
                    "api_key": "keep-me",
                    "remember": True,
                }
            }
        }
    )
    config.save_public(
        {"providers": {"zhipu": {"base_url": "https://b/v1", "model": "m2", "remember": True}}}
    )
    assert config.provider_api_key("zhipu") == "keep-me"
    assert config.load_raw()["providers"]["zhipu"]["model"] == "m2"


def test_output_folder_is_per_identity(store):
    config.set_uid(BOB)
    assert config.default_output_dir() == store / "out" / "users" / BOB
    config.set_uid(config.OWNER_UID)
    assert config.default_output_dir() == store / "out"


def test_usage_records_counts_only(store):
    config.set_uid(ALICE)
    usage.record(ALICE)
    usage.record(ALICE, job_started=True)
    usage.flush()
    data = json.loads((store / "users" / ALICE / "usage.json").read_text(encoding="utf-8"))
    assert data["requests"] == 2
    assert data["jobs_started"] == 1
    assert set(data) == {"uid", "first_seen", "last_seen", "requests", "jobs_started", "days"}
    today = list(data["days"].values())[0]
    assert today == {"requests": 2, "jobs": 1}


def test_session_mints_and_validates_uids(monkeypatch):
    uid, must_set = session.resolve_uid(None, None)
    assert must_set and session.looks_like_uid(uid)

    same, must_set_again = session.resolve_uid(uid, None)
    assert same == uid and not must_set_again

    assert session.resolve_uid("not-a-uid", None)[1] is True

    monkeypatch.setenv("READPI_OWNER_TOKEN", "tok-123")
    assert session.resolve_uid(None, "tok-123") == (config.OWNER_UID, True)
    assert session.resolve_uid(None, "wrong")[0] != config.OWNER_UID
