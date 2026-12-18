"""Reproduce a GitHub Actions job of a workflow on this machine."""

# Why the acceptance test reproduces jobs instead of observing GitHub
# ---------------------------------------------------------------------
# The criteria of Issue #2 say "a pull request with X makes job Y fail". The
# tests must not reach GitHub (CLAUDE.md), so they observe the same thing
# locally: they read the committed workflow - the contract GitHub executes -
# and run job Y's steps the way the runner would, in a throwaway repository
# that holds the pull request's change. A job fails on GitHub when one of its
# steps fails without `continue-on-error`; the same rule decides it here.
#
# What is reproduced and what is not
# ----------------------------------
# - `run:` steps run as written, in order, with the runner's default shells,
#   `env:`, `if:`, `working-directory`, `continue-on-error`, `defaults.run`,
#   and the GITHUB_ENV, GITHUB_PATH, GITHUB_OUTPUT and GITHUB_STEP_SUMMARY
#   files. `${{ }}` expressions are evaluated by a small evaluator below that
#   implements the documented expression language (literals, contexts,
#   operators, object filters, and the built-in functions).
# - Local composite actions (`uses: ./...`) run their steps the same way.
# - Every other `uses:` step is taken to prepare the runner (checkout, tool
#   installation, caching), which README's setup replaces on this machine,
#   and is skipped. A check performed inside such an action is therefore not
#   reproduced: the checks have to be commands in `run:` steps, which is also
#   what lets README list them (Issue #2, README criteria).
# - Matrix jobs, containers, services and reusable workflows are reported as
#   unsupported rather than approximated: Issue #2 fixes the eight check-run
#   names, which a matrix would change.

# pyright: strict

from __future__ import annotations

import json
import math
import os
import platform
import re
import shlex
import shutil
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, cast

import yaml

if TYPE_CHECKING:
    from collections.abc import Callable

type Value = bool | float | str | list[Value] | dict[str, Value] | None

STEP_TIMEOUT_SECONDS = 3600
EXPRESSION = re.compile(r"\$\{\{(.*?)\}\}", re.DOTALL)
STATUS_FUNCTIONS = re.compile(
    r"\b(success|failure|always|cancelled)\s*\(",
    re.IGNORECASE,
)


class UnsupportedWorkflowError(Exception):
    """The workflow uses a feature this reproduction does not implement."""


# --- expression language


class _Filtered(list[Value]):
    """A list produced by an object filter (`*`); property access maps over it."""


_TOKEN = re.compile(
    r"""
    \s*(?:
      (?P<string>'(?:[^']|'')*')
    | (?P<number>-?(?:0x[0-9a-fA-F]+|\d+(?:\.\d+)?(?:[eE][+-]?\d+)?))
    | (?P<op>==|!=|<=|>=|&&|\|\||[<>!()\[\].,*])
    | (?P<name>[A-Za-z_][A-Za-z0-9_-]*)
    )
    """,
    re.VERBOSE,
)


def _tokenize(text: str) -> list[tuple[str, str]]:
    """Split an expression into (kind, text) tokens."""
    tokens: list[tuple[str, str]] = []
    position = 0
    stripped = text.rstrip()
    while position < len(stripped):
        match = _TOKEN.match(stripped, position)
        if match is None or match.end() == position:
            message = f"cannot read expression {text!r} at {position}"
            raise UnsupportedWorkflowError(message)
        kind = match.lastgroup
        if kind is not None:
            tokens.append((kind, match.group(kind)))
        position = match.end()
    return tokens


def to_number(value: Value) -> float:
    """Convert a value to a number as the expression language does."""
    if value is None or isinstance(value, (bool, float)):
        return float(value or 0)
    if not isinstance(value, str):
        return math.nan
    text = value.strip()
    try:
        if text.lower().startswith("0x"):
            return float(int(text, 16))
        return float(text) if text else 0.0
    except ValueError:
        return math.nan


def to_text(value: Value) -> str:
    """Convert a value to the string an expression inserts into text."""
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, float):
        return str(int(value)) if value.is_integer() else repr(value)
    if isinstance(value, str):
        return value
    return json.dumps(value, indent=2)


