"""Acceptance test for Issue #6: the workflow that asks for work and analyzes."""

# What is observed
# ----------------
# The job of the committed analyze.yml is run on this machine (timed_job.py) in a copy
# of the repository (analyze_stage.py). The test judges it by what the Worker, the
# issuer of identities and the media are asked, by whether the job succeeds, and by
# its log. Those other sides are one server on 127.0.0.1 (worker_on_loopback.py), and
# uv is a stand-in (uv_stand_in.py) that installs nothing; the analysis is the real
# command of docs/design.md 4.6. GitHub, Qiita, Zenn and the published Worker are never
# asked. How the steps are divided, named and written is up to the workflow.
#
# What only GitHub can act on - the events, the permissions, the concurrency group and
# the lengths of the time limits - is read from the file.
#
# Each test is named after the criterion it proves, ac1 to ac11 in the order of the
# issue. `design` marks what docs/design.md 4.5 adds to them. One run of the job serves
# every test that asks for the same scenario.
#
# What the test assumes
# ---------------------
# - analyze.yml has one job, from the claim to the finish: the design limits that job
#   as a whole to 25 minutes.
# - The dependencies are installed with `uv sync --locked`, as the criteria name it;
#   a `uv run` that installs them by itself is not that.
# - The requests to the Worker and the issuer are made by `run:` steps, or by those of
#   a composite action in this repository, whose `run:` steps name their `shell` (as
#   GitHub requires). Other actions are not run (timed_job.py), so an identity asked
#   for by `actions/github-script` is not seen.
# - The address in `env:` may be replaced by one with `http:`.
# - Neither side of `&&` or `||` in an expression fails when the left side alone
#   decides it (such as `fromJSON` of an empty output): the evaluator of
#   local_actions.py, which is committed, evaluates both.
# - jq is used only where the machine has it; ubuntu-latest has.
#
# What is not observed: that `claim` and `finish` give up after 60 seconds, which is in
# the design and not in the criteria, and would take that long to see.
#
# Why this is Medium
# ------------------
# It uses the file system, local processes and an HTTP server on this machine.

# pyright: strict

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from typing import TYPE_CHECKING, cast
from urllib.parse import quote

import pytest

from acceptance.analyze_stage import (
    WORKER_URL,
    Performance,
    Stage,
    environments,
    granted,
    jobs_of,
    load_workflow,
)
from acceptance.local_actions import EXPRESSION, load_yaml, mapping, sequence
from acceptance.sandbox_repository import ROOT, SANDBOX_MARKER
from acceptance.uv_stand_in import INSTALLS
from acceptance.worker_on_loopback import (
    ANSWER_MARK,
    ARTICLE,
    ARTICLE_TEXTS,
    CLAIM,
    CONFLICT,
    DROPPED,
    FINISH,
    FOUND,
    HANGS,
    HEADER_MARK,
    IDENTITY,
    ISSUER,
    MEDIA,
    MOVED,
    PERMISSION,
    RESULTS,
    SERVER_ERROR,
    Request,
    Scenario,
)

if TYPE_CHECKING:
    from pathlib import Path

if os.environ.get(SANDBOX_MARKER) == "1":
    pytest.skip(
        "this run is a job reproduced inside the acceptance test's own sandbox;"
        " running the acceptance test again there would recurse",
        allow_module_level=True,
    )

ACCEPTED = 202
ANALYSIS_MINUTES = 15
JOB_MINUTES = 25
PERMISSIONS = {"contents": "read", "id-token": "write"}
CRON = "*/5 * * * *"

NOTHING_TO_DO = Scenario(run_id=None)
REAL_ANALYSIS = Scenario(analysis=None)
STARTED_BY_HAND = Scenario(run_id=86, event="workflow_dispatch")

