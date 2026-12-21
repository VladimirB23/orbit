"""Keeps secrets, live data and private names out of git. Standard library only.

    guard.py staged          what is about to be committed (pre-commit)
    guard.py message FILE    the text of a commit (commit-msg)
    guard.py push            every commit about to leave, not only the last (pre-push)
    guard.py tree            all tracked files (bin/check, CI)

Private words (names of projects, people, folders) are listed one per line in
data/private-words.txt. The file is ignored by git: the list itself is private.
A line that only looks like a secret is excused with the comment: guard: allow
"""

import re
import subprocess
import sys
from collections.abc import Iterable, Iterator
from fnmatch import fnmatch
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PRIVATE_WORDS = ROOT / "data" / "private-words.txt"
EXCUSE = "guard: allow"
MAX_BYTES = 1_000_000
NOBODY = "0" * 40

FORBIDDEN = ("data/*", "out/*", "*.db", "*.db-*", "*.sqlite*", ".env", ".env.*", "*.pem", "*.key")
ALLOWED = (".env.example",)

SECRETS = {
    "private key": r"-----BEGIN [A-Z ]*PRIVATE KEY-----",
    "GitHub token": r"\b(?:gh[pousr]_[A-Za-z0-9]{36,}|github_pat_[A-Za-z0-9_]{50,})",
    "AWS key": r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b",
    "Google key": r"\bAIza[0-9A-Za-z_-]{35}",
    "OpenAI or Anthropic key": r"\bsk-[A-Za-z0-9_-]{20,}",
    "Slack token": r"\bxox[abeoprs]-[A-Za-z0-9-]{10,}",
    "Telegram bot token": r"\b\d{8,10}:[A-Za-z0-9_-]{35}\b",
    "password in the code": (
        r"(?i)\b[\w-]*(?:password|passwd|secret|token|api_?key)[\w-]*[\"']?\s*[:=]\s*"
        r"[\"'][^\"'\s]{12,}[\"']"
    ),
}
SECRET_RES = {name: re.compile(pattern) for name, pattern in SECRETS.items()}

TYPES = "build|chore|ci|docs|feat|fix|perf|refactor|revert|style|test"
SUBJECT_RE = re.compile(rf"(?:{TYPES})(?:\([\w-]+\))?!?: \S.*")
GIT_OWN = ("Merge ", "Revert ", "fixup! ", "squash! ", "amend! ")


def git(*args: str) -> bytes:
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, check=True).stdout


def text_of(*args: str) -> str:
    return git(*args).decode("utf-8", "replace")


# --- rules ----------------------------------------------------------------------


def bad_path(path: str) -> str | None:
    name = path.rsplit("/", 1)[-1]
    if name in ALLOWED:
        return None
    if any(fnmatch(path, rule) or fnmatch(name, rule) for rule in FORBIDDEN):
        return f"{path}: live data or a secret file, it must not be in git"
    return None


def bad_lines(where: str, lines: Iterable[str], words: Iterable[str]) -> Iterator[str]:
    """The found text is not printed: the output of CI is public too."""
    words = list(words)
    for number, line in enumerate(lines, 1):
        if EXCUSE in line:
            continue
        for name, pattern in SECRET_RES.items():
            if pattern.search(line):
                yield f"{where}:{number}: looks like a {name}"
        lowered = line.casefold()
        yield from (f"{where}:{number}: private word" for word in words if word in lowered)


def bad_subject(message: str) -> str | None:
    subject = next(iter(message.splitlines()), "")
    if subject.startswith(GIT_OWN) or SUBJECT_RE.fullmatch(subject):
        return None
    return f"commit message must look like 'fix(ui): what changed', types: {TYPES}"


def private_words(path: Path = PRIVATE_WORDS) -> list[str]:
    if not path.exists():
        return []
    lines = (line.strip() for line in path.read_text(encoding="utf-8-sig").splitlines())
    return [line.casefold() for line in lines if line and not line.startswith("#")]


# --- what to look at --------------------------------------------------------------


def check_files(paths: Iterable[str], revision: str, words: list[str]) -> Iterator[str]:
    """revision: '' is the index, exactly what a commit would take."""
    for path in paths:
        problem = bad_path(path)
        if problem is not None:
            yield problem
            continue
        content = git("show", f"{revision}:{path}")
        if len(content) > MAX_BYTES:
            yield f"{path}: {len(content) // 1000} KB, big files do not belong in git"
        if b"\0" not in content[:8000]:
            yield from bad_lines(path, content.decode("utf-8", "replace").splitlines(), words)


def staged(words: list[str]) -> Iterator[str]:
    listed = text_of("diff", "--cached", "--name-only", "--no-renames", "--diff-filter=d", "-z")
    yield from check_files(filter(None, listed.split("\0")), "", words)


def tree(words: list[str]) -> Iterator[str]:
    """Files on the disk: a hundred times cheaper than asking git for each of them."""
    for path in filter(None, text_of("ls-files", "-z").split("\0")):
        problem = bad_path(path)
        if problem is not None:
            yield problem
            continue
        try:
            content = (ROOT / path).read_bytes()
        except FileNotFoundError:  # deleted, not committed yet
            continue
        if b"\0" not in content[:8000]:
            yield from bad_lines(path, content.decode("utf-8", "replace").splitlines(), words)


def commit(sha: str, words: list[str]) -> Iterator[str]:
    message = text_of("log", "-1", "--format=%B", sha)
    listed = text_of("diff-tree", "--root", "--no-commit-id", "--name-only", "-r", "-z",
                     "--no-renames", "--diff-filter=d", sha)  # fmt: skip
    found = [*bad_lines("message", message.splitlines(), words)]
    found += check_files(filter(None, listed.split("\0")), sha, words)
    yield from (f"{sha[:7]} {problem}" for problem in found)


def outgoing(refs: Iterable[str]) -> list[str]:
    """Commits the remote does not have; refs are the lines git gives to pre-push."""
    shas: list[str] = []
    for line in refs:
        _local, sha, _remote, known = line.split()
        if sha == NOBODY:  # a branch is being deleted
            continue
        away = ["--not", "--remotes"] if known == NOBODY else [f"^{known}"]
        shas += text_of("rev-list", sha, *away).split()
    return list(dict.fromkeys(shas))


def main(args: list[str]) -> int:
    words = private_words()
    match args:
        case ["staged"]:
            problems = [*staged(words)]
        case ["tree"]:
            problems = [*tree(words)]
        case ["message", file]:
            message = Path(file).read_text(encoding="utf-8")
            wrong = bad_subject(message)
            problems = [wrong] if wrong else []
            problems += bad_lines("message", message.splitlines(), words)
        case ["push"]:
            problems = [p for sha in outgoing(sys.stdin) for p in commit(sha, words)]
        case _:
            print(__doc__)
            return 2
    for problem in problems:
        print(f"guard: {problem}", file=sys.stderr)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
