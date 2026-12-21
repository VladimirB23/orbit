"""Every check of the project in one command, the same here, in the git hook and in CI.

    bin/check            all but the audit
    bin/check --fast     without the browser (the pre-push hook)
    bin/check --e2e      only the browser; --shard 1/3 for a part of it (CI)
    bin/check --audit    known vulnerabilities of dependencies, needs the network

Independent checks run at the same time, the browser runs alone: its scenarios watch the clock.
All failures are shown, not only the first one. Standard library only.
"""

import argparse
import io
import os
import shutil
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BACKEND = ROOT / "backend"
FRONTEND = ROOT / "frontend"
# Smart App Control may block the .exe launchers of uv: Python tools go through python -m.
PYTHON = [sys.executable, "-m"]
NPM = [shutil.which("npm") or "npm"]
UV = [shutil.which("uv") or "uv"]
TEST_WORKERS = max(2, min(8, (os.cpu_count() or 2) // 2))


@dataclass(frozen=True)
class Check:
    name: str
    command: list[str]
    folder: Path


FAST = [
    Check("guard", [sys.executable, "bin/guard.py", "tree"], ROOT),
    Check("ruff", ["ruff", "check", ".", "../bin"], BACKEND),
    Check("format", ["ruff", "format", "--check", ".", "../bin"], BACKEND),
    Check("mypy", [*PYTHON, "mypy"], BACKEND),
    Check("pytest", [*PYTHON, "pytest", "-n", str(TEST_WORKERS)], BACKEND),
    Check("biome", [*NPM, "run", "--silent", "lint"], FRONTEND),
    Check("types", [*NPM, "run", "--silent", "typecheck"], FRONTEND),
    Check("vitest", [*NPM, "test", "--silent"], FRONTEND),
]
AUDIT = [
    Check("audit python", [*UV, "audit", "--locked"], BACKEND),
    Check("audit npm", [*NPM, "audit"], FRONTEND),
    Check("signatures npm", [*NPM, "audit", "signatures"], FRONTEND),
]


def browser(shard: str | None) -> Check:
    part = ["--", f"--shard={shard}"] if shard else []
    return Check("e2e", [*NPM, "run", "--silent", "e2e", *part], FRONTEND)


def clean_env() -> dict[str, str]:
    """In a git hook GIT_DIR points here: tests that make repositories must not see it."""
    env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
    return env | {"PYTHONUTF8": "1"}


def run(check: Check) -> tuple[Check, int, str, float]:
    start = time.monotonic()
    done = subprocess.run(
        check.command,
        cwd=check.folder,
        env=clean_env(),
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        encoding="utf-8",
        errors="replace",
    )
    return check, done.returncode, done.stdout, time.monotonic() - start


def run_together(checks: list[Check]) -> list[str]:
    """Names of the failed ones; the output is shown only for them."""
    failed = []
    with ThreadPoolExecutor(len(checks)) as pool:
        for future in as_completed([pool.submit(run, check) for check in checks]):
            check, code, output, seconds = future.result()
            print(f"{'ok  ' if code == 0 else 'FAIL'} {check.name} ({seconds:.0f} s)", flush=True)
            if code != 0:
                failed.append(check.name)
                print(output, flush=True)
    return failed


def main() -> int:
    parser = argparse.ArgumentParser(prog="bin/check", description="All checks of the project.")
    which = parser.add_mutually_exclusive_group()
    which.add_argument("--fast", action="store_true", help="without the browser")
    which.add_argument("--e2e", action="store_true", help="only the browser")
    which.add_argument("--audit", action="store_true", help="vulnerabilities of dependencies")
    parser.add_argument("--shard", help="a part of the browser scenarios, e.g. 1/3")
    args = parser.parse_args()
    if isinstance(sys.stdout, io.TextIOWrapper):  # tools print signs a Windows console may lack
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    if args.audit:
        failed = run_together(AUDIT)
    elif args.e2e:
        failed = run_together([browser(args.shard)])
    else:
        failed = run_together(FAST)
        if not failed and not args.fast:
            failed = run_together([browser(args.shard)])
    print(f"Failed: {', '.join(failed)}." if failed else "All checks passed.")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
