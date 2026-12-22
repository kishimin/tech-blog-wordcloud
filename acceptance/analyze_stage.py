"""Runs the job of analyze.yml in a throwaway copy of this repository."""

# The job talks to the address in the `env:` of the workflow. The copy that is run
# has the address of the published Worker replaced there, and nowhere else, by that of
# a server on this machine: a request to an address written in another place fails,
# because the sandbox closes the way out.

# pyright: strict

from __future__ import annotations

import itertools
import os
import shutil
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, cast

from acceptance.local_actions import load_yaml, mapping, sequence
from acceptance.sandbox_repository import ROOT, Sandbox
from acceptance.timed_job import JobRun, Machine, StepRun, TimedJob
from acceptance.uv_stand_in import (
    IMPORT_PATH,
    ORIGIN,
    PROJECT_PYTHON,
    SYSTEM_PYTHON,
)
from acceptance.worker_on_loopback import LoopbackWorker, Scenario, serve

if TYPE_CHECKING:
    from acceptance.local_actions import Value

WORKFLOW = Path(".github") / "workflows" / "analyze.yml"
# docs/design.md 8.
WORKER_URL = "https://tech-blog-wordcloud.kishimin.workers.dev"
REPOSITORY = "kishimin/tech-blog-wordcloud"
# Each run of the job has a number of its own, as on GitHub.
FIRST_RUN_NUMBER = 8675309

type Permissions = dict[str, str] | None


def load_workflow(root: Path = ROOT) -> dict[str, object]:
    """Load analyze.yml, which has to exist."""
    path = root / WORKFLOW
    assert path.is_file(), f"{WORKFLOW.as_posix()} does not exist"
    return load_yaml(path)


def jobs_of(workflow: dict[str, object]) -> list[dict[str, object]]:
    """Return the jobs of a workflow."""
    jobs = [mapping(job) for job in mapping(workflow.get("jobs")).values()]
    assert jobs, "analyze.yml has no job"
    return jobs


def environments(workflow: dict[str, object]) -> list[dict[str, object]]:
    """Return the `env:` of the workflow, of its jobs, and of their steps."""
    holders = [workflow]
    for job in jobs_of(workflow):
        holders += [job, *(mapping(step) for step in sequence(job.get("steps")))]
    return [mapping(holder.get("env")) for holder in holders if "env" in holder]


def granted(level: dict[str, object]) -> Permissions:
    """Return what a workflow or a job grants, or None when it does not say."""
    if "permissions" not in level:
        return None
    value = level["permissions"]
    if isinstance(value, str):
        # `read-all` and `write-all`.
        return {"*": value}
    return {
        name: str(access) for name, access in mapping(value).items() if access != "none"
    }


def _with_worker_at(value: object, origin: str) -> object:
    """Replace the address of the Worker in every `env:` of a loaded workflow."""
    if isinstance(value, list):
        items = sequence(cast("object", value))
        return [_with_worker_at(item, origin) for item in items]
    if not isinstance(value, dict):
        return value
    replaced: dict[str, object] = {}
    for name, item in mapping(cast("object", value)).items():
        if name == "env":
            replaced[name] = {
                variable: text.replace(WORKER_URL, origin)
                if isinstance(text, str)
                else text
                for variable, text in mapping(item).items()
            }
        else:
            replaced[name] = _with_worker_at(item, origin)
    return replaced


@dataclass(frozen=True)
class Performance:
    """One run of the job, and everything the other sides saw of it."""

    job: JobRun
    worker: LoopbackWorker
    # The page of this run on GitHub.
    run_url: str

    def step_of(self, event: object) -> StepRun:
        """Return the step during which something happened."""
        events = self.worker.events
        before = events[: next(i for i, item in enumerate(events) if item is event)]
        return next(item for item in reversed(before) if isinstance(item, StepRun))


