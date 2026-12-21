"""The live database is safe between restarts and between branches."""

import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine
from typer.testing import CliRunner

from orbit.api.app import create_app
from orbit.cli import app as cli
from orbit.config import checked_out_branch
from orbit.db.engine import current_revision, ensure_schema, head_revision, make_engine, upgrade
from orbit.domain.errors import ConflictError
from orbit.sync import BackupSync
from tests.conftest import FakeClock

OLD = "0006"


def autos(db: Path) -> list[str]:
    return sorted(path.name for path in (db.parent / "backups").glob("*-auto-*.db"))


# --- a copy a day, however long the server runs --------------------------------


def test_a_server_that_never_restarts_still_makes_a_copy_a_day(
    engine: Engine, db_file: Path, clock: FakeClock
) -> None:
    sync = BackupSync(engine, db_file, clock)
    assert sync.sync() is not None
    assert sync.sync() is None  # the same day

    clock.advance(days=1)
    assert sync.sync() is not None
    assert autos(db_file) == ["orbit-auto-20261124.db", "orbit-auto-20261125.db"]


def test_the_running_server_makes_the_copy_itself(db_file: Path, clock: FakeClock) -> None:
    with TestClient(create_app(db_file, clock=clock, backup=True), base_url="http://127.0.0.1"):
        deadline = time.monotonic() + 5
        while not autos(db_file) and time.monotonic() < deadline:
            time.sleep(0.05)
    assert autos(db_file) == ["orbit-auto-20261124.db"]


# --- a branch does not move the live database -----------------------------------


@pytest.fixture
def checkout(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A repository folder with a live database one migration behind."""
    root = tmp_path / "repo"
    (root / ".git").mkdir(parents=True)
    live = root / "data" / "orbit.db"
    monkeypatch.delenv("ORBIT_DB", raising=False)
    monkeypatch.setattr("orbit.config.REPO_ROOT", root)
    monkeypatch.setattr("orbit.config.DEFAULT_DB_PATH", live)
    monkeypatch.setattr("orbit.cli.commands.DEFAULT_DB_PATH", live)
    engine = make_engine(live)
    upgrade(engine, OLD)
    engine.dispose()
    return root


def on_branch(root: Path, name: str) -> None:
    (root / ".git" / "HEAD").write_text(f"ref: refs/heads/{name}\n", encoding="utf-8")


def revision(db: Path) -> str | None:
    engine = make_engine(db)
    try:
        return current_revision(engine)
    finally:
        engine.dispose()


def migrate(db: Path) -> None:
    engine = make_engine(db)
    try:
        ensure_schema(engine)
    finally:
        engine.dispose()


def test_a_branch_does_not_migrate_the_live_database(checkout: Path) -> None:
    on_branch(checkout, "feat/new-field")
    live = checkout / "data" / "orbit.db"
    with pytest.raises(ConflictError, match="feat/new-field"):
        migrate(live)
    assert revision(live) == OLD


def test_main_and_a_detached_release_migrate_it(checkout: Path) -> None:
    live = checkout / "data" / "orbit.db"
    (checkout / ".git" / "HEAD").write_text("0123456789abcdef\n", encoding="utf-8")
    assert checked_out_branch(checkout) is None
    on_branch(checkout, "main")
    migrate(live)
    assert revision(live) == head_revision()


def test_a_copy_is_migrated_on_any_branch(checkout: Path, tmp_path: Path) -> None:
    on_branch(checkout, "feat/new-field")
    copy = tmp_path / "copy.db"
    engine = make_engine(copy)
    upgrade(engine, OLD)
    engine.dispose()
    migrate(copy)
    assert revision(copy) == head_revision()


def test_a_folder_without_git_is_not_on_a_branch(tmp_path: Path) -> None:
    assert checked_out_branch(tmp_path) is None
    (tmp_path / ".git").write_text("gitdir: elsewhere\n", encoding="utf-8")  # a worktree
    assert checked_out_branch(tmp_path) is None


def test_the_command_explains_itself_and_can_be_forced(checkout: Path) -> None:
    on_branch(checkout, "feat/new-field")
    live = checkout / "data" / "orbit.db"
    refused = CliRunner().invoke(cli, ["status"])
    assert refused.exit_code == 4
    assert "orbit db upgrade --force" in refused.output
    assert revision(live) == OLD

    forced = CliRunner().invoke(cli, ["db", "upgrade", "--force"])
    assert forced.exit_code == 0, forced.output
    assert revision(live) == head_revision()
    assert list((live.parent / "backups").glob("orbit-before-upgrade-from-*.db"))


def test_the_server_refuses_before_it_starts(
    checkout: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def no_server(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("the server must not start")

    on_branch(checkout, "feat/new-field")
    monkeypatch.setattr("orbit.cli.commands.port_is_free", lambda _port: True)
    monkeypatch.setattr("orbit.cli.commands.run_server", no_server)
    result = CliRunner().invoke(cli, ["serve", "--no-open"])
    assert result.exit_code == 4, result.output
    assert "orbit db upgrade --force" in result.output
