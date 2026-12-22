"""Run the one job of a workflow on this machine, with its time limits."""

# local_actions.py reproduces the checks of a pull request. The job of analyze.yml
# depends on more of what the runner does, so it has a reproduction of its own, which
# shares that module's evaluator of `${{ }}` expressions:
#
# - `timeout-minutes`. No time is spent waiting for it: when a program the test holds
#   back reports that it hangs, the time is taken to have run out. A step whose limit
#   is shorter than that of the job then fails. Otherwise the limit of the job ends
#   it first, which cancels the job, and only steps with `always()` or `cancelled()`
#   still run. Inside a composite action only the limit of the step that uses it
#   counts: GitHub has no `timeout-minutes` for the steps of an action.
# - `job.status`, and the outputs of composite actions.
# - The log as GitHub shows it. Before the output of a step it prints the script and
#   the environment with every expression filled in, so a value handed over in `env:`
#   is in the log although no command prints it. What `::add-mask::` names is replaced
#   from then on, and the line itself is not shown.
# - The runner is Linux, as `runs-on: ubuntu-latest` is, also where the test runs on
#   Windows.
#
# The evaluator of local_actions.py evaluates both sides of `&&` and `||`, where
# GitHub stops after the left one. Short-circuiting here would mean a second parser
# beside that one; analyze_stage.py's callers state it as an assumption instead.
#
# `run:` steps and local composite actions are run. Any other `uses:` prepares the
# runner and is skipped, except that the files of the repository are only there after
# `actions/checkout`. A request made inside such an action is not seen.

# pyright: strict

from __future__ import annotations

import os
import re
import shlex
import shutil
import signal
import subprocess
import sys
import time
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, cast

from acceptance.local_actions import (
    UnsupportedWorkflowError,
    evaluate_condition,
    evaluate_flag,
    find_shell,
    load_yaml,
    mapping,
    sequence,
    substitute,
)

if TYPE_CHECKING:
    from collections.abc import Mapping
    from pathlib import Path
    from threading import Event

    from acceptance.local_actions import Value

SUCCESS = "success"
FAILURE = "failure"
CANCELLED = "cancelled"
SKIPPED = "skipped"

POLL_SECONDS = 0.01
# What GitHub allows a job that does not say.
DEFAULT_JOB_MINUTES = 360
# Only a program that neither ends nor reports that it hangs gets this far.
STUCK_AFTER_SECONDS = 120
MASK = re.compile(r"\s*::add-mask::(.*)")
_FILES = ("GITHUB_OUTPUT", "GITHUB_ENV", "GITHUB_PATH", "GITHUB_STEP_SUMMARY")


@dataclass
class StepRun:
    """What became of one step."""

    label: str
    # The `timeout-minutes` in force: the step's, or that of the step that uses the
    # composite action it belongs to.
    limit: float | None
    outcome: str = SKIPPED
    # What GitHub prints before it runs the step: the script, and the environment.
    script: str = ""
    environment: str = ""
    output: str = ""
    summary: str = ""

    @property
    def log(self) -> str:
        """Everything a reader of the run can see of this step."""
        return "\n".join(
            [
                f"##[group]{self.label}",
                self.script,
                self.environment,
                self.output,
                self.summary,
                f"##[{self.outcome}]",
            ]
        )


@dataclass
class JobRun:
    """What became of the job."""

    conclusion: str
    steps: list[StepRun]

    @property
    def log(self) -> str:
        """Everything a reader of the run can see."""
        return "\n".join([*(step.log for step in self.steps), self.conclusion])


@dataclass(frozen=True)
class Machine:
    """The machine the job runs on, and how the test follows it."""

    # The repository, and an empty directory for the files of the runner.
    checkout: Path
    temp: Path
    environment: Mapping[str, str]
    python: Path
    # Set when a program hangs, and set by the job once it has ended that program.
    hanging: Event
    ended: Event
    # Receives each step when it starts, among what the test records itself.
    events: list[object]