class Stage:
    """The throwaway repository, and the runs of the job made in it."""

    def __init__(self, directory: Path) -> None:
        """Copy nothing yet: without a workflow there is nothing to run."""
        self._directory = directory
        self._sandbox: Sandbox | None = None
        self._performances: dict[Scenario, Performance] = {}
        self._run_numbers = itertools.count(FIRST_RUN_NUMBER)

    def play(self, scenario: Scenario) -> Performance:
        """Run the job of analyze.yml once in this scenario, and not again."""
        load_workflow()
        if scenario not in self._performances:
            sandbox = self._prepared()
            workflow = load_workflow(sandbox.work)
            self._performances[scenario] = self.perform(scenario, workflow)
        return self._performances[scenario]

    def _prepared(self) -> Sandbox:
        if self._sandbox is None:
            self._sandbox = self._prepare()
        return self._sandbox

    def _prepare(self) -> Sandbox:
        sandbox = Sandbox(self._directory)
        sandbox.create()
        # The stand-in needs the standard library only, and Python starts faster
        # without looking for anything else.
        python = _system_python().as_posix()
        stand_in = (ROOT / "acceptance" / "uv_stand_in.py").as_posix()
        programs = {"uv": f'exec "{python}" -I -S "{stand_in}" "$@"'}
        # The runner's own Python has none of the packages of the project.
        for name in ("python", "python3"):
            programs[name] = f'exec "{_system_python().as_posix()}" "$@"'
        jq = shutil.which("jq")
        if sys.platform == "win32" and jq is not None:
            # On Windows alone, jq ends its lines with CR LF unless told not to.
            programs["jq"] = f'exec "{Path(jq).as_posix()}" --binary "$@"'
        for name, command in programs.items():
            program = sandbox.stub_bin / name
            program.write_text(
                f"#!/bin/sh\n{command}\n", encoding="utf-8", newline="\n"
            )
            program.chmod(0o755)
        site = self._directory / "site"
        site.mkdir()
        # Python imports this module by itself when it starts.
        (site / "sitecustomize.py").write_text(
            "from acceptance.media_on_loopback import install\n\ninstall()\n",
            encoding="utf-8",
        )
        return sandbox

    def perform(self, scenario: Scenario, loaded: dict[str, object]) -> Performance:
        """Run the job of a loaded workflow in this scenario."""
        sandbox = self._prepared()
        # Every run starts on a new machine. A directory of its own even when an
        # earlier run ended in an error, which would otherwise hide what follows.
        sandbox.git("clean", "-q", "-ffdx")
        temp = Path(tempfile.mkdtemp(prefix="performance-", dir=sandbox.temp))
        run_number = str(next(self._run_numbers))
        with serve(scenario) as worker:
            workflow = mapping(_with_worker_at(loaded, worker.origin))
            # TimedJob refuses a workflow of several jobs, with the reason.
            jobs: list[object] = [*mapping(workflow.get("jobs")).values()]
            own = granted(mapping(jobs[0] if jobs else None))
            permissions = (granted(workflow) if own is None else own) or {}
            environment = {
                **sandbox.environment(),
                **self._variables(sandbox, worker.origin),
            }
            if permissions.get("id-token") == "write":
                environment.update(worker.issuer_variables)
            machine = Machine(
                checkout=sandbox.work,
                temp=temp,
                environment=environment,
                python=_system_python(),
                hanging=worker.hanging,
                ended=worker.ended,
                events=worker.events,
            )
            github = _github(sandbox, scenario, run_number)
            run = TimedJob(workflow, github, machine).run()
        run_url = f"https://github.com/{REPOSITORY}/actions/runs/{run_number}"
        return Performance(run, worker, run_url)

    def _variables(self, sandbox: Sandbox, origin: str) -> dict[str, str]:
        paths = (
            self._directory / "site",
            sandbox.work / "analysis" / "src",
            ROOT,
        )
        return {
            ORIGIN: origin,
            SYSTEM_PYTHON: str(_system_python()),
            PROJECT_PYTHON: sys.executable,
            IMPORT_PATH: os.pathsep.join(str(path) for path in paths),
            # The runner writes UTF-8, and a mark in another encoding would be missed.
            "PYTHONIOENCODING": "utf-8",
        }


def _system_python() -> Path:
    """Return the interpreter behind the environment of this process."""
    name = "python.exe" if sys.platform == "win32" else "bin/python3"
    path = Path(sys.base_prefix) / name
    assert path.is_file(), f"no Python at {path}"
    return path


def _github(sandbox: Sandbox, scenario: Scenario, run_number: str) -> dict[str, Value]:
    """Return the `github` context of a run on `main`."""
    owner, _, name = REPOSITORY.partition("/")
    repository: dict[str, Value] = {
        "full_name": REPOSITORY,
        "name": name,
        "html_url": f"https://github.com/{REPOSITORY}",
        "default_branch": "main",
    }
    payload: dict[str, Value] = {"repository": repository}
    if scenario.event == "schedule":
        payload["schedule"] = "*/5 * * * *"
    else:
        payload["inputs"] = {}
    return {
        "event_name": scenario.event,
        "event": payload,
        "ref": "refs/heads/main",
        "ref_name": "main",
        "sha": sandbox.base_sha,
        "repository": REPOSITORY,
        "repository_owner": owner,
        "workflow": "analyze",
        "actor": owner,
        "run_id": run_number,
        "run_number": "42",
        "run_attempt": "1",
        "server_url": "https://github.com",
        "api_url": "https://api.github.com",
        # Nothing in a reproduced job may reach GitHub.
        "token": "",
    }
