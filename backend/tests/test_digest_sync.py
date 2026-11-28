"""The running server keeps the digest file fresh when `digest = true` (ADR 0012)."""

import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from orbit.api.app import create_app
from orbit.config import load_settings
from orbit.domain.enums import Actor, Status
from orbit.domain.errors import ValidationError
from orbit.domain.service import Orbit
from orbit.sync import DigestSync
from tests.conftest import FakeClock


def add(engine: Engine, clock: FakeClock, slug: str) -> None:
    with Session(engine) as session:
        Orbit(session, actor=Actor.OWNER, clock=clock).add_project(
            slug, name=slug.upper(), status=Status.IN_PROGRESS
        )
        session.commit()


def test_the_file_is_written_only_when_the_text_changes(
    engine: Engine, clock: FakeClock, tmp_path: Path
) -> None:
    path = tmp_path / "vault" / "Inbox" / "Сводка.md"
    sync = DigestSync(engine, path, clock)
    add(engine, clock, "a")

    assert sync.sync() is True
    assert "| a |" in path.read_text(encoding="utf-8")
    assert sync.sync() is False  # the same data on the same day

    clock.advance(days=1)
    assert sync.sync() is True  # a new day, a new title
    assert path.read_text(encoding="utf-8").startswith("# Сводка 25.11.2026")

    add(engine, clock, "b")
    assert sync.sync() is True
    assert "| b |" in path.read_text(encoding="utf-8")
    assert not path.with_name(path.name + ".tmp").exists()


def test_the_server_writes_the_digest_on_start(db_file: Path, tmp_path: Path) -> None:
    path = tmp_path / "Сводка.md"
    with TestClient(create_app(db_file, digest=path), base_url="http://127.0.0.1:8420"):
        deadline = time.monotonic() + 5
        while not path.exists() and time.monotonic() < deadline:
            time.sleep(0.05)
    assert path.read_text(encoding="utf-8").startswith("# Сводка ")


def test_without_the_setting_nothing_is_written(db_file: Path, tmp_path: Path) -> None:
    with TestClient(create_app(db_file), base_url="http://127.0.0.1:8420") as client:
        assert client.get("/api/v1/meta").status_code == 200
    assert list(tmp_path.rglob("Сводка.md")) == []


def test_the_setting_is_read_and_checked(tmp_path: Path) -> None:
    db = tmp_path / "orbit.db"
    assert load_settings(db, {}).digest is False
    db.with_suffix(".toml").write_text("digest = true\n", encoding="utf-8")
    assert load_settings(db, {}).digest is True
    db.with_suffix(".toml").write_text("digest = 'yes'\n", encoding="utf-8")
    with pytest.raises(ValidationError, match="digest must be true or false"):
        load_settings(db, {})