def is_truthy(value: Value) -> bool:
    """Return the truthiness of a value in the expression language."""
    if value is None:
        return False
    if isinstance(value, bool):
        return value
    if isinstance(value, float):
        return not (value == 0.0 or math.isnan(value))
    if isinstance(value, str):
        return value != ""
    return True


def _loose_equal(left: Value, right: Value) -> bool:
    """Compare two values with the expression language's coercion rules."""
    if isinstance(left, str) and isinstance(right, str):
        return left.casefold() == right.casefold()
    if isinstance(left, (list, dict)) or isinstance(right, (list, dict)):
        return left is right
    if type(left) is type(right) and not isinstance(left, float):
        return left == right
    return to_number(left) == to_number(right)


def _compare(left: Value, right: Value, operator: str) -> bool:
    """Order two values: strings case-insensitively, everything else as numbers."""
    if isinstance(left, str) and isinstance(right, str):
        texts = (left.casefold(), right.casefold())
        order = (texts[0] > texts[1]) - (texts[0] < texts[1])
    else:
        a, b = to_number(left), to_number(right)
        if math.isnan(a) or math.isnan(b):
            return False
        order = (a > b) - (a < b)
    results = {"<": order < 0, "<=": order <= 0, ">": order > 0, ">=": order >= 0}
    return results[operator]


def _property(value: Value, name: str) -> Value:
    """Read a property, case-insensitively, mapping over filtered lists."""
    if isinstance(value, _Filtered):
        mapped = _Filtered()
        for item in value:
            found = _property(item, name)
            if isinstance(found, _Filtered):
                mapped.extend(found)
            elif found is not None:
                mapped.append(found)
        return mapped
    if isinstance(value, dict):
        for key, item in value.items():
            if key.casefold() == name.casefold():
                return item
    return None


def _index(value: Value, key: Value) -> Value:
    """Read `value[key]`."""
    if isinstance(value, list) and not isinstance(value, _Filtered):
        number = to_number(key)
        if not math.isnan(number) and number.is_integer() and 0 <= number < len(value):
            return value[int(number)]
        return None
    return _property(value, to_text(key))


def _filter(value: Value) -> Value:
    """Apply the object filter `*`."""
    if isinstance(value, dict):
        return _Filtered(value.values())
    if isinstance(value, list):
        return _Filtered(value)
    return _Filtered()


def _contains(search: Value, item: Value) -> bool:
    if isinstance(search, list):
        return any(_loose_equal(element, item) for element in search)
    return to_text(item).casefold() in to_text(search).casefold()


def _format(template: Value, *arguments: Value) -> str:
    def replace(match: re.Match[str]) -> str:
        if match.group(0) == "{{":
            return "{"
        if match.group(0) == "}}":
            return "}"
        return to_text(arguments[int(match.group(1))])

    return re.sub(r"\{\{|\}\}|\{(\d+)\}", replace, to_text(template))


def _starts_with(text: Value, prefix: Value) -> bool:
    return to_text(text).casefold().startswith(to_text(prefix).casefold())


def _ends_with(text: Value, suffix: Value) -> bool:
    return to_text(text).casefold().endswith(to_text(suffix).casefold())


def _join(items: Value, separator: Value = ",") -> str:
    if isinstance(items, list):
        return to_text(separator).join(to_text(item) for item in items)
    return to_text(items)


def _to_json(item: Value) -> str:
    return json.dumps(item, indent=2)


def _hash_files(*_patterns: Value) -> str:
    # The cache keys that use hashFiles belong to skipped setup steps.
    return ""


def _from_json(text: Value) -> Value:
    loaded: object = json.loads(to_text(text))
    return _normalize(loaded)


def _normalize(loaded: object) -> Value:
    """Convert parsed JSON or YAML into expression values."""
    if loaded is None or isinstance(loaded, (bool, str)):
        return loaded
    if isinstance(loaded, (int, float)):
        return float(loaded)
    if isinstance(loaded, list):
        return [_normalize(item) for item in cast("list[object]", loaded)]
    if isinstance(loaded, dict):
        items = cast("dict[object, object]", loaded).items()
        return {str(key): _normalize(item) for key, item in items}
    return str(loaded)


