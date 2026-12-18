"""Run git for the CI checks."""

import subprocess
from pathlib import Path


def run_git(root: Path, *args: str) -> str:
    """Run git in `root` and return its output; a failing command raises."""
    completed = subprocess.run(  # noqa: S603 -- the arguments are fixed by the callers
        ["git", *args],  # noqa: S607 -- git is found on PATH, as for any developer
        cwd=root,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    if completed.returncode != 0:
        message = f"git {' '.join(args)} failed:\n{completed.stderr}"
        raise RuntimeError(message)
    return completed.stdout
