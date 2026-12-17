"""Reading position: remembered per identity, not per browser.

The viewer used to keep this in localStorage, so a paper opened on another
machine started at page 1.  These tests pin the server-side replacement.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core import config, progress  # noqa: E402

DOC = "/opt/readpi/output/paper.pdf"


@pytest.fixture()
def store(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "BASE_APP_DIR", tmp_path)
    monkeypatch.setattr(config, "DEFAULT_OUTPUT", tmp_path / "out")
    config.set_uid(None)
    yield tmp_path
    config.set_uid(None)


def test_position_round_trip(store):
    config.set_uid(config.OWNER_UID)
    assert progress.get(DOC) is None

    entry = progress.set_position(DOC, 42, 88)
    assert entry["page"] == 42 and entry["pages"] == 88

    seen = progress.get(DOC)
    assert seen["page"] == 42
    assert seen["path"] == str(Path(DOC).expanduser())
    assert (store / "progress.json").is_file()


def test_position_is_per_identity(store):
    config.set_uid(config.OWNER_UID)
    progress.set_position(DOC, 42, 88)

    config.set_uid("aaaaaaaaaaaaaaaa")
    assert progress.get(DOC) is None

    config.set_uid(config.OWNER_UID)
    assert progress.get(DOC)["page"] == 42


def test_clamped_and_recent(store):
    config.set_uid(config.OWNER_UID)
    progress.set_position(DOC, 0, 0)          # clamped to page 1
    progress.set_position("/tmp/other.pdf", 7, 10)

    assert progress.get(DOC)["page"] == 1
    recent = progress.recent(5)
    assert recent[0]["path"] == str(Path("/tmp/other.pdf").expanduser())
    assert len(recent) == 2


def test_recent_breaks_timestamp_ties(store, monkeypatch):
    """Windows' clock can return the same time for two back-to-back writes."""
    monkeypatch.setattr(progress.time, "time", lambda: 1000.0)
    config.set_uid(config.OWNER_UID)
    progress.set_position(DOC, 1, 1)
    progress.set_position("/tmp/other.pdf", 2, 3)

    recent = progress.recent(5)
    assert [entry["path"] for entry in recent] == [
        str(Path("/tmp/other.pdf").expanduser()),
        str(Path(DOC).expanduser()),
    ]


def test_forget(store):
    config.set_uid(config.OWNER_UID)
    progress.set_position(DOC, 5, 9)
    assert progress.forget(DOC) is True
    assert progress.get(DOC) is None


def test_corrupt_file_is_ignored(store):
    config.set_uid(config.OWNER_UID)
    (store / "progress.json").write_text("}{ not json", encoding="utf-8")
    assert progress.get(DOC) is None
    progress.set_position(DOC, 3, 5)
    assert json.loads((store / "progress.json").read_text(encoding="utf-8"))
    assert progress.get(DOC)["page"] == 3