class _Parser:
    """Recursive-descent evaluator of one expression."""

    def __init__(
        self,
        text: str,
        contexts: dict[str, Value],
        status: Callable[[str], bool],
    ) -> None:
        self.text = text
        self.tokens = _tokenize(text)
        self.position = 0
        self.contexts = contexts
        self.status = status

    def evaluate(self) -> Value:
        value = self._or()
        if self.position != len(self.tokens):
            message = f"unexpected text in expression {self.text!r}"
            raise UnsupportedWorkflowError(message)
        return value

    def _peek(self) -> tuple[str, str] | None:
        return self.tokens[self.position] if self.position < len(self.tokens) else None

    def _accept(self, *ops: str) -> str | None:
        token = self._peek()
        if token is not None and token[0] == "op" and token[1] in ops:
            self.position += 1
            return token[1]
        return None

    def _expect(self, op: str) -> None:
        if self._accept(op) is None:
            message = f"expected {op!r} in expression {self.text!r}"
            raise UnsupportedWorkflowError(message)

    def _or(self) -> Value:
        value = self._and()
        while self._accept("||") is not None:
            right = self._and()
            value = value if is_truthy(value) else right
        return value

    def _and(self) -> Value:
        value = self._equality()
        while self._accept("&&") is not None:
            right = self._equality()
            value = right if is_truthy(value) else value
        return value

    def _equality(self) -> Value:
        value = self._comparison()
        while (op := self._accept("==", "!=")) is not None:
            right = self._comparison()
            equal = _loose_equal(value, right)
            value = equal if op == "==" else not equal
        return value

    def _comparison(self) -> Value:
        value = self._unary()
        while (op := self._accept("<", "<=", ">", ">=")) is not None:
            value = _compare(value, self._unary(), op)
        return value

    def _unary(self) -> Value:
        if self._accept("!") is not None:
            return not is_truthy(self._unary())
        return self._postfix()

    def _postfix(self) -> Value:
        value = self._primary()
        while True:
            if self._accept(".") is not None:
                if self._accept("*") is not None:
                    value = _filter(value)
                    continue
                token = self._peek()
                if token is None or token[0] != "name":
                    message = f"expected a property name in {self.text!r}"
                    raise UnsupportedWorkflowError(message)
                self.position += 1
                value = _property(value, token[1])
            elif self._accept("[") is not None:
                if self._accept("*") is not None:
                    value = _filter(value)
                else:
                    value = _index(value, self._or())
                self._expect("]")
            else:
                return value

    def _primary(self) -> Value:
        token = self._peek()
        if token is None:
            message = f"incomplete expression {self.text!r}"
            raise UnsupportedWorkflowError(message)
        kind, text = token
        self.position += 1
        if kind == "string":
            return text[1:-1].replace("''", "'")
        if kind == "number":
            return to_number(text)
        if kind == "op" and text == "(":
            value = self._or()
            self._expect(")")
            return value
        if kind == "name":
            if self._accept("(") is not None:
                arguments: list[Value] = []
                if self._accept(")") is None:
                    arguments.append(self._or())
                    while self._accept(",") is not None:
                        arguments.append(self._or())
                    self._expect(")")
                return self._call(text, arguments)
            literals: dict[str, Value] = {"true": True, "false": False, "null": None}
            if text in literals:
                return literals[text]
            return _property(cast("Value", self.contexts), text)
        message = f"unexpected {text!r} in expression {self.text!r}"
        raise UnsupportedWorkflowError(message)

    def _call(self, name: str, arguments: list[Value]) -> Value:
        lowered = name.lower()
        if lowered in {"success", "failure", "always", "cancelled"}:
            return self.status(lowered)
        functions: dict[str, Callable[..., Value]] = {
            "contains": _contains,
            "startswith": _starts_with,
            "endswith": _ends_with,
            "format": _format,
            "join": _join,
            "tojson": _to_json,
            "fromjson": _from_json,
            "hashfiles": _hash_files,
        }
        if lowered not in functions:
            message = f"function {name}() is not supported"
            raise UnsupportedWorkflowError(message)
        return functions[lowered](*arguments)


