"""analyze.yml keeps its pins, its time limits and the rules of its requests."""

import re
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
FULL_SHA_USE = re.compile(r"[\w.-]+/[\w./-]+@[0-9a-f]{40}")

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
    """Return every command the job runs, with the script its steps source."""
    runs = "\n".join(str(step.get("run", "")) for step in _steps())
    return f"{runs}\n{REQUESTS.read_text(encoding='utf-8')}"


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
    [checkout] = [with_ for name, with_ in used.items() if "actions/checkout@" in name]
    [setup_uv] = [with_ for name, with_ in used.items() if "setup-uv@" in name]

    assert checkout["persist-credentials"] is False
    assert setup_uv["version"] == "0.13.4"


def test_installation_and_analysis_end_before_the_job_does() -> None:
    """The failure of a step that ran out of time can still be reported."""
    job_minutes = cast("int", _job()["timeout-minutes"])
    installation = cast("int", _step_running("uv sync --locked")["timeout-minutes"])
    analysis = cast(
        "int", _step_running("tech_blog_wordcloud analyze")["timeout-minutes"]
    )

    assert installation < job_minutes
    assert analysis < job_minutes


def test_the_report_is_sent_whatever_became_of_the_steps_before() -> None:
    """`always()` runs the report after a failure and after the end of a time limit."""
    report = _step_running("/finish")

    assert str(report["if"]).startswith("always() && ")


def test_the_analysis_is_given_the_claimed_run_and_the_worker_of_the_workflow() -> None:
    """Both are handed over as environment variables, not written into the script."""
    analysis = _step_running("tech_blog_wordcloud analyze")
    command = str(analysis["run"])

    assert '--run-id "$RUN_ID"' in command
    assert '--worker-url "$WORKER_URL"' in command


def test_requests_wait_60_seconds_follow_no_redirect_and_are_not_repeated() -> None:
    """The rules of docs/design.md 4.6 for what is sent to the Worker and the issuer."""
    commands = _commands()

    assert commands.count("--max-time 60") == commands.count("curl ")
    assert not re.search(r"--location|--retry|\bcurl\b[^\n]* -[A-Za-z]*L", commands)


def test_nothing_that_would_print_a_response_or_a_token_is_switched_on() -> None:
    """Verbose curl, included headers and a traced shell all show what is secret."""
    commands = _commands()

    assert not re.search(
        r"--verbose|--include|--trace"
        r"|\bcurl\b[^\n]* -[A-Za-z]*[vi]\b|set -\w*x|set -o xtrace",
        commands,
    )


def test_each_identity_is_masked_as_soon_as_it_is_had() -> None:
    """The log must not show a token even if a later step fails."""
    script = REQUESTS.read_text(encoding="utf-8")

    assert "::add-mask::" in script
    assert "audience=tech-blog-wordcloud" in script