@dataclass
class _Scope:
    """The job, or a composite action inside it."""

    env: dict[str, str]
    github: dict[str, Value]
    inputs: dict[str, Value] = field(default_factory=dict[str, "Value"])
    defaults: dict[str, object] = field(default_factory=dict[str, object])
    steps: dict[str, Value] = field(default_factory=dict[str, "Value"])
    failed: bool = False


class _MissingDelimiterError(Exception):
    """A step wrote a value of several lines without the line that ends it."""


@dataclass
class _Outcome:
    """How a step ended, before `continue-on-error`."""

    succeeded: bool
    outputs: dict[str, str] = field(default_factory=dict[str, str])


def _plain(value: object) -> str:
    """Write a YAML scalar the way it reaches an environment variable."""
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    return str(value)


def _read_assignments(path: Path) -> dict[str, str]:
    """Read what a step wrote to GITHUB_OUTPUT or GITHUB_ENV."""
    values: dict[str, str] = {}
    lines = path.read_text(encoding="utf-8").splitlines()
    while lines:
        line = lines.pop(0)
        several = re.fullmatch(r"([^=]+?)<<(.+)", line)
        if several is not None:
            name, end = several.groups()
            if end not in lines:
                message = f"Matching delimiter not found '{end}'"
                raise _MissingDelimiterError(message)
            length = lines.index(end)
            values[name] = "\n".join(lines[:length])
            del lines[: length + 1]
        elif "=" in line:
            name, _, values[name] = line.partition("=")
    return values