def evaluate(
    text: str,
    contexts: dict[str, Value],
    status: Callable[[str], bool] | None = None,
) -> Value:
    """Evaluate one expression (without the `${{ }}` delimiters)."""

    def no_status(name: str) -> bool:
        message = f"{name}() is not available here"
        raise UnsupportedWorkflowError(message)

    return _Parser(text, contexts, status or no_status).evaluate()


def substitute(
    text: str,
    contexts: dict[str, Value],
    status: Callable[[str], bool] | None = None,
) -> str:
    """Replace every `${{ expression }}` in text with its value."""
    return EXPRESSION.sub(
        lambda match: to_text(evaluate(match.group(1), contexts, status)),
        text,
    )


def evaluate_condition(
    condition: object,
    contexts: dict[str, Value],
    status: Callable[[str], bool],
) -> bool:
    """Evaluate an `if:` value, adding the implicit `success() &&`."""
    if condition is None:
        return status("success")
    if isinstance(condition, bool):
        return condition and status("success")
    text = str(condition).strip()
    match = re.fullmatch(r"\$\{\{(.*)\}\}", text, re.DOTALL)
    if match is not None and "${{" not in match.group(1):
        text = match.group(1)
    elif "${{" in text:
        text = substitute(text, contexts, status)
        return is_truthy(text) and status("success")
    if STATUS_FUNCTIONS.search(text) is None:
        text = f"success() && ({text})"
    return is_truthy(evaluate(text, contexts, status))


def evaluate_flag(
    value: object,
    contexts: dict[str, Value],
    status: Callable[[str], bool],
) -> bool:
    """Evaluate a boolean setting such as `continue-on-error`."""
    if value is None:
        return False
    if isinstance(value, bool):
        return value
    text = substitute(str(value), contexts, status).strip()
    return text.lower() == "true"


# --- workflow files


def mapping(value: object) -> dict[str, object]:
    """Return a YAML mapping with string keys, or an empty one otherwise."""
    if not isinstance(value, dict):
        return {}
    items = cast("dict[object, object]", value)
    # YAML 1.1 reads the bare key `on` as the boolean true.
    return {("on" if key is True else str(key)): item for key, item in items.items()}


def sequence(value: object) -> list[object]:
    """Return a YAML sequence, or an empty one otherwise."""
    if not isinstance(value, list):
        return []
    return list(cast("list[object]", value))


def load_yaml(path: Path) -> dict[str, object]:
    """Load a YAML document as a mapping."""
    loaded: object = yaml.safe_load(path.read_text(encoding="utf-8"))
    return mapping(loaded)


def job_check_name(job_id: str, job: dict[str, object]) -> str:
    """Return the name GitHub gives the job's check run."""
    name = job.get("name")
    return job_id if name is None else str(name)


def run_lines(job: dict[str, object]) -> list[str]:
    """Return every line of every `run:` script of a job."""
    return [
        line
        for step in sequence(job.get("steps"))
        for line in str(mapping(step).get("run", "")).splitlines()
    ]


# --- the runner


@dataclass
class Event:
    """The event that triggers the workflow run."""

    name: str
    payload: dict[str, Value]
    base_ref: str = ""
    head_ref: str = ""
    ref: str = "refs/heads/main"
    sha: str = ""


@dataclass
class JobResult:
    """What the runner reports for a job."""

    conclusion: str
    log: str
    summary: str
    outputs: dict[str, str] = field(default_factory=dict[str, str])

    @property
    def failed(self) -> bool:
        """Whether the job's check run fails."""
        return self.conclusion == "failure"