FAILURES_AFTER_THE_CLAIM = {
    "uv sync fails": Scenario(installing=2),
    "the results are not accepted": Scenario(
        analysis=None, replies=((RESULTS, SERVER_ERROR),)
    ),
    "the analysis ends with 1": Scenario(run_id=87, analysis=1),
    "the analysis ends with 2": Scenario(analysis=2),
}
HANGING_ANALYSIS = Scenario(analysis=HANGS)
HANGING_INSTALLATION = Scenario(installing=HANGS)
FAILED_CLAIMS = {
    "accepted": Scenario(replies=((CLAIM, ACCEPTED),)),
    "redirected": Scenario(replies=((CLAIM, FOUND),)),
    "server error": Scenario(replies=((CLAIM, SERVER_ERROR),)),
    "no answer": Scenario(replies=((CLAIM, DROPPED),)),
    "no identity": Scenario(no_identity=True),
}
FAILED_FINISHES = {
    "redirected": Scenario(replies=((FINISH, FOUND),)),
    "conflict": Scenario(replies=((FINISH, CONFLICT),)),
    "server error": Scenario(replies=((FINISH, SERVER_ERROR),)),
    "no answer": Scenario(replies=((FINISH, DROPPED),)),
    "no identity": Scenario(no_identity_after_analysis=True),
}
ALL_SCENARIOS = {
    "nothing to do": NOTHING_TO_DO,
    "real analysis": REAL_ANALYSIS,
    "started by hand": STARTED_BY_HAND,
    "the analysis hangs": HANGING_ANALYSIS,
    "uv sync hangs": HANGING_INSTALLATION,
    **FAILURES_AFTER_THE_CLAIM,
    **{f"claim: {name}": scenario for name, scenario in FAILED_CLAIMS.items()},
    **{f"finish: {name}": scenario for name, scenario in FAILED_FINISHES.items()},
}


@pytest.fixture(scope="session")
def stage(tmp_path_factory: pytest.TempPathFactory) -> Stage:
    """Provide the copy of the repository shared by the scenarios."""
    return Stage(tmp_path_factory.mktemp("issue-6"))


def _choices(scenarios: dict[str, Scenario]) -> pytest.MarkDecorator:
    return pytest.mark.parametrize(
        "scenario", list(scenarios.values()), ids=list(scenarios)
    )


def _only_claim(performance: Performance) -> Request:
    """Return the one claim, which the Worker has understood."""
    claims = performance.worker.asked(CLAIM)
    assert len(claims) == 1, performance.job.log
    return claims[0]


def _assert_nothing_was_done(performance: Performance) -> None:
    """Expect one claim, and nothing after or beside it."""
    _only_claim(performance)
    _assert_no_work(performance)


def _assert_no_work(performance: Performance) -> None:
    worker = performance.worker
    # The identity of the claim is the only other thing that may be asked for.
    others = [r.line for r in worker.requests if r.name not in {ISSUER, CLAIM}]
    assert others == [], performance.job.log
    installed = [call for call in worker.uv_calls if call.kind == INSTALLS]
    assert installed == [], performance.job.log
    assert not any(call.is_analysis for call in worker.uv_calls)


def _assert_reported(performance: Performance, run_id: int | None, status: str) -> None:
    """Expect one `finish`, of the run that was claimed, with the status."""
    finishes = performance.worker.asked(FINISH)
    assert [(f.run_id, f.status) for f in finishes] == [(str(run_id), status)], (
        performance.job.log
    )
    assert performance.worker.refused == [], performance.job.log


# === AC1: the events


def test_ac1_only_the_schedule_and_a_dispatch_start_the_workflow() -> None:
    """The workflow starts every five minutes and by hand, and in no other way."""
    triggers = load_workflow().get("on")
    assert set(mapping(triggers)) == {"schedule", "workflow_dispatch"}
    schedules = [mapping(item) for item in sequence(mapping(triggers)["schedule"])]
    assert [item.get("cron") for item in schedules] == [CRON]


# === AC2: the permissions


def test_ac2_the_job_may_only_read_the_repository_and_ask_for_an_identity() -> None:
    """Neither the workflow nor a job is granted more than the two permissions."""
    workflow = load_workflow()
    above = granted(workflow)
    assert (above or {}).items() <= PERMISSIONS.items()
    for job in jobs_of(workflow):
        # What a job says replaces what the workflow says. Without either, the
        # defaults of the repository would apply.
        own = granted(job)
        assert (above if own is None else own) == PERMISSIONS


# === AC3: nothing to do


def test_ac3_without_a_request_nothing_is_installed_fetched_or_analyzed(
    stage: Stage,
) -> None:
    """After a 204 the job ends successfully and does nothing more."""
    performance = stage.play(NOTHING_TO_DO)
    _assert_nothing_was_done(performance)
    assert performance.worker.refused == [], performance.job.log
    assert performance.job.conclusion == "success", performance.job.log


# === AC4: a request


