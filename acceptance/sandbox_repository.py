"""A throwaway copy of this repository in which a pull request is staged."""

# The copy is a git clone of a local bare repository whose `main` holds the
# repository as it is now (committed and uncommitted, but not ignored, files).
# A scenario checks out a branch from `main`, commits the pull request's
# change, and runs a job against it. `origin` is local, so commands such as
# `git fetch origin main` or `git merge-base origin/main HEAD` work without a
# network. Dependencies that the jobs install (`.venv`, `node_modules`) are
# kept between scenarios; everything else is reset.

# pyright: strict

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from acceptance.local_actions import Event, JobResult, LocalRunner, find_shell

if TYPE_CHECKING:
    from acceptance.local_actions import Value

ROOT = Path(__file__).resolve().parents[1]
PR_BRANCH = "acceptance-probe"
BASE_BRANCH = "main"
COMMAND_TIMEOUT_SECONDS = 3600
SANDBOX_MARKER = "TECH_BLOG_WORDCLOUD_ACCEPTANCE_SANDBOX"
# Port 9 (discard) on the loopback interface: nothing listens there.
CLOSED_ENDPOINT = "http://127.0.0.1:9"

# Variables of the machine that must not leak into a reproduced job: tokens
# (nothing may reach GitHub), the outer runner's own GitHub context, and the
# outer pytest and virtual environment.
_HIDDEN_PREFIXES = ("GITHUB_", "RUNNER_", "ACTIONS_", "PYTEST_", "COV_CORE_")
_HIDDEN_NAMES = {
    # An inherited package index would let an install reach the network
    # despite the closed registry and proxies set in environment().
    "npm_config_registry",
    "PIP_INDEX_URL",
    "PIP_EXTRA_INDEX_URL",
    "UV_INDEX_URL",
    "UV_EXTRA_INDEX_URL",
    "UV_INDEX",
    "UV_DEFAULT_INDEX",
    "GH_TOKEN",
    "GITHUB_TOKEN",
    "GH_ENTERPRISE_TOKEN",
    "VIRTUAL_ENV",
    "UV_PROJECT_ENVIRONMENT",
    "PYTHONPATH",
    "CI",
}

_GH_STUB = """#!/bin/sh
# Stand-in for the GitHub CLI: records the call and answers as a repository
# with no issues would, so that no reproduced job reaches GitHub.
printf '%s\\n' "$*" >> "$ACCEPTANCE_GH_LOG"
case "$*" in
  *"issue create"*) echo "https://github.com/kishimin/tech-blog-wordcloud/issues/1" ;;
  *"--json"*) case "$*" in *"--jq"*) echo "0" ;; *) echo "[]" ;; esac ;;
esac
exit 0
"""


@dataclass
class CommandResult:
    """Exit code and combined output of a command."""

    returncode: int
    output: str


