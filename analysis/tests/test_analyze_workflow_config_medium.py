"""analyze.yml keeps its events, permissions, pins, limits and request rules."""

import re
import shutil
import subprocess
from pathlib import Path
from typing import cast

import yaml

# Not a fixed number of parents: mutmut runs a copy of this file from
# analysis/mutants/tests, one level deeper than the original.
ROOT = next(
    parent
    for parent in Path(__file__).resolve().parents
    if (parent / ".github").is_dir()
)
WORKFLOWS = ROOT / ".github" / "workflows"
ANALYZE = WORKFLOWS / "analyze.yml"
REQUESTS = ROOT / ".github" / "scripts" / "worker-request.sh"
# What the checkout, the claim and the report need: two requests of 60 seconds at most,
# and the tools before the claim.
MINUTES_FOR_CLAIM_AND_REPORT = 5
WORKER_URL = "https://tech-blog-wordcloud.kishimin.workers.dev"
FULL_SHA_USE = re.compile(r"[\w.-]+/[\w./-]+@[0-9a-f]{40}")
# What a token, a key or a webhook looks like, or a long value given to such a name.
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

type Mapping = dict[str, object]


def _load(path: Path) -> Mapping:
    return cast("Mapping", yaml.safe_load(path.read_text(encoding="utf-8")))


def _job() -> Mapping:
    (job,) = cast("dict[str, Mapping]", _load(ANALYZE)["jobs"]).values()
    return job


def _steps() -> list[Mapping]:
    return cast("list[Mapping]", _job()["steps"])


def _step_running(command: str) -> Mapping:
    [step] = [step for step in _steps() if command in str(step.get("run", ""))]
    return step


def _uses(path: Path) -> dict[str, Mapping]:
    """Return each `uses:` of a workflow with the `with:` it is given."""
    jobs = cast("dict[str, Mapping]", _load(path)["jobs"])
    return {
        str(step["uses"]): cast("Mapping", step.get("with", {}))
        for job in jobs.values()
        for step in cast("list[Mapping]", job["steps"])
        if "uses" in step
    }


def _commands() -> str:
    """Return every command the job runs, with the script its steps source.

    A line ended by a backslash goes on in the next one, so each is joined to it.
    """
    runs = "\n".join(str(step.get("run", "")) for step in _steps())
    return re.sub(r"\\\n\s*", " ", f"{runs}\n{REQUESTS.read_text(encoding='utf-8')}")


def _curl_calls() -> list[str]:
    """Return each call of curl, written on one line."""
    return [line for line in _commands().splitlines() if re.search(r"\bcurl\b", line)]


def _tracked_files(*directories: str) -> list[Path]:
    """Return the committed files below the directories."""
    git = shutil.which("git")
    assert git is not None
    listing = subprocess.run(  # noqa: S603 -- the arguments are fixed here
        [git, "ls-files", "-z", "--cached", *directories],
        cwd=ROOT,
        capture_output=True,
        check=True,
    )
    names = listing.stdout.decode("utf-8").split("\0")
    return [ROOT / name for name in names if name and (ROOT / name).is_file()]


def test_only_the_schedule_and_a_dispatch_start_the_workflow() -> None:
    """Any other event would let someone else start an analysis."""
    # YAML 1.1 reads the key `on` as the boolean true.
    triggers = cast("dict[object, object]", _load(ANALYZE))[True]

    assert triggers == {
        "schedule": [{"cron": "*/5 * * * *"}],
        "workflow_dispatch": None,
    }


def test_the_job_may_only_read_the_repository_and_ask_for_an_identity() -> None:
    """The workflow grants nothing itself, so a new job would start with nothing."""
    assert _load(ANALYZE)["permissions"] == {}
    assert _job()["permissions"] == {"contents": "read", "id-token": "write"}


def test_every_run_belongs_to_one_group_and_waits_for_the_one_in_progress() -> None:
    """A cancelled run would leave its requests in progress."""
    assert _load(ANALYZE)["concurrency"] == {
        "group": "analyze",
        "cancel-in-progress": False,
    }
    # Declared for the job too, one group would block itself.
    assert "concurrency" not in _job()


def test_the_address_of_the_worker_is_written_in_the_workflow() -> None:
    """It is no secret, and a setting on GitHub would be one more thing to keep."""
    assert _load(ANALYZE)["env"] == {"WORKER_URL": WORKER_URL}