def test_ac4_a_request_is_analyzed_registered_and_reported(stage: Stage) -> None:
    """The results of the run that was claimed are registered, then its success."""
    performance = stage.play(REAL_ANALYSIS)
    worker = performance.worker
    _only_claim(performance)
    _assert_reported(performance, REAL_ANALYSIS.run_id, "success")
    (results,) = worker.registered
    assert [article.title for article in results.articles] == [ARTICLE.title]
    order = [request.name for request in worker.requests]
    assert order.index(CLAIM) < order.index(MEDIA) < order.index(RESULTS)
    assert order.index(RESULTS) < order.index(FINISH)
    assert performance.job.conclusion == "success", performance.job.log


def test_ac4_the_run_and_the_worker_are_those_of_this_execution(stage: Stage) -> None:
    """A run with another number, started by hand, is analyzed under that number."""
    performance = stage.play(STARTED_BY_HAND)
    _assert_reported(performance, STARTED_BY_HAND.run_id, "success")
    (analysis,) = [c for c in performance.worker.uv_calls if c.is_analysis]
    words = " ".join(analysis.arguments).replace("=", " ")
    assert re.search(rf"--run-id {STARTED_BY_HAND.run_id}\b", words)
    assert re.search(rf"--worker-url {re.escape(performance.worker.origin)}\b", words)
    assert performance.job.conclusion == "success", performance.job.log


def test_design_the_locked_dependencies_are_installed_after_the_claim(
    stage: Stage,
) -> None:
    """`uv sync --locked` is what installs, and only once there is a request."""
    performance = stage.play(REAL_ANALYSIS)
    worker = performance.worker
    installed = [call for call in worker.uv_calls if call.kind == INSTALLS]
    assert installed, performance.job.log
    assert all(
        call.arguments[0] == "sync" and "--locked" in call.arguments
        for call in installed
    ), installed
    events: list[object] = worker.events
    assert events.index(_only_claim(performance)) < events.index(installed[0])


# === AC5: failures after the claim


@_choices(FAILURES_AFTER_THE_CLAIM)
def test_ac5_a_failure_after_the_claim_is_reported_and_fails_the_job(
    stage: Stage, scenario: Scenario
) -> None:
    """The run that was claimed is reported as failed, and the job fails too."""
    performance = stage.play(scenario)
    _assert_reported(performance, scenario.run_id, "failure")
    assert performance.job.conclusion == "failure", performance.job.log


def test_ac5_an_analysis_that_runs_out_of_time_is_reported(stage: Stage) -> None:
    """When the limit of its step ends the analysis, the failure is still reported."""
    performance = stage.play(HANGING_ANALYSIS)
    _assert_reported(performance, HANGING_ANALYSIS.run_id, "failure")
    assert performance.job.conclusion == "failure", performance.job.log


def test_ac5_an_installation_that_runs_out_of_time_is_reported(stage: Stage) -> None:
    """The same holds when it is the installation that does not end."""
    performance = stage.play(HANGING_INSTALLATION)
    _assert_reported(performance, HANGING_INSTALLATION.run_id, "failure")
    assert not any(call.is_analysis for call in performance.worker.uv_calls)
    # Without a limit of its own the step is ended by that of the job, which GitHub
    # calls cancelled.
    assert performance.job.conclusion in {"failure", "cancelled"}, performance.job.log


def test_ac5_the_analysis_has_15_minutes_and_the_job_25(stage: Stage) -> None:
    """The step of the analysis ends early enough for the job to report it."""
    (job,) = jobs_of(load_workflow())
    assert job.get("timeout-minutes") == JOB_MINUTES
    performance = stage.play(REAL_ANALYSIS)
    (analysis,) = [c for c in performance.worker.uv_calls if c.is_analysis]
    assert performance.step_of(analysis).limit == ANALYSIS_MINUTES


# === AC6: failures of the claim and of the report


@_choices(FAILED_CLAIMS)
def test_ac6_a_claim_that_fails_fails_the_job_and_nothing_else_is_done(
    stage: Stage, scenario: Scenario
) -> None:
    """Without a run in hand nothing is analyzed or reported; the job fails."""
    performance = stage.play(scenario)
    if scenario.no_identity:
        assert performance.worker.asked(ISSUER), performance.job.log
        assert performance.worker.asked(CLAIM) == [], performance.job.log
    else:
        # One claim: it is not repeated, and a redirect is not followed.
        _only_claim(performance)
    _assert_no_work(performance)
    assert performance.job.conclusion == "failure", performance.job.log


