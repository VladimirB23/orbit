"""Who does a task: the owner, Claude or not decided yet (ADR 0012)."""

from pathlib import Path

import pytest
from sqlalchemy import Engine, text
from sqlalchemy.exc import IntegrityError

from orbit.db.engine import downgrade, make_engine, upgrade
from orbit.domain import undo
from orbit.domain.enums import Assignee
from orbit.domain.errors import ValidationError
from orbit.domain.service import Orbit


def test_a_new_task_has_nobody_by_default(orbit: Orbit) -> None:
    orbit.add_project("a", name="A")
    assert orbit.add_task("a", "T").assignee is None


def test_assignee_is_set_on_create_and_changed_later(orbit: Orbit) -> None:
    orbit.add_project("a", name="A")
    task = orbit.add_task("a", "T", assignee="claude")
    assert task.assignee == Assignee.CLAUDE
    orbit.update_task(task.id, assignee="Owner ")
    assert task.assignee == Assignee.OWNER
    orbit.update_task(task.id, assignee=None)
    assert task.assignee is None


def test_unknown_assignee_is_refused(orbit: Orbit) -> None:
    orbit.add_project("a", name="A")
    with pytest.raises(ValidationError, match="owner, claude"):
        orbit.add_task("a", "T", assignee="system")


def test_a_change_of_assignee_is_logged_and_undone(orbit: Orbit) -> None:
    orbit.add_project("a", name="A")
    task = orbit.add_task("a", "T")
    orbit.session.commit()
    again = Orbit(orbit.session, actor=orbit.actor, clock=orbit.clock)
    again.update_task(task.id, assignee="owner")
    [event] = [e for e in again.events(entity="task") if e.field == "assignee"]
    assert (event.old_value, event.new_value) == (None, "owner")
    undo.undo(Orbit(orbit.session, actor=orbit.actor, clock=orbit.clock))
    assert task.assignee is None


def test_the_schema_refuses_an_unknown_assignee(engine: Engine) -> None:
    with pytest.raises(IntegrityError), engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO projects (slug, name, status, priority, position, created_at,"
                " updated_at) VALUES ('p', 'P', 'backlog', 0, 0, :now, :now)"
            ),
            {"now": "2026-11-28 10:00:00"},
        )
        conn.execute(
            text(
                "INSERT INTO tasks (project_id, title, status, priority, position, assignee,"
                " created_at, updated_at) VALUES (1, 'T', 'backlog', 0, 0, 'system', :now, :now)"
            ),
            {"now": "2026-11-28 10:00:00"},
        )


def test_old_tasks_keep_nobody_after_the_upgrade(db_file: Path) -> None:
    engine = make_engine(db_file)
    upgrade(engine, "0006")
    now = "2026-11-28 10:00:00"
    with engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO projects (slug, name, status, priority, position, created_at,"
                " updated_at) VALUES ('p', 'P', 'backlog', 0, 0, :now, :now)"
            ),
            {"now": now},
        )
        conn.execute(
            text(
                "INSERT INTO tasks (project_id, title, status, priority, position, created_at,"
                " updated_at) VALUES (1, 'T', 'planned', 2, 0, :now, :now)"
            ),
            {"now": now},
        )
    upgrade(engine)
    with engine.connect() as conn:
        assert conn.execute(text("SELECT title, assignee FROM tasks")).one() == ("T", None)
    downgrade(engine, "0006")
    with engine.connect() as conn:
        assert conn.execute(text("SELECT title FROM tasks")).scalar_one() == "T"
    engine.dispose()
