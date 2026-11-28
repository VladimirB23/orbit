import json
from pathlib import Path
from typing import Any

import pytest
from typer.testing import CliRunner, Result

from orbit.cli import app


@pytest.fixture
def run(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Any:
    monkeypatch.setenv("ORBIT_DB", str(tmp_path / "cli.db"))
    monkeypatch.setenv("ORBIT_ACTOR", "claude")
    runner = CliRunner()

    def invoke(*args: str) -> Result:
        return runner.invoke(app, list(args))

    return invoke


def as_json(result: Result) -> Any:
    assert result.exit_code == 0, result.output
    return json.loads(result.stdout)


def test_project_add_and_list(run: Any) -> None:
    created = as_json(
        run("project", "add", "orbit", "--name", "Orbit", "--due", "2026-12-20", "--json")
    )
    assert created["slug"] == "orbit"
    assert created["due_date"] == "2026-12-20"
    [listed] = as_json(run("project", "list", "--json"))
    assert listed["slug"] == "orbit"
    assert listed["progress"] == 0.0


def test_human_output_mentions_the_project(run: Any) -> None:
    run("project", "add", "orbit", "--name", "Orbit")
    result = run("project", "list")
    assert result.exit_code == 0
    assert "orbit" in result.output


def test_milestone_and_task_flow_with_set(run: Any) -> None:
    run("project", "add", "orbit", "--name", "Orbit")
    m = as_json(run("milestone", "add", "orbit", "Core and CLI", "--due", "2026-11-28", "--json"))
    t = as_json(run("task", "add", "orbit", "DB schema", "--milestone", str(m["id"]), "--json"))
    assert t["milestone_id"] == m["id"]

    done = as_json(
        run(
            "set",
            "task",
            str(t["id"]),
            "--status",
            "done",
            "--comment",
            "schema + migrations",
            "--json",
        )
    )
    assert done["status"] == "done"
    assert done["comment"] == "schema + migrations"
    assert done["done_at"] is not None


def test_set_none_clears_a_field(run: Any) -> None:
    run("project", "add", "a", "--name", "A", "--due", "2026-12-01")
    project = as_json(run("set", "project", "a", "--due", "none", "--json"))
    assert project["due_date"] is None


def test_tree_json_nests_items(run: Any) -> None:
    run("project", "add", "a", "--name", "A")
    run("milestone", "add", "a", "M")
    run("task", "add", "a", "T", "--milestone", "1")
    [node] = as_json(run("tree", "--json"))
    assert node["project"]["slug"] == "a"
    assert node["milestones"][0]["tasks"][0]["task"]["title"] == "T"


def test_status_json_has_sections(run: Any) -> None:
    run("project", "add", "a", "--name", "A", "--status", "in_progress")
    report = as_json(run("status", "--json"))
    assert set(report) >= {"today", "in_progress", "blocked", "overdue", "upcoming"}
    assert report["in_progress"][0]["title"] == "A"


def test_log_shows_actor_from_env(run: Any) -> None:
    run("project", "add", "a", "--name", "A")
    run("set", "project", "a", "--status", "planned")
    events = as_json(run("log", "--since", "7d", "--json"))
    assert [(e["action"], e["actor"]) for e in events] == [
        ("create", "claude"),
        ("update", "claude"),
    ]


def test_not_found_exits_3_with_json_error(run: Any) -> None:
    result = run("task", "show", "99", "--json")
    assert result.exit_code == 3
    assert json.loads(result.stdout)["error"]["type"] == "not_found"


def test_conflict_exits_4_and_force_overrides(run: Any) -> None:
    run("project", "add", "a", "--name", "A")
    run("milestone", "add", "a", "M")
    run("task", "add", "a", "T", "--milestone", "1")
    result = run("set", "milestone", "1", "--status", "done")
    assert result.exit_code == 4
    assert "--force" in result.output
    assert (
        as_json(run("set", "milestone", "1", "--status", "done", "--force", "--json"))["status"]
        == "done"
    )


def test_validation_error_exits_1(run: Any) -> None:
    result = run("project", "add", "Bad Slug", "--name", "X")
    assert result.exit_code == 1
    assert "slug" in result.output


def test_invalid_actor_is_rejected(run: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ORBIT_ACTOR", "bob")
    result = run("project", "add", "a", "--name", "A")
    assert result.exit_code == 1
    assert "ORBIT_ACTOR" in result.output


def test_failed_command_changes_nothing(run: Any) -> None:
    run("project", "add", "a", "--name", "A")
    run("set", "project", "a", "--name", "B", "--summary", "x" * 141)
    assert as_json(run("project", "show", "a", "--json"))["name"] == "A"


def test_task_rm_and_list(run: Any) -> None:
    run("project", "add", "a", "--name", "A")
    run("task", "add", "a", "T1")
    run("task", "add", "a", "T2")
    assert as_json(run("task", "rm", "1", "--json")) == {"deleted": {"entity": "task", "id": 1}}
    assert [t["title"] for t in as_json(run("task", "list", "a", "--json"))] == ["T2"]


def test_show_includes_history(run: Any) -> None:
    run("project", "add", "a", "--name", "A")
    shown = as_json(run("project", "show", "a", "--json"))
    assert shown["history"][0]["action"] == "create"


def test_backup_copies_the_database(run: Any, tmp_path: Path) -> None:
    run("project", "add", "a", "--name", "A")
    out = tmp_path / "backups"
    info = as_json(run("backup", "--dir", str(out), "--json"))
    assert Path(info["path"]).exists()
    assert Path(info["path"]).parent == out


def test_db_option_overrides_env(run: Any, tmp_path: Path) -> None:
    other = tmp_path / "other.db"
    run("--db", str(other), "project", "add", "a", "--name", "A")
    assert as_json(run("project", "list", "--json")) == []
    assert len(as_json(run("--db", str(other), "project", "list", "--json"))) == 1


@pytest.mark.parametrize(
    "command",
    [
        ("tree",),
        ("status",),
        ("project", "list"),
        ("project", "show", "a"),
        ("milestone", "list", "a"),
        ("task", "list", "a"),
        ("log",),
    ],
)
def test_square_brackets_in_texts_are_not_markup(run: Any, command: tuple[str, ...]) -> None:
    text = "fix [/bold] tag"
    run("project", "add", "a", "--name", text, "--status", "in_progress", "--summary", text)
    run("milestone", "add", "a", text)
    run("task", "add", "a", text, "--comment", text)
    run("set", "project", "a", "--summary", f"new {text}")
    result = run(*command)
    assert result.exit_code == 0, result.output
    assert "[/bold]" in result.output


# --- undo -----------------------------------------------------------------------


def test_undo_takes_back_the_last_command_and_redo_returns_it(run: Any) -> None:
    run("project", "add", "a", "--name", "A [x]")
    run("set", "project", "a", "--summary", "New")
    undone = as_json(run("undo", "--json"))
    assert (undone["action"], undone["fields"]) == ("update", ["summary"])
    assert as_json(run("project", "show", "a", "--json"))["summary"] is None
    result = run("redo")
    assert result.exit_code == 0
    assert "summary of project #1 A [x]" in result.output
    assert as_json(run("project", "show", "a", "--json"))["summary"] == "New"


def test_undo_with_nothing_left(run: Any) -> None:
    assert run("undo").exit_code == 3


def test_undo_refuses_a_row_that_has_changed(run: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    run("project", "add", "a", "--name", "A")
    monkeypatch.setenv("ORBIT_ACTOR", "owner")
    run("set", "project", "a", "--name", "B")
    monkeypatch.setenv("ORBIT_ACTOR", "claude")
    assert run("undo").exit_code == 4


# --- digest -------------------------------------------------------------------


def test_assignee_on_add_and_set(run: Any) -> None:
    run("project", "add", "a", "--name", "A")
    task = as_json(run("task", "add", "a", "T", "--assignee", "claude", "--json"))
    assert task["assignee"] == "claude"
    changed = as_json(run("set", "task", str(task["id"]), "--assignee", "none", "--json"))
    assert changed["assignee"] is None
    bad = run("set", "task", str(task["id"]), "--assignee", "boss")
    assert bad.exit_code == 1


def test_digest_prints_markdown_and_json(run: Any) -> None:
    run("project", "add", "a", "--name", "A", "--status", "in_progress")
    run("task", "add", "a", "Step", "--status", "planned", "--assignee", "owner")
    text = run("digest")
    assert text.exit_code == 0, text.output
    assert text.stdout.startswith("# Сводка ")
    assert "- [ ] **a**: Step (#1)" in text.stdout
    data = as_json(run("digest", "--days", "7", "--json"))
    assert data["days"] == 7
    assert data["projects"][0]["next_step"]["title"] == "Step"
    assert data["markdown"].startswith("# Сводка ")


def test_digest_write_rewrites_the_file_only_on_change(
    run: Any, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    vault = tmp_path / "vault"
    vault.mkdir()
    monkeypatch.setenv("ORBIT_VAULT", str(vault))
    run("project", "add", "a", "--name", "A", "--status", "in_progress")
    first = as_json(run("digest", "--write", "--json"))
    path = vault / "Inbox" / "Сводка.md"
    assert first["file"] == {"path": str(path), "changed": True}
    assert path.read_text(encoding="utf-8") == first["markdown"]
    again = run("digest", "--write")
    assert again.exit_code == 0
    assert again.stdout.strip() == f"digest unchanged: {path}"


def test_digest_write_needs_a_vault(run: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("ORBIT_VAULT", raising=False)
    result = run("digest", "--write", "--json")
    assert result.exit_code == 1
    assert "no Obsidian vault" in json.loads(result.stdout)["error"]["message"]


def test_the_demo_database_writes_no_digest(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("ORBIT_DB", str(tmp_path / "demo.db"))
    monkeypatch.setenv("ORBIT_VAULT", str(tmp_path))
    result = CliRunner().invoke(app, ["digest", "--write"])
    assert result.exit_code == 1
    assert not (tmp_path / "Inbox").exists()


def test_digest_refuses_a_negative_horizon(run: Any) -> None:
    assert run("digest", "--days", "-1").exit_code == 1