@_choices(FAILED_FINISHES)
def test_ac6_a_report_that_fails_fails_the_job(
    stage: Stage, scenario: Scenario
) -> None:
    """A successful analysis whose `finish` is not accepted fails the job."""
    performance = stage.play(scenario)
    worker = performance.worker
    assert any(call.is_analysis for call in worker.uv_calls), performance.job.log
    if scenario.no_identity_after_analysis:
        assert worker.asked(FINISH) == [], performance.job.log
    else:
        # One report: it is not repeated, neither as it was nor as a failure.
        assert [f.status for f in worker.asked(FINISH)] == ["success"]
    assert worker.asked(MOVED) == [], performance.job.log
    assert performance.job.conclusion == "failure", performance.job.log


# === AC7: the identities


def test_ac7_claim_and_finish_each_have_a_new_identity(stage: Stage) -> None:
    """Each is sent with an identity that was asked for just before it.

    The Worker of the test refuses an identity that was used before, or that was
    issued for another audience, and `refused` holds what it refused.
    """
    performance = stage.play(REAL_ANALYSIS)
    worker = performance.worker
    assert worker.refused == [], performance.job.log
    for name in (CLAIM, FINISH):
        ((position, request),) = [
            (position, event)
            for position, event in enumerate(worker.events)
            if isinstance(event, Request) and event.name == name
        ]
        # Between the two there is no other request. A program may be started in
        # between, such as the one that sends it.
        before = [
            event for event in worker.events[:position] if isinstance(event, Request)
        ][-1]
        assert (before.name, before.identity) == (ISSUER, request.identity), (
            f"{name} must be sent with an identity asked for just before it"
        )


@pytest.mark.parametrize("scenario", [NOTHING_TO_DO, STARTED_BY_HAND])
def test_ac7_the_claim_names_the_url_of_the_run(
    stage: Stage, scenario: Scenario
) -> None:
    """The Worker learns where the run can be looked at."""
    performance = stage.play(scenario)
    claim = _only_claim(performance)
    assert json.loads(claim.body)["githubRunUrl"] == performance.run_url, (
        "claim must send the URL of this run"
    )


# === AC8: one run at a time


def test_ac8_concurrency_is_one_fixed_group_with_cancel_in_progress_false() -> None:
    """Every run belongs to the same group, and waits for the one in progress."""
    workflow = load_workflow()
    levels = [workflow, *jobs_of(workflow)]
    declared = [level["concurrency"] for level in levels if "concurrency" in level]
    # Declared for the workflow and for its job, one group would block itself.
    assert len(declared) == 1, "there is not exactly one concurrency group"
    # The short form `concurrency: <group>` leaves `cancel-in-progress` to its
    # default, and the criterion asks for it to be written as false.
    settings = mapping(declared[0])
    assert settings, (
        "concurrency must be a mapping that says `cancel-in-progress: false`"
    )
    group = settings.get("group")
    assert isinstance(group, str), "the concurrency group must be a fixed string"
    assert group.strip(), "the concurrency group must be a fixed string"
    assert "${{" not in group, "the concurrency group must be a fixed string"
    assert settings.get("cancel-in-progress") is False, (
        "concurrency must say `cancel-in-progress: false`"
    )


# === AC9: the address, and no secrets


def _files(*directories: str) -> list[Path]:
    """Return the files below the directories that are a part of the repository."""
    git = shutil.which("git")
    assert git is not None, "git is not available on PATH"
    listing = subprocess.run(  # noqa: S603 -- the arguments are fixed here
        [
            git,
            "ls-files",
            "-z",
            # What is committed, and not what happens to lie in this checkout.
            "--cached",
            *directories,
        ],
        cwd=ROOT,
        capture_output=True,
        check=True,
    )
    names = listing.stdout.decode("utf-8").split("\0")
    return [ROOT / name for name in names if name and (ROOT / name).is_file()]


def _strings(value: object) -> list[str]:
    """Return every key and every text of a loaded YAML document."""
    if isinstance(value, dict):
        items = mapping(cast("object", value)).items()
        return [text for key, item in items for text in (key, *_strings(item))]
    if isinstance(value, list):
        return [
            text for item in sequence(cast("object", value)) for text in _strings(item)
        ]
    return [value] if isinstance(value, str) else []


def _conditions(value: object) -> list[str]:
    """Return every `if:`, which is an expression without its delimiters."""
    if isinstance(value, dict):
        items = mapping(cast("object", value))
        inner = [text for item in items.values() for text in _conditions(item)]
        return [str(items["if"]), *inner] if "if" in items else inner
    return [text for item in sequence(value) for text in _conditions(item)]


