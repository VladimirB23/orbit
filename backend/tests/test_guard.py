"""bin/guard.py: secrets, live data and private names do not get into git."""

import importlib.util
import os
import subprocess
from pathlib import Path
from types import ModuleType

import pytest

GUARD = Path(__file__).resolve().parents[2] / "bin" / "guard.py"
CLEAN = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}


@pytest.fixture
def guard() -> ModuleType:
    spec = importlib.util.spec_from_file_location("guard", GUARD)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# Put together here, so that the guard does not stop at its own tests.
FAKE = {
    "GitHub token": "ghp_" + "a1B2" * 9,
    "AWS key": "AKIA" + "ABCD1234" * 2,
    "Google key": "AIza" + "x" * 35,
    "OpenAI or Anthropic key": "sk-" + "ant-api03-" + "x" * 20,
    "Telegram bot token": "123456789:" + "A" * 35,
    "private key": "-----BEGIN RSA " + "PRIVATE KEY-----",
    "password in the code": "db_password = " + '"correct-horse-battery"',
}


@pytest.mark.parametrize("name", FAKE)
def test_secrets_are_found_and_not_repeated(guard: ModuleType, name: str) -> None:
    [problem] = guard.bad_lines("a.py", ["x = 1", f"line {FAKE[name]}"], [])
    assert problem == f"a.py:2: looks like a {name}"
    assert FAKE[name] not in problem


@pytest.mark.parametrize(
    "line",
    [
        "token = os.environ['BOT_TOKEN']",
        'password = ""',
        "self._token = uuid4().hex",
        "sha256:551f6fc83ea457d62a0d98237cbad105af8d557003051f41f3e7ca7b3f2470eb",
        "password: " + '"correct-horse-battery"' + "  # guard: allow",
    ],
)
def test_ordinary_code_is_left_alone(guard: ModuleType, line: str) -> None:
    assert [*guard.bad_lines("a.py", [line], [])] == []


def test_private_words_ignore_case(guard: ModuleType, tmp_path: Path) -> None:
    words = tmp_path / "private-words.txt"
    assert guard.private_words(words) == []
    words.write_text("# people\nSecret-Shop\n\n", encoding="utf-8")
    assert guard.private_words(words) == ["secret-shop"]
    found = [*guard.bad_lines("README.md", ["see secret-SHOP"], ["secret-shop"])]
    assert found == ["README.md:1: private word"]


@pytest.mark.parametrize(
    "path", ["data/orbit.db", "out/a.csv", "x/copy.db", ".env", "b/.env.local"]
)
def test_live_data_is_refused(guard: ModuleType, path: str) -> None:
    assert guard.bad_path(path) is not None


@pytest.mark.parametrize("path", [".env.example", "backend/src/orbit/db/models.py", "docs/data.md"])
def test_source_files_are_allowed(guard: ModuleType, path: str) -> None:
    assert guard.bad_path(path) is None


@pytest.mark.parametrize(
    "subject",
    ["fix: a", "feat(ui): a new look", "refactor!: drop v1", "Merge branch 'a'", 'Revert "fix: a"'],
)
def test_commit_subjects(guard: ModuleType, subject: str) -> None:
    assert guard.bad_subject(f"{subject}\n\nbody") is None


@pytest.mark.parametrize("subject", ["", "update", "Fix: a", "fix:a", "feature: a"])
def test_wrong_commit_subjects(guard: ModuleType, subject: str) -> None:
    assert guard.bad_subject(subject) is not None


@pytest.fixture
def repo(guard: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    # Started from a hook, git would otherwise work in the repository of the hook.
    for key in set(os.environ) - set(CLEAN):
        monkeypatch.delenv(key)
    monkeypatch.setattr(guard, "ROOT", tmp_path)
    git(tmp_path, "init", "-q", "-b", "main")
    return tmp_path


def git(folder: Path, *args: str) -> str:
    who = ["-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "core.hooksPath=none"]
    done = subprocess.run(
        ["git", *who, *args], cwd=folder, env=CLEAN, capture_output=True, check=True, text=True
    )
    return done.stdout.strip()


def test_the_index_is_checked_not_the_disk(guard: ModuleType, repo: Path) -> None:
    file = repo / "a.py"
    file.write_text(FAKE["GitHub token"], encoding="utf-8")
    git(repo, "add", "a.py")
    file.write_text("x = 1", encoding="utf-8")
    assert [*guard.staged([])] == ["a.py:1: looks like a GitHub token"]
    assert [*guard.tree([])] == []


def test_a_secret_removed_later_is_still_found_on_the_way_out(
    guard: ModuleType, repo: Path
) -> None:
    file = repo / "a.py"
    file.write_text(FAKE["Google key"], encoding="utf-8")
    git(repo, "add", "a.py")
    git(repo, "commit", "-qm", "feat: a")
    first = git(repo, "rev-parse", "HEAD")
    file.write_text("x = 1", encoding="utf-8")
    git(repo, "commit", "-qam", "fix: about secret-shop")
    head = git(repo, "rev-parse", "HEAD")

    shas = guard.outgoing([f"refs/heads/main {head} refs/heads/main {guard.NOBODY}"])
    assert shas == [head, first]
    assert [*guard.commit(first, [])] == [f"{first[:7]} a.py:1: looks like a Google key"]
    assert [*guard.commit(head, ["secret-shop"])] == [f"{head[:7]} message:1: private word"]

    known = guard.outgoing([f"refs/heads/main {head} refs/heads/main {first}"])
    assert known == [head]
    assert guard.outgoing([f"(delete) {guard.NOBODY} refs/heads/old {first}"]) == []