class Sandbox:
    """The throwaway repository shared by the scenarios of a test session."""

    def __init__(self, directory: Path) -> None:
        """Lay out the sandbox in an empty directory; `create` fills it."""
        self.directory = directory
        self.origin = directory / "origin.git"
        self.work = directory / "work"
        self.temp = directory / "temp"
        self.stub_bin = directory / "stub-bin"
        self.gh_log = directory / "gh-calls.log"
        self.git_config = directory / "gitconfig"
        self.base_sha = ""
        self._moved_base = False
        self._scenario = 0

    # --- environment ---------------------------------------------------------

    def environment(self) -> dict[str, str]:
        """Return the environment of every process the sandbox starts."""
        env = {
            key: value
            for key, value in os.environ.items()
            if key not in _HIDDEN_NAMES and not key.startswith(_HIDDEN_PREFIXES)
        }
        env.update(
            {
                "PATH": os.pathsep.join(
                    [str(self.stub_bin), os.environ.get("PATH", "")]
                ),
                "GIT_CONFIG_GLOBAL": str(self.git_config),
                "GIT_CONFIG_NOSYSTEM": "1",
                "GIT_AUTHOR_NAME": "Acceptance Test",
                "GIT_AUTHOR_EMAIL": "acceptance@example.invalid",
                "GIT_COMMITTER_NAME": "Acceptance Test",
                "GIT_COMMITTER_EMAIL": "acceptance@example.invalid",
                "UV_OFFLINE": "1",
                "UV_NO_PROGRESS": "1",
                # Nothing a reproduced job runs may go online (CLAUDE.md, and
                # Medium allows localhost only): package registries and every
                # proxy-aware client are pointed at a closed local port, so a
                # dependency missing from the local caches fails instead of
                # being downloaded.
                "NPM_CONFIG_REGISTRY": CLOSED_ENDPOINT,
                "BUN_CONFIG_REGISTRY": CLOSED_ENDPOINT,
                "HTTP_PROXY": CLOSED_ENDPOINT,
                "HTTPS_PROXY": CLOSED_ENDPOINT,
                "ALL_PROXY": CLOSED_ENDPOINT,
                "http_proxy": CLOSED_ENDPOINT,
                "https_proxy": CLOSED_ENDPOINT,
                "all_proxy": CLOSED_ENDPOINT,
                "NO_PROXY": "localhost,127.0.0.1,::1",
                "no_proxy": "localhost,127.0.0.1,::1",
                "ACCEPTANCE_GH_LOG": str(self.gh_log),
                SANDBOX_MARKER: "1",
            },
        )
        return env

    def run(self, args: list[str], cwd: Path | None = None) -> CommandResult:
        """Run a command in the sandbox without raising on failure."""
        executable = shutil.which(args[0], path=self.environment()["PATH"])
        if executable is None:
            return CommandResult(127, f"{args[0]} is not available on PATH")
        completed = subprocess.run(  # noqa: S603 -- the arguments are fixed by the tests
            [executable, *args[1:]],
            cwd=cwd or self.work,
            env=self.environment(),
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=COMMAND_TIMEOUT_SECONDS,
            check=False,
        )
        return CommandResult(completed.returncode, completed.stdout)

    def git(self, *args: str, cwd: Path | None = None) -> str:
        """Run git and return its output, failing loudly if git fails."""
        result = self.run(["git", *args], cwd)
        if result.returncode != 0:
            message = f"git {' '.join(args)} failed:\n{result.output}"
            raise RuntimeError(message)
        return result.output.strip()

    def bash(self, script: str, cwd: Path | None = None) -> CommandResult:
        """Run a script with bash, as a developer following README would."""
        self._scenario += 1
        script_path = self.temp / f"command-{self._scenario}.sh"
        script_path.write_text(script, encoding="utf-8", newline="\n")
        completed = subprocess.run(  # noqa: S603 -- the script comes from README
            [
                find_shell("bash"),
                "--noprofile",
                "--norc",
                "-eo",
                "pipefail",
                script_path.as_posix(),
            ],
            cwd=cwd or self.work,
            env=self.environment(),
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=COMMAND_TIMEOUT_SECONDS,
            check=False,
        )
        return CommandResult(completed.returncode, completed.stdout)

    # --- creation and reset --------------------------------------------------

    def create(self) -> None:
        """Copy the repository, commit it as `main`, and clone it."""
        for path in (self.temp, self.stub_bin):
            path.mkdir(parents=True, exist_ok=True)
        self.git_config.write_text("", encoding="utf-8")
        gh_stub = self.stub_bin / "gh"
        gh_stub.write_text(_GH_STUB, encoding="utf-8", newline="\n")
        gh_stub.chmod(0o755)
        seed = self.directory / "seed"
        listing = subprocess.run(
            ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"],  # noqa: S607 -- git is resolved from PATH on purpose
            cwd=ROOT,
            capture_output=True,
            check=True,
        )
        for raw in listing.stdout.split(b"\0"):
            name = raw.decode("utf-8")
            source = ROOT / name
            if name and source.is_file():
                target = seed / name
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(source, target)
        seed.mkdir(parents=True, exist_ok=True)
        self.git("init", "-q", "-b", BASE_BRANCH, cwd=seed)
        self.git("add", "-A", cwd=seed)
        self.git("commit", "-q", "--no-verify", "--allow-empty", "-m", "base", cwd=seed)
        self.git(
            "clone", "-q", "--bare", str(seed), str(self.origin), cwd=self.directory
        )
        self.git("clone", "-q", str(self.origin), str(self.work), cwd=self.directory)
        self.base_sha = self.git("rev-parse", "HEAD")
        shutil.rmtree(seed, ignore_errors=True)

    def start_pull_request(self) -> None:
        """Reset the clone to a fresh pull request branch from `main`."""
        if self._moved_base:
            self.git(
                "push",
                "-q",
                "--force",
                "origin",
                f"{self.base_sha}:refs/heads/{BASE_BRANCH}",
            )
            self._moved_base = False
        self.git("fetch", "-q", "--prune", "origin")
        self.git("checkout", "-q", "-f", "-B", PR_BRANCH, f"origin/{BASE_BRANCH}")
        self.git("clean", "-q", "-ffdx", "-e", ".venv", "-e", "node_modules")
        self.gh_log.write_text("", encoding="utf-8")

    def write(self, relative: str, content: str) -> Path:
        """Write a file of the pull request."""
        path = self.work / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8", newline="\n")
        return path

    def commit(self, message: str) -> str:
        """Commit every change of the working tree and return the commit."""
        self.git("add", "-A")
        self.git("commit", "-q", "--no-verify", "--allow-empty", "-m", message)
        return self.git("rev-parse", "HEAD")

    def advance_base(self, relative: str, content: str) -> None:
        """Commit a change on `main` after the pull request branched off."""
        self.git("checkout", "-q", "-f", "-B", "base-advance", f"origin/{BASE_BRANCH}")
        self.write(relative, content)
        self.commit("base moves on")
        self.git("push", "-q", "origin", f"HEAD:refs/heads/{BASE_BRANCH}")
        self._moved_base = True
        self.git("checkout", "-q", "-f", PR_BRANCH)
        self.git("fetch", "-q", "origin")

    def gh_calls(self) -> list[str]:
        """Return the GitHub CLI calls recorded since the scenario started."""
        if not self.gh_log.is_file():
            return []
        return [
            line
            for line in self.gh_log.read_text(encoding="utf-8").splitlines()
            if line
        ]

    # --- jobs ------------------------------------------------------------------

    def pull_request_event(self, labels: tuple[str, ...] = ()) -> Event:
        """Return a `pull_request` event for the checked-out branch."""
        head = self.git("rev-parse", "HEAD")
        base = self.git("rev-parse", f"origin/{BASE_BRANCH}")
        payload: dict[str, Value] = {
            "action": "synchronize",
            "number": 1.0,
            "pull_request": {
                "number": 1.0,
                "title": "Acceptance probe",
                "draft": False,
                "labels": [{"name": label} for label in labels],
                "base": {"ref": BASE_BRANCH, "sha": base},
                "head": {"ref": PR_BRANCH, "sha": head},
            },
            "repository": {
                "full_name": "kishimin/tech-blog-wordcloud",
                "default_branch": BASE_BRANCH,
            },
        }
        return Event(
            name="pull_request",
            payload=payload,
            base_ref=BASE_BRANCH,
            head_ref=PR_BRANCH,
            ref="refs/pull/1/merge",
            sha=head,
        )

    def dispatch_event(self) -> Event:
        """Return a `workflow_dispatch` event on `main`."""
        head = self.git("rev-parse", "HEAD")
        payload: dict[str, Value] = {
            "inputs": {},
            "ref": f"refs/heads/{BASE_BRANCH}",
            "repository": {
                "full_name": "kishimin/tech-blog-wordcloud",
                "default_branch": BASE_BRANCH,
            },
        }
        return Event(
            name="workflow_dispatch",
            payload=payload,
            ref=f"refs/heads/{BASE_BRANCH}",
            sha=head,
        )

    def run_job(self, workflow: str, job_id: str, event: Event) -> JobResult:
        """Run one job of a workflow of the checked-out tree."""
        self._scenario += 1
        temp = self.temp / f"run-{self._scenario}"
        temp.mkdir(parents=True, exist_ok=True)
        workflow_file = self.work / ".github" / "workflows" / workflow
        runner = LocalRunner(self.work, workflow_file, event, self.environment(), temp)
        return runner.run(job_id)

    def run_workflow(self, workflow: str, event: Event) -> list[JobResult]:
        """Run every job of a workflow of the checked-out tree."""
        self._scenario += 1
        temp = self.temp / f"run-{self._scenario}"
        temp.mkdir(parents=True, exist_ok=True)
        workflow_file = self.work / ".github" / "workflows" / workflow
        runner = LocalRunner(self.work, workflow_file, event, self.environment(), temp)
        return [runner.run(job_id) for job_id in runner.jobs()]


def running_on_windows() -> bool:
    """Whether this process runs on Windows."""
    return sys.platform == "win32"