def _composite_actions(document: dict[str, object]) -> list[dict[str, object]]:
    """Return the actions of this repository a workflow or an action uses."""
    found: list[dict[str, object]] = []
    for used in _uses(document):
        if used.startswith("./"):
            files = [ROOT / used / name for name in ("action.yml", "action.yaml")]
            action = load_yaml(next(file for file in files if file.is_file()))
            found += [action, *_composite_actions(action)]
    return found


def _uses(value: object) -> list[str]:
    """Return every `uses:` of a loaded YAML document."""
    if isinstance(value, dict):
        items = mapping(cast("object", value))
        inner = [text for item in items.values() for text in _uses(item)]
        return [str(items["uses"]), *inner] if "uses" in items else inner
    return [text for item in sequence(value) for text in _uses(item)]


def test_ac9_the_address_of_the_worker_is_in_the_env_of_the_workflow() -> None:
    """The published address is written there as it is."""
    values = [
        str(value).rstrip("/")
        for env in environments(load_workflow())
        for value in env.values()
    ]
    assert WORKER_URL in values


def test_ac9_the_workflow_refers_to_no_secret() -> None:
    """No expression reads the `secrets` context, in whatever notation."""
    workflow = load_workflow()
    for document in (workflow, *_composite_actions(workflow)):
        texts = _strings(document)
        assert "secrets" not in texts, "`secrets:` passes them on"
        expressions = [e for text in texts for e in EXPRESSION.findall(text)]
        for expression in (*expressions, *_conditions(document)):
            # Names between quotes are texts, not contexts.
            bare = re.sub(r"'(?:[^']|'')*'", "''", expression)
            assert not re.search(r"\bsecrets\b", bare, re.IGNORECASE), expression


TOKENS = re.compile(
    r"gh[a-z]_[A-Za-z0-9]{30,}"
    r"|github_pat_[A-Za-z0-9_]{30,}"
    r"|eyJ[A-Za-z0-9_-]{10,}\.eyJ[A-Za-z0-9_-]{10,}"
    r"|-----BEGIN [A-Z ]*PRIVATE KEY-----"
    r"|discord(?:app)?\.com/api/webhooks/\d"
    r"|(?i:(?:api[_-]?|access[_-]?|auth[_-]?)?(?:token|secret|password|key))"
    r"[\"']?\s*[:=]\s*[\"']?(?=[A-Za-z0-9_-]*\d)(?=[A-Za-z0-9_-]*[A-Za-z])"
    r"[A-Za-z0-9_-]{32,}"
)


def test_ac9_no_token_is_written_in_the_workflow_or_the_analysis() -> None:
    """Neither holds anything with the form of a token, a key or a webhook."""
    load_workflow()
    found = [
        path.relative_to(ROOT).as_posix()
        for path in _files(".github", "analysis")
        if TOKENS.search(path.read_text(encoding="utf-8", errors="replace"))
    ]
    assert found == []


# === AC10: the log


def _forms(text: str) -> set[str]:
    """Return the ways a text is written in a log."""
    return {text, json.dumps(text)[1:-1], quote(text)}


@_choices(ALL_SCENARIOS)
def test_ac10_no_article_text_title_word_answer_body_or_token_is_in_the_log(
    stage: Stage, scenario: Scenario
) -> None:
    """Nothing the other sides said is in the log, whatever happens.

    Every answer, the claim's included, carries a mark in its body and in a header.
    The log is what GitHub shows: the scripts with their expressions filled in, the
    environment of each step, the output, and the summary.
    """
    performance = stage.play(scenario)
    # The run got as far as asking, so there is something it could have repeated.
    assert performance.worker.requests, performance.job.log
    log = performance.job.log
    kinds = {
        "the article's text, title or words": ARTICLE_TEXTS,
        "the body or a header of an answer": (ANSWER_MARK, HEADER_MARK),
        "a token": (IDENTITY, PERMISSION),
    }
    for kind, texts in kinds.items():
        for text in texts:
            shown = [form for form in _forms(text) if form in log]
            assert not shown, f"the log holds {kind} ({text}):\n{log}"


# === AC11: actions/upload-artifact and actions/cache


def test_ac11_neither_upload_artifact_nor_cache_is_used() -> None:
    """Neither action is used, nor a part of it such as `actions/cache/save`."""
    workflow = load_workflow()
    documents = (workflow, *_composite_actions(workflow))
    used = [name.lower() for document in documents for name in _uses(document)]
    assert used, "analyze.yml uses no action at all, not even a checkout"
    kept = re.compile(r"actions/(upload-artifact|cache)([/@].*)?")
    assert [name for name in used if kept.fullmatch(name)] == []