def find_shell(name: str) -> str:
    """Locate a POSIX shell; on Windows prefer the one Git for Windows ships."""
    if sys.platform == "win32":
        git = shutil.which("git")
        if git is not None:
            for candidate in (
                Path(git).resolve().parents[1] / "bin" / f"{name}.exe",
                Path(git).resolve().parents[1] / "usr" / "bin" / f"{name}.exe",
            ):
                if candidate.is_file():
                    return str(candidate)
    found = shutil.which(name)
    if found is None:
        message = f"{name} is not available on PATH"
        raise UnsupportedWorkflowError(message)
    return found


def _shell_command(shell: object, script: Path) -> list[str]:
    """Return the runner's command line for a shell keyword or template."""
    script_path = script.as_posix()
    if shell is None:
        # The runner's default on Linux when `shell` is not given.
        return [find_shell("bash"), "-e", script_path]
    keyword = str(shell).strip()
    templates = {
        "bash": [find_shell("bash"), "--noprofile", "--norc", "-eo", "pipefail"],
        "sh": [find_shell("sh"), "-e"],
        "python": [sys.executable],
    }
    if keyword in templates:
        return [*templates[keyword], script_path]
    if "{0}" in keyword:
        parts = shlex.split(keyword)
        if parts and parts[0] in {"bash", "sh"}:
            parts[0] = find_shell(parts[0])
        return [part.replace("{0}", script_path) for part in parts]
    message = f"shell {keyword!r} is not supported"
    raise UnsupportedWorkflowError(message)


def _read_key_values(path: Path) -> dict[str, str]:
    """Parse a GITHUB_OUTPUT or GITHUB_ENV file, including heredoc values."""
    values: dict[str, str] = {}
    if not path.is_file():
        return values
    lines = path.read_text(encoding="utf-8").splitlines()
    index = 0
    while index < len(lines):
        line = lines[index]
        index += 1
        heredoc = re.fullmatch(r"([^=<]+)<<(.+)", line)
        if heredoc is not None:
            collected: list[str] = []
            while index < len(lines) and lines[index] != heredoc.group(2):
                collected.append(lines[index])
                index += 1
            index += 1
            values[heredoc.group(1)] = "\n".join(collected)
        elif "=" in line:
            key, value = line.split("=", 1)
            values[key] = value
    return values


@dataclass
class _JobState:
    """Mutable state of one job while its steps run."""

    workspace: Path
    temp: Path
    env: dict[str, str]
    contexts: dict[str, Value]
    path_prefix: list[str] = field(default_factory=list[str])
    failed: bool = False
    log: list[str] = field(default_factory=list[str])
    summary: list[str] = field(default_factory=list[str])
    counter: int = 0

    def status(self, name: str) -> bool:
        results = {
            "success": not self.failed,
            "failure": self.failed,
            "always": True,
            "cancelled": False,
        }
        return results[name]


def _string_env(
    values: object,
    contexts: dict[str, Value],
    status: Callable[[str], bool],
) -> dict[str, str]:
    """Evaluate an `env:` mapping into strings."""
    evaluated: dict[str, str] = {}
    for key, raw in mapping(values).items():
        if isinstance(raw, str):
            evaluated[key] = substitute(raw, contexts, status)
        else:
            evaluated[key] = to_text(_normalize(raw))
    return evaluated


