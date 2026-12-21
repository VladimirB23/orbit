"""Engine, sessions and automatic migrations."""

from collections.abc import Callable
from pathlib import Path
from typing import Any

from alembic import command
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import Engine, create_engine, event
from sqlalchemy.orm import Session, sessionmaker

from orbit import config as settings
from orbit.db.backup import backup_dir, safe_copy
from orbit.domain.errors import ConflictError

MIGRATIONS_DIR = Path(__file__).resolve().parent / "migrations"


def _set_sqlite_pragmas(dbapi_connection: Any, _record: Any) -> None:
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.execute("PRAGMA journal_mode=WAL")  # readers do not block the writer
    cursor.close()


def make_engine(path: Path) -> Engine:
    path.parent.mkdir(parents=True, exist_ok=True)
    engine = create_engine(f"sqlite:///{path.as_posix()}")
    event.listen(engine, "connect", _set_sqlite_pragmas)
    return engine


def alembic_config() -> Config:
    config = Config()
    config.set_main_option("script_location", MIGRATIONS_DIR.as_posix())
    return config


def head_revision() -> str | None:
    return ScriptDirectory.from_config(alembic_config()).get_current_head()


def current_revision(engine: Engine) -> str | None:
    with engine.connect() as connection:
        return MigrationContext.configure(connection).get_current_revision()


def _migrate(engine: Engine, step: Callable[[Config], None]) -> None:
    """Run a migration with foreign keys off, as SQLite asks for table rebuilds.

    Batch mode copies a table, drops the old one and renames the copy. With foreign keys on,
    the drop counts as deleting every row: ON DELETE CASCADE wiped all subtasks (migration
    0007). The pragma is ignored inside a transaction, so it is set before one begins, and
    the links are checked before the commit.
    """
    config = alembic_config()
    with engine.connect() as connection:
        connection.exec_driver_sql("PRAGMA foreign_keys=OFF")
        connection.commit()
        try:
            with connection.begin():
                config.attributes["connection"] = connection
                step(config)
                broken = connection.exec_driver_sql("PRAGMA foreign_key_check").all()
                if broken:
                    raise RuntimeError(f"migration broke foreign keys: {broken[:5]}")
        finally:
            connection.exec_driver_sql("PRAGMA foreign_keys=ON")
            connection.commit()


def upgrade(engine: Engine, revision: str = "head") -> None:
    _migrate(engine, lambda config: command.upgrade(config, revision))


def downgrade(engine: Engine, revision: str) -> None:
    _migrate(engine, lambda config: command.downgrade(config, revision))


def _keep_from_a_branch(source: Path, current: str) -> None:
    """The live database moves only with main.

    The orbit command runs the code of whatever is checked out. A migration of an unfinished
    branch once moved the live database, and main could not open it any more.
    """
    if source.resolve() != settings.DEFAULT_DB_PATH.resolve():
        return
    branch = settings.checked_out_branch(settings.REPO_ROOT)
    if branch is None or branch == settings.MAIN_BRANCH:
        return
    raise ConflictError(
        f"branch {branch} would migrate the live database from {current} to {head_revision()},"
        " and main may not open it any more; try the branch on a copy (--db),"
        " or decide it: orbit db upgrade --force"
    )


def ensure_schema(engine: Engine, *, force: bool = False) -> None:
    """Apply pending migrations; a cheap no-op when the schema is current.

    A database that already holds data is copied first: a bad migration can be undone.
    force: migrate the live database from a branch too.
    """
    current = current_revision(engine)
    if current == head_revision():
        return
    if current is not None and engine.url.database:
        source = Path(engine.url.database)
        if not force:
            _keep_from_a_branch(source, current)
        safe_copy(source, backup_dir(source) / f"{source.stem}-before-upgrade-from-{current}.db")
    upgrade(engine)


def session_factory(engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(engine, expire_on_commit=False)