def _minutes(value: object) -> float:
    """Read a `timeout-minutes`."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        message = f"timeout-minutes {value!r} is not a number"
        raise UnsupportedWorkflowError(message)
    return float(value)


def _end(process: subprocess.Popen[bytes]) -> None:
    """End a step with everything it started."""
    if sys.platform == "win32":
        subprocess.run(  # noqa: S603 -- the number of a process this module started
            ["taskkill", "/T", "/F", "/PID", str(process.pid)],  # noqa: S607 -- a part of Windows
            capture_output=True,
            check=False,
        )
    else:
        os.killpg(process.pid, signal.SIGKILL)


class TimedJob:
    """The only job of a workflow, ready to be run once."""

    def __init__(
        self,
        workflow: dict[str, object],
        github: dict[str, Value],
        machine: Machine,
    ) -> None:
        """Take the workflow as loaded, and the `github` context without its paths."""
        self._workflow = workflow
        self._github = github
        self._machine = machine
        self._workspace = machine.temp / "empty-workspace"
        self._workspace.mkdir()
        self._exported: dict[str, str] = {}
        self._paths: list[str] = []
        self._masks: list[str] = []
        self._records: list[StepRun] = []
        # Set when the limit of the job ran out, which cancels it.
        self._cancelled = False
        self._job_failed = False
        self._job_minutes: float = DEFAULT_JOB_MINUTES

    def run(self) -> JobRun:
        """Run the job and return what became of it."""
        jobs = mapping(self._workflow.get("jobs"))
        assert len(jobs) == 1, f"the run is one job from claim to finish: {list(jobs)}"
        ((job_id, raw_job),) = jobs.items()
        job = mapping(raw_job)
        for key in ("strategy", "container", "services", "uses", "needs"):
            if key in job:
                message = f"job {job_id} uses `{key}`, which is not reproduced"
                raise UnsupportedWorkflowError(message)
        self._github["job"] = job_id
        if "timeout-minutes" in job:
            self._job_minutes = _minutes(job["timeout-minutes"])
        scope = _Scope({}, self._github)
        for level in (self._workflow, job):
            scope.env.update(self._texts(level.get("env"), scope, scope.env))
            scope.defaults.update(mapping(mapping(level.get("defaults")).get("run")))
        if not self._holds(job.get("if"), scope, scope.env):
            return JobRun(SKIPPED, [])
        for step in sequence(job.get("steps")):
            step = mapping(step)  # noqa: PLW2901 -- the same step, as a mapping
            limit = step.get("timeout-minutes")
            self._step(step, scope, None if limit is None else _minutes(limit))
            self._job_failed = scope.failed
        conclusion = self._status()
        if conclusion == FAILURE and evaluate_flag(
            job.get("continue-on-error"),
            self._contexts(scope, scope.env),
            lambda name: self._function(name, scope),
        ):
            conclusion = SUCCESS
        return JobRun(conclusion, self._records)

    # --- expressions

    def _status(self) -> str:
        if self._cancelled:
            return CANCELLED
        return FAILURE if self._job_failed else SUCCESS

    def _function(self, name: str, scope: _Scope) -> bool:
        return {
            "success": not scope.failed and not self._cancelled,
            "failure": scope.failed and not self._cancelled,
            "cancelled": self._cancelled,
            "always": True,
        }[name]

    def _contexts(self, scope: _Scope, env: dict[str, str]) -> dict[str, Value]:
        return {
            "github": {**scope.github, "workspace": self._workspace.as_posix()},
            "env": cast("Value", env),
            "job": {"status": self._status()},
            "steps": scope.steps,
            "inputs": scope.inputs,
            "runner": {
                "os": "Linux",
                "temp": self._machine.temp.as_posix(),
                "environment": "github-hosted",
            },
            "vars": {},
            "secrets": {},
        }

    def _text(self, value: object, scope: _Scope, env: dict[str, str]) -> str:
        if not isinstance(value, str):
            return _plain(value)
        return substitute(
            value,
            self._contexts(scope, env),
            lambda name: self._function(name, scope),
        )

    def _texts(
        self, values: object, scope: _Scope, env: dict[str, str]
    ) -> dict[str, str]:
        return {
            name: self._text(value, scope, env)
            for name, value in mapping(values).items()
        }

    def _holds(self, condition: object, scope: _Scope, env: dict[str, str]) -> bool:
        return evaluate_condition(
            condition,
            self._contexts(scope, env),
            lambda name: self._function(name, scope),
        )

    # --- steps

    def _step(
        self,
        step: dict[str, object],
        scope: _Scope,
        limit: float | None,
        *,
        inside: bool = False,
    ) -> None:
        step_id = str(step.get("id", f"__{len(self._records)}"))
        first = str(step.get("run") or step.get("uses")).strip().splitlines()[0]
        record = StepRun(str(step.get("name") or first), limit)
        self._records.append(record)
        self._machine.events.append(record)
        env = {**scope.env, **self._exported}
        env.update(self._texts(step.get("env"), scope, env))
        if not self._holds(step.get("if"), scope, env):
            scope.steps[step_id] = {
                "outputs": {},
                "outcome": SKIPPED,
                "conclusion": SKIPPED,
            }
            return
        record.environment = self._shown(
            "\n".join(f"  {name}: {value}" for name, value in env.items())
        )
        if "run" in step and inside and "shell" not in step:
            # GitHub does not load such an action at all.
            record.output = "Required property is missing: shell"
            outcome = _Outcome(succeeded=False)
        elif "run" in step:
            outcome = self._script(step, scope, env, record)
        elif str(step.get("uses")).startswith("./"):
            outcome = self._composite(step, scope, env, record)
        else:
            outcome = self._setup(step, scope, env, record)
        record.outcome = SUCCESS if outcome.succeeded else FAILURE
        allowed = evaluate_flag(
            step.get("continue-on-error"),
            self._contexts(scope, env),
            lambda name: self._function(name, scope),
        )
        succeeded = outcome.succeeded or allowed
        scope.failed = scope.failed or not succeeded
        scope.steps[step_id] = {
            "outputs": cast("Value", outcome.outputs),
            "outcome": record.outcome,
            "conclusion": SUCCESS if succeeded else FAILURE,
        }

    def _setup(
        self,
        step: dict[str, object],
        scope: _Scope,
        env: dict[str, str],
        record: StepRun,
    ) -> _Outcome:
        given = self._texts(step.get("with"), scope, env)
        record.script = self._shown(
            "\n".join(f"  {name}: {value}" for name, value in given.items())
        )
        if str(step.get("uses")).lower().startswith("actions/checkout@"):
            if "path" in given:
                message = "a checkout to another path is not reproduced"
                raise UnsupportedWorkflowError(message)
            self._workspace = self._machine.checkout
        return _Outcome(succeeded=True)

    def _composite(
        self,
        step: dict[str, object],
        scope: _Scope,
        env: dict[str, str],
        record: StepRun,
    ) -> _Outcome:
        directory = self._workspace / str(step["uses"])
        files = [directory / name for name in ("action.yml", "action.yaml")]
        found = next((file for file in files if file.is_file()), None)
        if found is None:
            record.output = f"{step['uses']} has no action.yml here"
            return _Outcome(succeeded=False)
        action = load_yaml(found)
        runs = mapping(action.get("runs"))
        if runs.get("using") != "composite":
            message = f"{step['uses']} is not a composite action"
            raise UnsupportedWorkflowError(message)
        inputs = {
            name: self._text(mapping(declared).get("default"), scope, env)
            for name, declared in mapping(action.get("inputs")).items()
        }
        inputs.update(self._texts(step.get("with"), scope, env))
        record.script = self._shown(
            "\n".join(f"  {name}: {value}" for name, value in inputs.items())
        )
        within = _Scope(
            env,
            {**scope.github, "action_path": directory.as_posix()},
            cast("dict[str, Value]", inputs),
        )
        limit = record.limit
        for inner in sequence(runs.get("steps")):
            hung = self._machine.ended.is_set()
            self._step(mapping(inner), within, limit, inside=True)
            if self._machine.ended.is_set() and not hung and self._ends_step(limit):
                # The time of the action as a whole has run out. When that of the job
                # has, the steps with `always()` still run.
                break
        outputs = {
            name: self._text(mapping(declared).get("value"), within, env)
            for name, declared in mapping(action.get("outputs")).items()
        }
        return _Outcome(not within.failed, outputs)

    def _script(
        self,
        step: dict[str, object],
        scope: _Scope,
        env: dict[str, str],
        record: StepRun,
    ) -> _Outcome:
        number = len(self._records)
        script = self._text(step["run"], scope, env)
        record.script = self._shown(script)
        shell = step.get("shell", scope.defaults.get("shell"))
        suffix = {"python": ".py", "pwsh": ".ps1", "powershell": ".ps1"}
        path = self._machine.temp / f"step-{number}{suffix.get(str(shell), '.sh')}"
        path.write_text(script, encoding="utf-8", newline="\n")
        files = {
            name: self._machine.temp / f"{name.lower()}-{number}" for name in _FILES
        }
        for file in files.values():
            file.touch()
        variables = {
            **self._machine.environment,
            **self._runner_variables(scope),
            **env,
            **{name: file.as_posix() for name, file in files.items()},
        }
        variables["PATH"] = os.pathsep.join([*self._paths, variables["PATH"]])
        directory = step.get(
            "working-directory", scope.defaults.get("working-directory")
        )
        code, output = self._execute(
            self._command(shell, path, variables["PATH"]),
            self._workspace / self._text(directory, scope, env),
            variables,
            record,
        )
        record.output = self._written(output)
        record.summary = self._shown(
            files["GITHUB_STEP_SUMMARY"].read_text(encoding="utf-8")
        )
        try:
            self._exported.update(_read_assignments(files["GITHUB_ENV"]))
            outputs = _read_assignments(files["GITHUB_OUTPUT"])
        except _MissingDelimiterError as error:
            record.output = f"{record.output}\n##[error]{error}"
            return _Outcome(succeeded=False)
        added = files["GITHUB_PATH"].read_text(encoding="utf-8").split("\n")
        self._paths = [*reversed([line for line in added if line]), *self._paths]
        return _Outcome(code == 0, outputs)

    def _runner_variables(self, scope: _Scope) -> dict[str, str]:
        github = {**scope.github, "workspace": self._workspace.as_posix()}
        named = {
            f"GITHUB_{name.upper()}": value
            for name, value in github.items()
            if isinstance(value, str) and name != "token"
        }
        return {
            **named,
            "CI": "true",
            "GITHUB_ACTIONS": "true",
            "RUNNER_OS": "Linux",
            "RUNNER_TEMP": self._machine.temp.as_posix(),
            "RUNNER_ENVIRONMENT": "github-hosted",
        }

    def _command(self, shell: object, script: Path, path: str) -> list[str]:
        """Return the command line the runner documents for the shell."""
        templates = {
            None: "bash -e {0}",
            "bash": "bash --noprofile --norc -eo pipefail {0}",
            "sh": "sh -e {0}",
            "python": "python {0}",
            "pwsh": "pwsh -command \". '{0}'\"",
            "powershell": "pwsh -command \". '{0}'\"",
        }
        keyword = None if shell is None else str(shell)
        template = templates.get(keyword, str(keyword))
        if "{0}" not in template:
            message = f"shell {keyword!r} is not reproduced"
            raise UnsupportedWorkflowError(message)
        words = shlex.split(template)
        if words[0] in {"bash", "sh"}:
            words[0] = find_shell(words[0])
        elif words[0] in {"python", "python3"}:
            words[0] = str(self._machine.python)
        else:
            words[0] = shutil.which(words[0], path=path) or words[0]
        return [word.replace("{0}", script.as_posix()) for word in words]

    def _execute(
        self,
        command: list[str],
        directory: Path,
        env: dict[str, str],
        record: StepRun,
    ) -> tuple[int, str]:
        machine = self._machine
        # Not a pipe: a program that outlives the step would keep it open.
        output = machine.temp / f"output-{len(self._records)}"
        with output.open("wb") as stream:
            process = subprocess.Popen(  # noqa: S603 -- the workflow's own step
                command,
                cwd=directory,
                env=env,
                stdin=subprocess.DEVNULL,
                stdout=stream,
                stderr=subprocess.STDOUT,
                start_new_session=True,
            )
            stuck_at = time.monotonic() + STUCK_AFTER_SECONDS
            while process.poll() is None:
                if machine.hanging.wait(POLL_SECONDS) and not machine.ended.is_set():
                    _end(process)
                    machine.ended.set()
                    process.wait()
                    machine.hanging.clear()
                    self._cancelled = not self._ends_step(record.limit)
                    return 1, output.read_text(encoding="utf-8", errors="replace")
                if time.monotonic() > stuck_at:
                    _end(process)
                    process.wait()
                    written = output.read_text(encoding="utf-8", errors="replace")
                    message = f"{record.label!r} did not end:\n{written}"
                    raise AssertionError(message)
        return process.returncode, output.read_text(encoding="utf-8", errors="replace")

    def _ends_step(self, limit: float | None) -> bool:
        """Whether the step's own limit runs out before that of the job."""
        # The steps before it take time too, which only shortens what the job has
        # left: a limit as long as the job's never ends the step first.
        return limit is not None and limit < self._job_minutes

    def _shown(self, text: str) -> str:
        """Return the text as the log has it."""
        for value in self._masks:
            text = text.replace(value, "***")
        return text

    def _written(self, output: str) -> str:
        """Return the output of a step as the log has it, and learn its masks."""
        shown: list[str] = []
        for line in output.splitlines():
            mask = MASK.fullmatch(line)
            if mask is None:
                shown.append(self._shown(line))
            elif mask.group(1).strip():
                self._masks.append(mask.group(1).strip())
        return "\n".join(shown)