class LocalRunner:
    """Run the jobs of one workflow file against a local checkout."""

    def __init__(
        self,
        workspace: Path,
        workflow_file: Path,
        event: Event,
        base_env: dict[str, str],
        temp: Path,
    ) -> None:
        """Load the workflow; `temp` receives the runner's per-job files."""
        self.workspace = workspace
        self.workflow_file = workflow_file
        self.workflow = load_yaml(workflow_file)
        self.event = event
        self.base_env = base_env
        self.temp = temp
        self.results: dict[str, JobResult] = {}

    def jobs(self) -> dict[str, dict[str, object]]:
        """Return the workflow's jobs by id."""
        return {
            job_id: mapping(job)
            for job_id, job in mapping(self.workflow.get("jobs")).items()
        }

    def run(self, job_id: str) -> JobResult:
        """Run a job, after the jobs it needs, and return its result."""
        if job_id in self.results:
            return self.results[job_id]
        jobs = self.jobs()
        if job_id not in jobs:
            message = f"{self.workflow_file.name} has no job {job_id}"
            raise UnsupportedWorkflowError(message)
        job = jobs[job_id]
        for key in ("strategy", "container", "services", "uses"):
            if key in job:
                message = f"job {job_id} uses `{key}`, which is not reproduced"
                raise UnsupportedWorkflowError(message)
        needs_value = job.get("needs")
        needs = (
            [str(needs_value)]
            if isinstance(needs_value, str)
            else [str(item) for item in sequence(needs_value)]
        )
        needs_context: dict[str, Value] = {}
        for need in needs:
            result = self.run(need)
            needs_context[need] = {
                "result": result.conclusion,
                "outputs": cast("Value", dict(result.outputs)),
            }
        result = self._run_job(job_id, job, needs_context)
        self.results[job_id] = result
        return result

    def job_condition_holds(self, job_id: str) -> bool:
        """Whether the job's `if:` lets it run, assuming the jobs it needs succeed."""
        job = self.jobs()[job_id]
        needs_value = job.get("needs")
        needs = (
            [str(needs_value)]
            if isinstance(needs_value, str)
            else [str(item) for item in sequence(needs_value)]
        )
        contexts: dict[str, Value] = {
            "github": self._github_context(job_id, self.temp / "event.json"),
            "needs": {need: {"result": "success", "outputs": {}} for need in needs},
            "vars": {},
            "inputs": _property(cast("Value", self.event.payload), "inputs") or {},
            "env": cast(
                "Value", _string_env(self.workflow.get("env"), {}, lambda _: True)
            ),
        }
        return evaluate_condition(
            job.get("if"),
            contexts,
            lambda name: name in {"success", "always"},
        )

    def _github_context(self, job_id: str, event_path: Path) -> dict[str, Value]:
        owner = "kishimin"
        return {
            "event_name": self.event.name,
            "event": cast("Value", self.event.payload),
            "event_path": event_path.as_posix(),
            "base_ref": self.event.base_ref,
            "head_ref": self.event.head_ref,
            "ref": self.event.ref,
            "ref_name": self.event.ref.rsplit("/", 1)[-1],
            "sha": self.event.sha,
            "repository": f"{owner}/tech-blog-wordcloud",
            "repository_owner": owner,
            "workspace": self.workspace.as_posix(),
            "workflow": str(self.workflow.get("name", self.workflow_file.name)),
            "job": job_id,
            "actor": owner,
            "run_id": "1",
            "run_number": "1",
            "run_attempt": "1",
            "server_url": "https://github.com",
            "api_url": "https://api.github.com",
            # No token: nothing in a reproduced job may reach GitHub.
            "token": "",
        }

    def _run_job(
        self,
        job_id: str,
        job: dict[str, object],
        needs: dict[str, Value],
    ) -> JobResult:
        job_temp = self.temp / f"{self.workflow_file.stem}-{job_id}"
        job_temp.mkdir(parents=True, exist_ok=True)
        event_path = job_temp / "event.json"
        event_path.write_text(json.dumps(self.event.payload), encoding="utf-8")
        runner_os = {"win32": "Windows", "darwin": "macOS"}.get(sys.platform, "Linux")
        contexts: dict[str, Value] = {
            "github": self._github_context(job_id, event_path),
            "runner": {
                "os": runner_os,
                "arch": "X64"
                if platform.machine().lower() in {"amd64", "x86_64"}
                else "ARM64",
                "temp": job_temp.as_posix(),
                "tool_cache": job_temp.as_posix(),
                "name": "local",
                "environment": "github-hosted",
            },
            "secrets": {"GITHUB_TOKEN": ""},
            "vars": {},
            "inputs": _property(cast("Value", self.event.payload), "inputs") or {},
            "needs": needs,
            "job": {"status": "success"},
            "steps": {},
            "env": {},
        }
        state = _JobState(self.workspace, job_temp, {}, contexts)

        def job_status(name: str) -> bool:
            if name == "success":
                return all(
                    _property(item, "result") == "success" for item in needs.values()
                )
            if name == "failure":
                return any(
                    _property(item, "result") == "failure" for item in needs.values()
                )
            return name == "always"

        workflow_env = _string_env(self.workflow.get("env"), contexts, job_status)
        contexts["env"] = cast("Value", dict(workflow_env))
        if not evaluate_condition(job.get("if"), contexts, job_status):
            return JobResult("skipped", f"job {job_id} skipped by its if:", "")
        job_env = _string_env(job.get("env"), contexts, job_status)
        state.env = {**workflow_env, **job_env}
        contexts["env"] = cast("Value", dict(state.env))
        state.env.update(
            self._default_variables(job_id, job_temp, event_path, runner_os)
        )
        defaults = mapping(mapping(job.get("defaults")).get("run")) or mapping(
            mapping(self.workflow.get("defaults")).get("run"),
        )
        steps_context: dict[str, Value] = {}
        contexts["steps"] = steps_context
        for raw_step in sequence(job.get("steps")):
            self._run_step(mapping(raw_step), state, steps_context, defaults)
        outputs = {
            key: substitute(str(value), contexts, state.status)
            for key, value in mapping(job.get("outputs")).items()
        }
        conclusion = "failure" if state.failed else "success"
        continue_on_error = job.get("continue-on-error")
        if state.failed and evaluate_flag(continue_on_error, contexts, state.status):
            # Treated as passing: a job allowed to fail cannot block a merge.
            conclusion = "success"
        return JobResult(
            conclusion, "\n".join(state.log), "\n".join(state.summary), outputs
        )

    def _default_variables(
        self,
        job_id: str,
        job_temp: Path,
        event_path: Path,
        runner_os: str,
    ) -> dict[str, str]:
        github = self._github_context(job_id, event_path)
        variables = {
            "CI": "true",
            "GITHUB_ACTIONS": "true",
            "RUNNER_OS": runner_os,
            "RUNNER_TEMP": job_temp.as_posix(),
            "RUNNER_TOOL_CACHE": job_temp.as_posix(),
        }
        for key in (
            "event_name",
            "event_path",
            "base_ref",
            "head_ref",
            "ref",
            "ref_name",
            "sha",
            "repository",
            "repository_owner",
            "workspace",
            "workflow",
            "job",
            "actor",
            "run_id",
            "run_number",
            "run_attempt",
            "server_url",
            "api_url",
        ):
            variables[f"GITHUB_{key.upper()}"] = to_text(github[key])
        return variables

    def _run_step(
        self,
        step: dict[str, object],
        state: _JobState,
        steps_context: dict[str, Value],
        defaults: dict[str, object],
    ) -> None:
        state.counter += 1
        contexts = state.contexts
        step_id = str(step.get("id", f"__step{state.counter}"))
        label = str(step.get("name") or step.get("run") or step.get("uses") or step_id)
        step_env = {
            **state.env,
            **_string_env(
                step.get("env"),
                {**contexts, "env": cast("Value", dict(state.env))},
                state.status,
            ),
        }
        step_contexts = {**contexts, "env": cast("Value", dict(step_env))}
        if not evaluate_condition(step.get("if"), step_contexts, state.status):
            state.log.append(f"##[skipped] {label}")
            steps_context[step_id] = {
                "outputs": {},
                "outcome": "skipped",
                "conclusion": "skipped",
            }
            return
        outputs: dict[str, str] = {}
        if "run" in step:
            succeeded, outputs = self._run_script(
                step, state, step_env, step_contexts, defaults
            )
        elif str(step.get("uses", "")).startswith("./"):
            succeeded = self._run_composite(step, state, step_env, step_contexts)
        else:
            state.log.append(f"##[setup skipped] {label}")
            succeeded = True
        outcome = "success" if succeeded else "failure"
        conclusion = outcome
        allowed = step.get("continue-on-error")
        if not succeeded and evaluate_flag(allowed, step_contexts, state.status):
            conclusion = "success"
        if conclusion == "failure":
            state.failed = True
        steps_context[step_id] = {
            "outputs": cast("Value", dict(outputs)),
            "outcome": outcome,
            "conclusion": conclusion,
        }

    def _run_script(
        self,
        step: dict[str, object],
        state: _JobState,
        step_env: dict[str, str],
        contexts: dict[str, Value],
        defaults: dict[str, object],
    ) -> tuple[bool, dict[str, str]]:
        script = substitute(str(step["run"]), contexts, state.status)
        directory = step.get("working-directory", defaults.get("working-directory"))
        cwd = state.workspace
        if directory is not None:
            cwd = state.workspace / substitute(str(directory), contexts, state.status)
        shell = step.get("shell", defaults.get("shell"))
        suffix = ".py" if shell == "python" else ".sh"
        script_path = state.temp / f"step-{state.counter}{suffix}"
        script_path.write_text(script, encoding="utf-8", newline="\n")
        files = {
            name: state.temp / f"{name.lower()}-{state.counter}"
            for name in (
                "GITHUB_OUTPUT",
                "GITHUB_ENV",
                "GITHUB_PATH",
                "GITHUB_STEP_SUMMARY",
            )
        }
        for path in files.values():
            path.write_text("", encoding="utf-8")
        env = {**self.base_env, **step_env}
        env.update({name: path.as_posix() for name, path in files.items()})
        if state.path_prefix:
            env["PATH"] = os.pathsep.join([*state.path_prefix, env.get("PATH", "")])
        command = _shell_command(shell, script_path)
        state.log.append(f"##[step] {step.get('name') or script.splitlines()[0]}")
        completed = subprocess.run(  # noqa: S603 -- the command is the workflow's own step
            command,
            cwd=cwd,
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=STEP_TIMEOUT_SECONDS,
            check=False,
        )
        state.log.append(completed.stdout)
        state.log.append(f"##[exit] {completed.returncode}")
        state.env.update(_read_key_values(files["GITHUB_ENV"]))
        new_paths = files["GITHUB_PATH"].read_text(encoding="utf-8").splitlines()
        state.path_prefix = [
            line for line in reversed(new_paths) if line
        ] + state.path_prefix
        state.summary.append(files["GITHUB_STEP_SUMMARY"].read_text(encoding="utf-8"))
        return completed.returncode == 0, _read_key_values(files["GITHUB_OUTPUT"])

    def _run_composite(
        self,
        step: dict[str, object],
        state: _JobState,
        step_env: dict[str, str],
        contexts: dict[str, Value],
    ) -> bool:
        uses = str(step["uses"])
        directory = state.workspace / uses
        action_file = next(
            (
                directory / name
                for name in ("action.yml", "action.yaml")
                if (directory / name).is_file()
            ),
            None,
        )
        if action_file is None:
            message = f"local action {uses} has no action.yml"
            raise UnsupportedWorkflowError(message)
        action = load_yaml(action_file)
        runs = mapping(action.get("runs"))
        if runs.get("using") != "composite":
            message = f"local action {uses} is not a composite action"
            raise UnsupportedWorkflowError(message)
        inputs: dict[str, Value] = {
            key: to_text(_normalize(mapping(spec).get("default")))
            for key, spec in mapping(action.get("inputs")).items()
        }
        for key, raw in mapping(step.get("with")).items():
            inputs[key] = (
                substitute(raw, contexts, state.status)
                if isinstance(raw, str)
                else to_text(_normalize(raw))
            )
        nested = _JobState(
            state.workspace,
            state.temp,
            dict(step_env),
            {**contexts, "inputs": cast("Value", inputs), "steps": {}},
            list(state.path_prefix),
            log=state.log,
            summary=state.summary,
            counter=state.counter * 100,
        )
        nested_steps: dict[str, Value] = {}
        nested.contexts["steps"] = nested_steps
        for raw_step in sequence(runs.get("steps")):
            self._run_step(mapping(raw_step), nested, nested_steps, {})
        state.env.update(
            {
                k: v
                for k, v in nested.env.items()
                if k not in step_env or step_env[k] != v
            }
        )
        state.path_prefix = nested.path_prefix
        return not nested.failed