def test_the_workflow_does_not_mention_the_secrets_context() -> None:
    """The job proves who it is with an identity, so there is nothing to store."""
    text = ANALYZE.read_text(encoding="utf-8")

    assert not re.search(r"\bsecrets\b", text, re.IGNORECASE)


def test_no_token_is_written_in_the_workflows_or_the_analysis() -> None:
    """Neither holds anything with the form of a token, a key or a webhook."""
    files = _tracked_files(".github", "analysis")

    assert ANALYZE in files
    assert [
        path.relative_to(ROOT).as_posix()
        for path in files
        if TOKENS.search(path.read_text(encoding="utf-8", errors="replace"))
    ] == []


def test_nothing_is_kept_as_an_artifact_or_in_a_cache() -> None:
    """Both can be read by others, and the articles pass through this job."""
    used = [name.lower() for name in _uses(ANALYZE)]

    assert used
    assert not [
        name for name in used if re.match(r"actions/(upload-artifact|cache)[/@]", name)
    ]


def test_every_action_is_pinned_to_the_commit_the_pull_request_checks_use() -> None:
    """One reviewed commit per action: a second pin would be a second thing to trust."""
    used = _uses(ANALYZE)
    checked = _uses(WORKFLOWS / "ci-pull-request.yml")

    assert used
    assert all(FULL_SHA_USE.fullmatch(name) for name in used)
    assert all(name in checked for name in used)


def test_checkout_keeps_no_credential_and_uv_is_the_version_the_checks_use() -> None:
    """The job holds an identity of its own, so nothing else may stay on disk."""
    used = _uses(ANALYZE)
    checked = _uses(WORKFLOWS / "ci-pull-request.yml")
    [checkout] = [with_ for name, with_ in used.items() if "actions/checkout@" in name]
    [setup_uv] = [with_ for name, with_ in used.items() if "setup-uv@" in name]
    [checked_uv] = [with_ for name, with_ in checked.items() if "setup-uv@" in name]

    assert checkout["persist-credentials"] is False
    assert setup_uv["version"] == checked_uv["version"]


def test_the_steps_after_the_claim_leave_the_job_time_to_report() -> None:
    """The claim and the report keep the minutes the later steps do not take."""
    steps = _steps()
    job_minutes = cast("int", _job()["timeout-minutes"])
    installation_step = _step_running("uv sync --locked")
    analysis_step = _step_running("tech_blog_wordcloud analyze")
    [claim_index] = [i for i, step in enumerate(steps) if step.get("id") == "claim"]
    installation = cast("int", installation_step["timeout-minutes"])
    analysis = cast("int", analysis_step["timeout-minutes"])

    # The numbers of docs/design.md 4.5.
    assert (job_minutes, analysis) == (25, 15)
    # Their minutes are only the ones after the claim if they really run after it.
    assert steps.index(installation_step) > claim_index
    assert steps.index(analysis_step) > claim_index
    assert job_minutes - (installation + analysis) >= MINUTES_FOR_CLAIM_AND_REPORT


def test_no_expression_is_written_into_a_script() -> None:
    """Values reach a script as environment variables, which cannot inject commands."""
    scripts = [str(step["run"]) for step in _steps() if "run" in step]

    assert scripts
    assert not [script for script in scripts if "${{" in script]


def test_every_request_waits_60_seconds_and_nothing_is_followed_or_repeated() -> None:
    """The rules of docs/design.md 4.6 for what is sent to the Worker and the issuer."""
    calls = _curl_calls()

    assert len(calls) >= 1
    for call in calls:
        assert re.findall(r"--max-time[ =](\S+)", call) == ["60"], call
        assert not re.search(r"--location|--retry|\s-[A-Za-z]*L", call), call


def test_nothing_that_would_print_a_response_or_a_token_is_switched_on() -> None:
    """Verbose curl, included headers and a traced shell all show what is secret."""
    calls = _curl_calls()

    assert calls
    assert not [
        call
        for call in calls
        if re.search(r"--verbose|--include|--trace|\s-[A-Za-z]*[vi]\b", call)
    ]
    assert not re.search(r"set -\w*x|set -o xtrace", _commands())


def test_each_identity_is_masked_before_it_is_used() -> None:
    """The log must not show a token even if a later step fails."""
    script = REQUESTS.read_text(encoding="utf-8")
    mask = re.search(r'\n\s*fi\n\s*echo "::add-mask::\$\{identity\}"\n', script)

    assert mask is not None
    assert script.index("identity=$(") < mask.start()
    assert mask.end() <= script.index("Bearer ${identity}")
