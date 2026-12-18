"""Acceptance test for Issue #2: the development foundation and the pull request CI."""

# What is observed
# ----------------
# Issue #2's criteria are about the CI system: "a pull request with X makes
# job Y fail". The test must not reach GitHub (CLAUDE.md), so for each
# criterion it stages the pull request in a throwaway clone of this
# repository (sandbox_repository.py) and runs job Y of the committed
# `ci-pull-request.yml` the way the runner would (local_actions.py). A job
# fails on GitHub exactly when one of its steps fails without
# `continue-on-error`, and the same rule decides here. The workflow file is
# the public contract; no module or function of the implementation is named.
#
# Every "fails" scenario is paired with a passing control that differs only in
# the property under test (dev_foundation_probes.py), so a failure can only
# come from the check the criterion names.
#
# What the test assumes
# ---------------------
# - The tools the jobs call are installed as README describes, and the
#   dependencies of analysis/ and web/ are installed (their caches are warm),
#   because `uses:` steps that set up a runner are not reproduced.
# - The checks themselves are commands in `run:` steps.
# - Pull request context is read from the event (`github.event`, labels) or
#   the runner's GITHUB_* variables, and `origin/main` is reachable.
# - Python tests are `test_<subject>_small.py`/`_medium.py`; TypeScript tests
#   are `<subject>.small.test.ts(x)`/`.medium.test.ts(x)` (ADR-0004).
#
# Why this is Medium
# ------------------
# It uses the file system, local git repositories and local processes. It
# opens no connection to GitHub or any other service: tokens are removed, the
# GitHub CLI is replaced by a recording stub, uv runs offline, and package
# registries and HTTP(S) proxies point at a closed loopback port, so a
# dependency missing from the local caches makes a scenario fail instead of
# being downloaded. The workspace's own Biome is run through `bun x biome`.
#
# mutmut does not run on Windows. The criteria that need it skip there with
# that reason and run on the ubuntu runner of the `python` job, where a skip
# is impossible (it fails instead).
#
# Scenarios share one sandbox, so these tests must run in one process, in any
# order, but not in parallel.

# pyright: strict

from __future__ import annotations

import os
import re
import shutil
import subprocess
import tomllib
from pathlib import Path

import pytest

from acceptance import dev_foundation_probes as probes
from acceptance.local_actions import (
    JobResult,
    LocalRunner,
    job_check_name,
    load_yaml,
    mapping,
    run_lines,
    sequence,
)
from acceptance.sandbox_repository import (
    ROOT,
    SANDBOX_MARKER,
    Sandbox,
    running_on_windows,
)

if os.environ.get(SANDBOX_MARKER) == "1":
    pytest.skip(
        "this run is a job reproduced inside the acceptance test's own sandbox;"
        " running the acceptance test again there would recurse",
        allow_module_level=True,
    )

CI_WORKFLOW = "ci-pull-request.yml"
WEEKLY_WORKFLOW = "mutation-weekly.yml"
JOBS = (
    "python",
    "typescript",
    "markdown",
    "workflows",
    "secrets",
    "acceptance-lock",
    "mutation-python",
    "mutation-typescript",
)
UNLOCK_LABEL = "atdd-unlock-approved"
THIS_FILE = f"acceptance/{Path(__file__).name}"
OUTPUT_TAIL = 6000


# --- fixtures and helpers


@pytest.fixture(scope="session")
def sandbox(tmp_path_factory: pytest.TempPathFactory) -> Sandbox:
    """Provide the throwaway repository shared by the scenarios."""
    box = Sandbox(tmp_path_factory.mktemp("issue-2"))
    box.create()
    return box


def _tail(text: str) -> str:
    return text[-OUTPUT_TAIL:]


def _relative(sandbox: Sandbox, path: Path) -> str:
    return path.relative_to(sandbox.work).as_posix()


def _stage(
    sandbox: Sandbox, files: dict[str, str], *, typescript: bool = False
) -> None:
    """Write the pull request's files, format TypeScript ones, and commit."""
    written = [sandbox.write(relative, content) for relative, content in files.items()]
    if typescript:
        _format_typescript(
            sandbox, [path for path in written if path.suffix in {".ts", ".tsx"}]
        )
    sandbox.commit("acceptance probe")


def _format_typescript(sandbox: Sandbox, paths: list[Path]) -> None:
    """Format TypeScript probes with the repository's Biome configuration."""
    web = sandbox.work / "web"
    assert (web / "package.json").is_file(), (
        "web/package.json (the Bun workspace) does not exist"
    )
    if not (web / "node_modules").is_dir():
        # The sandbox points every registry at a closed local port, so this
        # install can only succeed from Bun's cache and never goes online.
        installed = sandbox.run(["bun", "install", "--frozen-lockfile"], web)
        assert installed.returncode == 0, (
            "web/ dependencies could not be installed offline from Bun's cache;"
            " install them as README describes before running the acceptance"
            f" test\n{_tail(installed.output)}"
        )
    # `bun x` runs the workspace's own Biome binary; with the registry closed
    # it cannot download one instead.
    formatted = sandbox.run(
        [
            "bun",
            "x",
            "biome",
            "format",
            "--write",
            *(path.as_posix() for path in paths),
        ],
        web,
    )
    assert formatted.returncode == 0, _tail(formatted.output)


def _ci_workflow_path(sandbox: Sandbox) -> Path:
    path = sandbox.work / ".github" / "workflows" / CI_WORKFLOW
    assert path.is_file(), f".github/workflows/{CI_WORKFLOW} does not exist"
    return path


def _run_pr_job(sandbox: Sandbox, job: str, labels: tuple[str, ...] = ()) -> JobResult:
    """Run one job of the pull request workflow against the staged pull request."""
    _ci_workflow_path(sandbox)
    return sandbox.run_job(CI_WORKFLOW, job, sandbox.pull_request_event(labels))


def _assert_passes(result: JobResult) -> None:
    assert result.conclusion == "success", _tail(result.log)


def _assert_fails(result: JobResult) -> None:
    assert result.conclusion == "failure", _tail(result.log)


def _require_mutmut_platform() -> None:
    """Skip, with the reason, where mutmut cannot run; never on the CI runner."""
    if not running_on_windows():
        return
    if os.environ.get("GITHUB_ACTIONS") == "true":
        pytest.fail("this criterion must run on the CI runner, which has to be Linux")
    pytest.skip(
        "mutmut does not run on Windows (README: run it on Linux or WSL); this"
        " criterion runs on the ubuntu runner of the python job",
    )


# --- Python probes


def _python_checks(
    sandbox: Sandbox,
    module: str | None = None,
    test: str | None = None,
) -> dict[str, str]:
    package = probes.python_package(sandbox.work)
    tests = probes.python_tests_dir(sandbox.work)
    return {
        _relative(sandbox, package / "acceptance_probe_checks.py"): module
        or probes.py_checks(),
        _relative(sandbox, tests / "test_acceptance_probe_checks_small.py"): (
            test or probes.py_checks_test()
        ),
    }


def _python_job_with(
    sandbox: Sandbox, module: str | None = None, test: str | None = None
) -> JobResult:
    sandbox.start_pull_request()
    _stage(sandbox, _python_checks(sandbox, module, test))
    return _run_pr_job(sandbox, "python")


# --- TypeScript probes

ECHO_USE = (("echo",), ('expect(echo("a")).toBe("a");',))


def _typescript_files(
    sandbox: Sandbox,
    extra: tuple[str, ...] = (),
    use: tuple[tuple[str, ...], tuple[str, ...]] = ((), ()),
    *,
    fail: bool = False,
    component: str | None = None,
) -> dict[str, str]:
    """Return the TypeScript probes; `use` is (test imports, test expectations)."""
    imports, expectations = use
    package = probes.first_web_package(sandbox.work)
    source = package / "src" / "acceptance-probe-checks.ts"
    tests = probes.typescript_tests_dir(package)
    specifier = probes.import_specifier(tests, source)
    files = {
        _relative(sandbox, source): probes.ts_checks(extra),
        _relative(
            sandbox, tests / "acceptance-probe-checks.small.test.ts"
        ): probes.ts_checks_test(
            specifier,
            imports,
            expectations,
            fail=fail,
        ),
    }
    react = probes.react_package(sandbox.work)
    component_source = react / "src" / "acceptance-probe-component.tsx"
    component_tests = probes.typescript_tests_dir(react)
    files[_relative(sandbox, component_source)] = component or probes.ts_component()
    files[
        _relative(
            sandbox, component_tests / "acceptance-probe-component.small.test.tsx"
        )
    ] = probes.ts_component_test(
        probes.import_specifier(component_tests, component_source)
    )
    return files


def _typescript_job_with(
    sandbox: Sandbox,
    files: dict[str, str],
    *,
    unformatted_line: str | None = None,
) -> JobResult:
    _stage(sandbox, files, typescript=True)
    if unformatted_line is not None:
        package = probes.first_web_package(sandbox.work)
        source = package / "src" / "acceptance-probe-checks.ts"
        with source.open("a", encoding="utf-8", newline="\n") as stream:
            stream.write(unformatted_line)
        sandbox.commit("unformatted line")
    return _run_pr_job(sandbox, "typescript")


# === Jobs


def test_pull_request_workflow_runs_on_every_pull_request() -> None:
    """ci-pull-request.yml is triggered by pull_request without a path filter."""
    path = ROOT / ".github" / "workflows" / CI_WORKFLOW
    assert path.is_file(), f".github/workflows/{CI_WORKFLOW} does not exist"
    triggers = load_yaml(path).get("on")
    names = {str(item) for item in sequence(triggers)} | set(mapping(triggers))
    if isinstance(triggers, str):
        names.add(triggers)
    assert "pull_request" in names
    settings = mapping(mapping(triggers).get("pull_request"))
    assert "paths" not in settings, "pull_request must not have a path filter"
    assert "paths-ignore" not in settings, "pull_request must not have a path filter"


def test_pull_request_workflow_runs_exactly_the_eight_jobs() -> None:
    """The check runs of ci-pull-request.yml are exactly the eight named jobs."""
    path = ROOT / ".github" / "workflows" / CI_WORKFLOW
    assert path.is_file(), f".github/workflows/{CI_WORKFLOW} does not exist"
    jobs = mapping(load_yaml(path).get("jobs"))
    names = sorted(job_check_name(job_id, mapping(job)) for job_id, job in jobs.items())
    assert names == sorted(JOBS)


def test_every_job_runs_for_a_pull_request(sandbox: Sandbox) -> None:
    """No job of ci-pull-request.yml is skipped by its `if:` on a pull request."""
    sandbox.start_pull_request()
    workflow = _ci_workflow_path(sandbox)
    runner = LocalRunner(
        sandbox.work,
        workflow,
        sandbox.pull_request_event(),
        sandbox.environment(),
        sandbox.temp,
    )
    skipped = [job for job in runner.jobs() if not runner.job_condition_holds(job)]
    assert skipped == []


def test_acceptance_tests_run_in_the_python_job() -> None:
    """The python job runs pytest on acceptance/, so these criteria hold in CI."""
    path = ROOT / ".github" / "workflows" / CI_WORKFLOW
    assert path.is_file(), f".github/workflows/{CI_WORKFLOW} does not exist"
    job = mapping(mapping(load_yaml(path).get("jobs")).get("python"))
    lines = [
        line for line in run_lines(job) if "pytest" in line and "acceptance" in line
    ]
    assert lines, "no run step of the python job runs pytest on acceptance/"


# === python job


def test_python_job_passes_on_the_unchanged_repository(sandbox: Sandbox) -> None:
    """Baseline: the python job succeeds when the pull request changes nothing."""
    sandbox.start_pull_request()
    sandbox.commit("no change")
    _assert_passes(_run_pr_job(sandbox, "python"))


def test_python_job_passes_on_a_clean_probe(sandbox: Sandbox) -> None:
    """Control: formatted, lint-clean, typed and tested code passes the python job."""
    _assert_passes(_python_job_with(sandbox))


def test_python_job_fails_on_a_file_ruff_format_would_change(sandbox: Sandbox) -> None:
    """A Python file that `ruff format --check` reports fails the python job."""
    _assert_fails(_python_job_with(sandbox, probes.py_checks(indent=8)))


def test_python_job_fails_on_a_ruff_violation(sandbox: Sandbox) -> None:
    """A rule outside ruff's defaults (ANN201) fails the python job: select is ALL."""
    _assert_fails(_python_job_with(sandbox, probes.py_checks(annotate_return=False)))


def _ruff_config() -> tuple[Path, dict[str, object]]:
    """Return the file that configures ruff for analysis/ and its ruff table.

    Any of the files ruff itself reads for analysis/ is accepted, in ruff's own
    order of precedence: ruff.toml, .ruff.toml, then pyproject.toml.
    """
    analysis = ROOT / "analysis"
    for name in ("ruff.toml", ".ruff.toml"):
        if (analysis / name).is_file():
            return analysis / name, mapping(
                tomllib.loads((analysis / name).read_text(encoding="utf-8"))
            )
    pyproject = analysis / "pyproject.toml"
    assert pyproject.is_file(), "analysis/pyproject.toml does not exist"
    tool = mapping(
        mapping(tomllib.loads(pyproject.read_text(encoding="utf-8"))).get("tool")
    )
    assert "ruff" in tool, "ruff is not configured for analysis/"
    return pyproject, mapping(tool["ruff"])


def _has_reason(text_lines: list[str], index: int) -> bool:
    """Whether a config line carries a comment, on itself or just above it."""
    comment = re.search(r"#\s*(\S.*)$", text_lines[index])
    if comment is not None:
        return True
    above = index - 1
    while above >= 0 and not text_lines[above].strip():
        above -= 1
    return above >= 0 and re.match(r"\s*#\s*\S", text_lines[above]) is not None


def _installed_ruff() -> str | None:
    """Return the ruff that analysis/ uses, if it is installed on this machine."""
    venv = ROOT / "analysis" / ".venv"
    for candidate in (venv / "bin" / "ruff", venv / "Scripts" / "ruff.exe"):
        if candidate.is_file():
            return str(candidate)
    return shutil.which("ruff")


# Ruff enables about 900 rules with ALL and about 60 by default; a few
# reasoned exclusions cannot bring ALL anywhere near this bound.
MINIMUM_RULES_UNDER_ALL = 500


def test_ruff_selects_all_rules_and_gives_a_reason_for_every_exclusion() -> None:
    """Ruff selects ALL; each rule it ignores has a reason in the config file.

    This holds the parenthesis of the criterion on ruff violations: `select =
    ["ALL"]`, with exclusions only where the configuration file gives a reason.
    Both are properties of that file, so the test reads it. The effective
    selection is also read from `ruff check --show-settings` where ruff is
    installed, so a setting elsewhere cannot narrow what the file declares.
    """
    path, ruff = _ruff_config()
    lint = mapping(ruff.get("lint"))
    assert lint.get("select", ruff.get("select")) == ["ALL"]
    codes = {
        str(code)
        for table in (ruff, lint)
        for key in ("ignore", "extend-ignore")
        for code in sequence(table.get(key))
    }
    codes |= {
        str(code)
        for table in (ruff, lint)
        for key in ("per-file-ignores", "extend-per-file-ignores")
        for entries in mapping(table.get(key)).values()
        for code in sequence(entries)
    }
    text_lines = path.read_text(encoding="utf-8").splitlines()
    unexplained = [
        code
        for code in sorted(codes)
        if not any(
            _has_reason(text_lines, index)
            for index, line in enumerate(text_lines)
            if f'"{code}"' in line or f"'{code}'" in line
        )
    ]
    assert unexplained == [], f"{path.name}: ignored without a reason: {unexplained}"
    ruff_executable = _installed_ruff()
    if ruff_executable is not None:
        settings = subprocess.run(  # noqa: S603 -- the arguments are fixed by this test
            [ruff_executable, "check", "--show-settings", "src"],
            cwd=ROOT / "analysis",
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
        enabled = re.search(
            r"linter\.rules\.enabled = \[(.*?)\n\]", settings.stdout, re.DOTALL
        )
        assert enabled is not None, _tail(settings.stdout + settings.stderr)
        count = len(re.findall(r"\([A-Z]+[0-9]+\)", enabled.group(1)))
        assert count >= MINIMUM_RULES_UNDER_ALL, f"ruff enables only {count} rules"


def test_python_job_fails_on_a_pyright_type_error(sandbox: Sandbox) -> None:
    """A type error that pyright reports fails the python job."""
    _assert_fails(_python_job_with(sandbox, probes.py_checks(return_text=True)))


def test_python_job_fails_on_an_error_only_strict_pyright_reports(
    sandbox: Sandbox,
) -> None:
    """A generic type without arguments, an error only in strict mode, fails the job."""
    _assert_fails(_python_job_with(sandbox, probes.py_checks(element_type="list")))


def test_python_job_fails_on_a_failing_pytest(sandbox: Sandbox) -> None:
    """A failing pytest test fails the python job."""
    _assert_fails(_python_job_with(sandbox, test=probes.py_checks_test(fail=True)))


def _python_coverage_job(
    sandbox: Sandbox, *, both_branches: bool, dead: bool
) -> JobResult:
    sandbox.start_pull_request()
    package = probes.python_package(sandbox.work)
    tests = probes.python_tests_dir(sandbox.work)
    files = {
        _relative(
            sandbox, package / "acceptance_probe_coverage.py"
        ): probes.py_coverage(),
        _relative(
            sandbox, tests / "test_acceptance_probe_coverage_small.py"
        ): probes.py_coverage_test(
            both_branches=both_branches,
            dead=dead,
        ),
    }
    _stage(sandbox, files)
    return _run_pr_job(sandbox, "python")


def test_python_job_passes_when_analysis_src_is_fully_covered(sandbox: Sandbox) -> None:
    """Control: the coverage probe, fully exercised, passes the python job."""
    _assert_passes(_python_coverage_job(sandbox, both_branches=True, dead=True))


def test_python_job_fails_when_line_coverage_is_below_80_percent(
    sandbox: Sandbox,
) -> None:
    """Line coverage below 80% fails the job while branch coverage is 100%."""
    _assert_fails(_python_coverage_job(sandbox, both_branches=True, dead=False))


def test_python_job_fails_when_branch_coverage_is_below_80_percent(
    sandbox: Sandbox,
) -> None:
    """Branch coverage near 50% fails the job while line coverage is 100%."""
    _assert_fails(_python_coverage_job(sandbox, both_branches=False, dead=True))


@pytest.mark.parametrize("case", sorted(probes.NOQA_UNREASONED))
def test_python_job_fails_on_noqa_without_a_reason(sandbox: Sandbox, case: str) -> None:
    """A `# noqa` with no ` -- reason`, or an empty one, fails the python job."""
    module = probes.py_checks(extra=(probes.NOQA_UNREASONED[case],))
    _assert_fails(_python_job_with(sandbox, module))


@pytest.mark.parametrize("case", sorted(probes.PYRIGHT_UNREASONED))
def test_python_job_fails_on_pyright_ignore_without_a_reason(
    sandbox: Sandbox, case: str
) -> None:
    """A `# pyright: ignore` with no ` -- reason`, or an empty one, fails the job."""
    module = probes.py_checks(extra=(probes.PYRIGHT_UNREASONED[case],))
    _assert_fails(_python_job_with(sandbox, module))


def test_python_job_accepts_noqa_with_a_reason(sandbox: Sandbox) -> None:
    """`# noqa: E501 -- <reason>` does not fail the python job."""
    module = probes.py_checks(extra=(probes.NOQA_REASONED,))
    _assert_passes(_python_job_with(sandbox, module))


def test_python_job_accepts_pyright_ignore_with_a_reason(sandbox: Sandbox) -> None:
    """`# pyright: ignore[rule] -- <reason>` does not fail the python job."""
    module = probes.py_checks(extra=(probes.PYRIGHT_REASONED,))
    _assert_passes(_python_job_with(sandbox, module))


# === typescript job


def test_typescript_job_passes_on_the_unchanged_repository(sandbox: Sandbox) -> None:
    """Baseline: the typescript job succeeds when the pull request changes nothing."""
    sandbox.start_pull_request()
    sandbox.commit("no change")
    _assert_passes(_run_pr_job(sandbox, "typescript"))


def test_typescript_job_passes_on_a_clean_probe(sandbox: Sandbox) -> None:
    """Control: formatted, lint-clean, typed and tested TypeScript passes the job."""
    sandbox.start_pull_request()
    _assert_passes(_typescript_job_with(sandbox, _typescript_files(sandbox)))


def test_typescript_job_fails_on_a_file_biome_would_reformat(sandbox: Sandbox) -> None:
    """A TypeScript file that Biome's formatter would change fails the job."""
    sandbox.start_pull_request()
    files = _typescript_files(sandbox)
    _assert_fails(
        _typescript_job_with(
            sandbox, files, unformatted_line="export const   spaced = 1;\n"
        )
    )


@pytest.mark.parametrize("rules", ["strictTypeChecked", "stylisticTypeChecked"])
def test_typescript_job_fails_on_a_typescript_eslint_violation(
    sandbox: Sandbox, rules: str
) -> None:
    """A typescript-eslint strictTypeChecked or stylisticTypeChecked violation fails."""
    sandbox.start_pull_request()
    extra, imports, expectations = probes.TS_VIOLATIONS[rules]
    files = _typescript_files(sandbox, extra, (imports, expectations))
    _assert_fails(_typescript_job_with(sandbox, files))


def test_typescript_job_fails_on_a_react_hooks_violation(sandbox: Sandbox) -> None:
    """A hook called after an early return (react-hooks) fails the typescript job."""
    sandbox.start_pull_request()
    files = _typescript_files(
        sandbox, component=probes.ts_component(conditional_hook=True)
    )
    _assert_fails(_typescript_job_with(sandbox, files))


def test_typescript_job_fails_on_a_jsx_a11y_violation(sandbox: Sandbox) -> None:
    """An image without alt text (jsx-a11y) fails the typescript job."""
    sandbox.start_pull_request()
    files = _typescript_files(sandbox, component=probes.ts_component(image_alt=False))
    _assert_fails(_typescript_job_with(sandbox, files))


@pytest.mark.parametrize(
    "option",
    ["type error", "strict", "noUncheckedIndexedAccess", "exactOptionalPropertyTypes"],
)
def test_typescript_job_fails_on_a_tsc_error(sandbox: Sandbox, option: str) -> None:
    """A type error, including ones only the required compiler options report, fails."""
    sandbox.start_pull_request()
    extra, imports, expectations = probes.TS_VIOLATIONS[option]
    files = _typescript_files(sandbox, extra, (imports, expectations))
    _assert_fails(_typescript_job_with(sandbox, files))


def test_typescript_job_fails_on_a_failing_vitest(sandbox: Sandbox) -> None:
    """A failing Vitest test fails the typescript job."""
    sandbox.start_pull_request()
    _assert_fails(_typescript_job_with(sandbox, _typescript_files(sandbox, fail=True)))


def _typescript_coverage_job(sandbox: Sandbox, **calls: bool) -> JobResult:
    sandbox.start_pull_request()
    package = probes.first_web_package(sandbox.work)
    source = package / "src" / "acceptance-probe-coverage.ts"
    tests = probes.typescript_tests_dir(package)
    files = {
        _relative(sandbox, source): probes.ts_coverage(),
        _relative(
            sandbox, tests / "acceptance-probe-coverage.small.test.ts"
        ): probes.ts_coverage_test(
            probes.import_specifier(tests, source),
            **calls,
        ),
    }
    return _typescript_job_with(sandbox, files)


def test_typescript_job_passes_when_web_src_is_fully_covered(sandbox: Sandbox) -> None:
    """Control: the coverage probe, fully exercised, passes the typescript job."""
    _assert_passes(_typescript_coverage_job(sandbox))


@pytest.mark.parametrize(
    "case",
    ["lines and statements", "branches", "functions"],
)
def test_typescript_job_fails_when_a_coverage_figure_is_below_80_percent(
    sandbox: Sandbox,
    case: str,
) -> None:
    """Any coverage figure below 80% fails the job while the others stay above it."""
    left_out = {
        "lines and statements": {"uncovered": False},
        "branches": {"false_branch": False},
        "functions": {"extras": False},
    }
    _assert_fails(_typescript_coverage_job(sandbox, **left_out[case]))


@pytest.mark.parametrize("form", ["next-line", "line", "block"])
def test_typescript_job_fails_on_eslint_disable_without_a_reason(
    sandbox: Sandbox, form: str
) -> None:
    """An eslint-disable directive without ` -- reason` fails the typescript job."""
    sandbox.start_pull_request()
    extra = probes.ts_eslint_disable(form, reasoned=False)
    files = _typescript_files(sandbox, extra, ECHO_USE)
    _assert_fails(_typescript_job_with(sandbox, files))


def test_typescript_job_fails_on_ts_expect_error_without_a_reason(
    sandbox: Sandbox,
) -> None:
    """A `@ts-expect-error` without ` -- reason` fails the typescript job."""
    sandbox.start_pull_request()
    files = _typescript_files(sandbox, probes.ts_expect_error(reasoned=False))
    _assert_fails(_typescript_job_with(sandbox, files))


@pytest.mark.parametrize("form", ["next-line", "line", "block"])
def test_typescript_job_accepts_eslint_disable_with_a_reason(
    sandbox: Sandbox, form: str
) -> None:
    """An eslint-disable directive with ` -- <reason>` does not fail the job."""
    sandbox.start_pull_request()
    extra = probes.ts_eslint_disable(form, reasoned=True)
    files = _typescript_files(sandbox, extra, ECHO_USE)
    _assert_passes(_typescript_job_with(sandbox, files))


def test_typescript_job_accepts_ts_expect_error_with_a_reason(sandbox: Sandbox) -> None:
    """`// @ts-expect-error -- <reason>` does not fail the typescript job."""
    sandbox.start_pull_request()
    files = _typescript_files(sandbox, probes.ts_expect_error(reasoned=True))
    _assert_passes(_typescript_job_with(sandbox, files))


# === mutation


def _mutation_python_job(sandbox: Sandbox, files: dict[str, str]) -> JobResult:
    _stage(sandbox, files)
    return _run_pr_job(sandbox, "mutation-python")


def test_mutation_python_fails_when_changed_code_scores_below_80_percent(
    sandbox: Sandbox,
) -> None:
    """A changed analysis/src file whose mutants no test detects fails the job."""
    _require_mutmut_platform()
    sandbox.start_pull_request()
    package = probes.python_package(sandbox.work)
    files = {
        _relative(sandbox, package / "acceptance_probe_untested.py"): probes.PY_UNTESTED
    }
    _assert_fails(_mutation_python_job(sandbox, files))


def test_mutation_python_passes_when_changed_code_scores_80_percent_or_more(
    sandbox: Sandbox,
) -> None:
    """Control: a changed file whose mutants are all killed passes the job."""
    _require_mutmut_platform()
    sandbox.start_pull_request()
    package = probes.python_package(sandbox.work)
    tests = probes.python_tests_dir(sandbox.work)
    files = {
        _relative(
            sandbox, package / "acceptance_probe_mutation.py"
        ): probes.PY_MUTATION,
        _relative(
            sandbox, tests / "test_acceptance_probe_mutation_small.py"
        ): probes.PY_MUTATION_TEST,
    }
    _assert_passes(_mutation_python_job(sandbox, files))


def test_mutation_python_passes_when_analysis_src_is_unchanged(
    sandbox: Sandbox,
) -> None:
    """A pull request that changes no analysis/src file passes mutation-python."""
    _require_mutmut_platform()
    sandbox.start_pull_request()
    _assert_passes(
        _mutation_python_job(sandbox, {"acceptance-probe.txt": "unrelated change\n"})
    )


def _mutation_typescript_job(sandbox: Sandbox, files: dict[str, str]) -> JobResult:
    _stage(sandbox, files, typescript=True)
    return _run_pr_job(sandbox, "mutation-typescript")


def test_mutation_typescript_fails_when_changed_code_scores_below_80_percent(
    sandbox: Sandbox,
) -> None:
    """A changed web/**/src file whose mutants no test detects fails the job."""
    sandbox.start_pull_request()
    package = probes.first_web_package(sandbox.work)
    files = {
        _relative(
            sandbox, package / "src" / "acceptance-probe-untested.ts"
        ): probes.TS_UNTESTED
    }
    _assert_fails(_mutation_typescript_job(sandbox, files))


def test_mutation_typescript_passes_when_changed_code_scores_80_percent_or_more(
    sandbox: Sandbox,
) -> None:
    """Control: a changed file whose mutants are all killed passes the job."""
    sandbox.start_pull_request()
    package = probes.first_web_package(sandbox.work)
    source = package / "src" / "acceptance-probe-mutation.ts"
    tests = probes.typescript_tests_dir(package)
    files = {
        _relative(sandbox, source): probes.TS_MUTATION,
        _relative(
            sandbox, tests / "acceptance-probe-mutation.small.test.ts"
        ): probes.ts_mutation_test(
            probes.import_specifier(tests, source),
        ),
    }
    _assert_passes(_mutation_typescript_job(sandbox, files))


def test_mutation_typescript_passes_when_web_src_is_unchanged(sandbox: Sandbox) -> None:
    """A pull request that changes no web/**/src file passes mutation-typescript."""
    sandbox.start_pull_request()
    _stage(sandbox, {"acceptance-probe.txt": "unrelated change\n"})
    _assert_passes(_run_pr_job(sandbox, "mutation-typescript"))


def _weekly_path(root: Path) -> Path:
    path = root / ".github" / "workflows" / WEEKLY_WORKFLOW
    assert path.is_file(), f".github/workflows/{WEEKLY_WORKFLOW} does not exist"
    return path


def test_mutation_weekly_can_be_started_by_hand() -> None:
    """mutation-weekly.yml has a workflow_dispatch trigger."""
    triggers = load_yaml(_weekly_path(ROOT)).get("on")
    names = {str(item) for item in sequence(triggers)} | set(mapping(triggers))
    if isinstance(triggers, str):
        names.add(triggers)
    assert "workflow_dispatch" in names


SCORE_LINE = r"(?im)^.*\b{language}\b.*?(\d+(?:\.\d+)?)\s*%.*$"


def _scores(summary: str) -> dict[str, float]:
    """Read the Python and TypeScript percentages from the job summaries."""
    scores: dict[str, float] = {}
    for language in ("Python", "TypeScript"):
        match = re.search(SCORE_LINE.format(language=language), summary)
        if match is not None:
            scores[language] = float(match.group(1))
    return scores


def _run_weekly(sandbox: Sandbox) -> tuple[str, list[str]]:
    _weekly_path(sandbox.work)
    results = sandbox.run_workflow(WEEKLY_WORKFLOW, sandbox.dispatch_event())
    summary = "\n".join(result.summary for result in results)
    return summary, sandbox.gh_calls()


def _issue_creations(calls: list[str]) -> list[str]:
    def creates_issue(call: str) -> bool:
        if re.search(r"\bissue\s+create\b", call):
            return True
        posts = re.search(
            r"(-X|--method)\s+POST\b|\s(-f|-F|--field|--raw-field|--input)\s", call
        )
        return call.startswith("api") and "/issues" in call and posts is not None

    return [call for call in calls if creates_issue(call)]


def test_mutation_weekly_reports_both_scores_in_the_job_summary(
    sandbox: Sandbox,
) -> None:
    """A manual run writes the Python and the TypeScript score to the job summary."""
    _require_mutmut_platform()
    sandbox.start_pull_request()
    summary, _ = _run_weekly(sandbox)
    assert set(_scores(summary)) == {"Python", "TypeScript"}, _tail(summary)


@pytest.mark.parametrize("language", ["Python", "TypeScript"])
def test_mutation_weekly_opens_one_issue_when_a_score_is_below_80_percent(
    sandbox: Sandbox,
    language: str,
) -> None:
    """With untested code on one side, the weekly run opens exactly one Issue."""
    _require_mutmut_platform()
    sandbox.start_pull_request()
    if language == "Python":
        package = probes.python_package(sandbox.work)
        untested = package / "acceptance_probe_untested.py"
        _stage(sandbox, {_relative(sandbox, untested): probes.PY_UNTESTED})
    else:
        package = probes.first_web_package(sandbox.work)
        untested = package / "src" / "acceptance-probe-untested.ts"
        _stage(
            sandbox, {_relative(sandbox, untested): probes.TS_UNTESTED}, typescript=True
        )
    summary, calls = _run_weekly(sandbox)
    threshold = 80
    assert _scores(summary).get(language, 100.0) < threshold, _tail(summary)
    assert len(_issue_creations(calls)) == 1, calls


def test_mutation_weekly_opens_no_issue_when_both_scores_reach_80_percent(
    sandbox: Sandbox,
) -> None:
    """Control: on the unchanged repository, the weekly run opens no Issue."""
    _require_mutmut_platform()
    sandbox.start_pull_request()
    _, calls = _run_weekly(sandbox)
    assert _issue_creations(calls) == [], calls


# === Markdown, workflows, secrets


def test_markdown_job_passes_on_clean_markdown(sandbox: Sandbox) -> None:
    """Control: a Markdown file without violations passes the markdown job."""
    sandbox.start_pull_request()
    _stage(sandbox, {"acceptance-probe.md": probes.MARKDOWN_CLEAN})
    _assert_passes(_run_pr_job(sandbox, "markdown"))


def test_markdown_job_fails_on_a_markdownlint_violation(sandbox: Sandbox) -> None:
    """A heading that skips a level (MD001) fails the markdown job."""
    sandbox.start_pull_request()
    _stage(sandbox, {"acceptance-probe.md": probes.MARKDOWN_VIOLATION})
    _assert_fails(_run_pr_job(sandbox, "markdown"))


WORKFLOW_PROBE = ".github/workflows/acceptance-probe.yml"


def test_workflows_job_passes_on_a_clean_workflow(sandbox: Sandbox) -> None:
    """Control: a SHA-pinned workflow that actionlint and zizmor accept passes."""
    sandbox.start_pull_request()
    _stage(sandbox, {WORKFLOW_PROBE: probes.workflow_probe()})
    _assert_passes(_run_pr_job(sandbox, "workflows"))


@pytest.mark.parametrize("ref", ["v4", "main", probes.CHECKOUT_SHA[:7]])
def test_workflows_job_fails_on_an_action_not_pinned_by_a_full_sha(
    sandbox: Sandbox, ref: str
) -> None:
    """An external action used at a tag, a branch or a short SHA fails the job."""
    sandbox.start_pull_request()
    _stage(sandbox, {WORKFLOW_PROBE: probes.workflow_probe(ref=ref)})
    _assert_fails(_run_pr_job(sandbox, "workflows"))


def test_workflows_job_fails_on_an_actionlint_violation(sandbox: Sandbox) -> None:
    """A job that needs a job that does not exist (actionlint) fails the job."""
    sandbox.start_pull_request()
    _stage(sandbox, {WORKFLOW_PROBE: probes.workflow_probe(needs="missing-job")})
    _assert_fails(_run_pr_job(sandbox, "workflows"))


def test_workflows_job_fails_on_a_zizmor_violation(sandbox: Sandbox) -> None:
    """A pull_request_target trigger (zizmor dangerous-triggers) fails the job."""
    sandbox.start_pull_request()
    _stage(
        sandbox, {WORKFLOW_PROBE: probes.workflow_probe(trigger="pull_request_target")}
    )
    _assert_fails(_run_pr_job(sandbox, "workflows"))


def test_secrets_job_passes_without_a_secret(sandbox: Sandbox) -> None:
    """Control: a commit without a secret passes the secrets job."""
    sandbox.start_pull_request()
    _stage(sandbox, {"acceptance-probe-settings.txt": "token = placeholder\n"})
    _assert_passes(_run_pr_job(sandbox, "secrets"))


def test_secrets_job_fails_on_a_committed_secret(sandbox: Sandbox) -> None:
    """A commit that adds a string gitleaks' default rules match fails the job."""
    sandbox.start_pull_request()
    _stage(sandbox, {"acceptance-probe-settings.txt": probes.secret_probe()})
    _assert_fails(_run_pr_job(sandbox, "secrets"))


def test_secrets_job_fails_on_a_secret_removed_by_a_later_commit(
    sandbox: Sandbox,
) -> None:
    """A secret added by one commit of the PR and removed by the next fails the job."""
    sandbox.start_pull_request()
    _stage(sandbox, {"acceptance-probe-settings.txt": probes.secret_probe()})
    _stage(sandbox, {"acceptance-probe-settings.txt": "token = placeholder\n"})
    _assert_fails(_run_pr_job(sandbox, "secrets"))


# === Acceptance Test lock

_LOCK_RESULTS: dict[str, JobResult] = {}


def _lock_job(sandbox: Sandbox, change: str, *, labeled: bool) -> JobResult:
    """Change an acceptance/ file that exists at the merge base and run the lock job."""
    key = f"{change}-{labeled}"
    if key in _LOCK_RESULTS:
        return _LOCK_RESULTS[key]
    sandbox.start_pull_request()
    target = sandbox.work / THIS_FILE
    if change == "modify":
        with target.open("a", encoding="utf-8", newline="\n") as stream:
            stream.write("# weakened by a pull request\n")
    elif change == "delete":
        target.unlink()
    elif change == "rename":
        sandbox.git(
            "mv", THIS_FILE, "acceptance/test_renamed_by_a_pull_request_medium.py"
        )
    elif change == "add":
        sandbox.write(
            "acceptance/test_added_by_a_pull_request_medium.py", '"""Added."""\n'
        )
    sandbox.commit(change)
    labels = (UNLOCK_LABEL,) if labeled else ()
    result = _run_pr_job(sandbox, "acceptance-lock", labels)
    _LOCK_RESULTS[key] = result
    return result


@pytest.mark.parametrize("change", ["modify", "delete", "rename"])
def test_acceptance_lock_fails_when_an_existing_acceptance_file_changes(
    sandbox: Sandbox,
    change: str,
) -> None:
    """Modifying, deleting or renaming an acceptance/ file of the merge base fails."""
    _assert_fails(_lock_job(sandbox, change, labeled=False))


def test_acceptance_lock_passes_when_files_are_only_added(sandbox: Sandbox) -> None:
    """A pull request that only adds files to acceptance/ passes acceptance-lock."""
    _assert_passes(_lock_job(sandbox, "add", labeled=False))


def test_acceptance_lock_counts_only_changes_since_the_merge_base(
    sandbox: Sandbox,
) -> None:
    """An acceptance/ change on main after the branch point is not the PR's change."""
    sandbox.start_pull_request()
    sandbox.write("acceptance/test_added_by_a_pull_request_medium.py", '"""Added."""\n')
    sandbox.commit("add")
    sandbox.advance_base(
        "acceptance/__init__.py", '"""Changed on main after the branch point."""\n'
    )
    _assert_passes(_run_pr_job(sandbox, "acceptance-lock"))


def test_acceptance_lock_passes_a_labeled_modification(sandbox: Sandbox) -> None:
    """With the atdd-unlock-approved label, modifying an acceptance/ file passes."""
    _assert_passes(_lock_job(sandbox, "modify", labeled=True))


@pytest.mark.parametrize("change", ["delete", "rename"])
def test_acceptance_lock_fails_a_labeled_deletion_or_rename(
    sandbox: Sandbox, change: str
) -> None:
    """Even with the label, deleting or renaming an acceptance/ file fails."""
    _assert_fails(_lock_job(sandbox, change, labeled=True))


def test_acceptance_lock_lists_labeled_changes_in_the_job_log(sandbox: Sandbox) -> None:
    """A change passed by the label is listed in the job's log."""
    result = _lock_job(sandbox, "modify", labeled=True)
    _assert_passes(result)
    assert THIS_FILE in result.log, _tail(result.log)


def test_acceptance_lock_lists_labeled_changes_in_the_job_summary(
    sandbox: Sandbox,
) -> None:
    """A change passed by the label is listed in the job's summary."""
    result = _lock_job(sandbox, "modify", labeled=True)
    _assert_passes(result)
    assert THIS_FILE in result.summary, _tail(result.summary)


# === README


def _readme() -> str:
    readme = ROOT / "README.md"
    assert readme.is_file(), "README.md does not exist"
    return readme.read_text(encoding="utf-8")


def _section(text: str, title: str) -> str:
    """Return the body of the first section whose heading contains title."""
    heading = re.compile(r"^(#{1,6})\s+(.*)$")
    collected: list[str] = []
    level = 0
    in_fence = False
    for line in text.splitlines():
        if line.lstrip().startswith(("```", "~~~")):
            in_fence = not in_fence
        match = None if in_fence else heading.match(line)
        if match is not None and level and len(match.group(1)) <= level:
            break
        if match is not None and not level and title.lower() in match.group(2).lower():
            level = len(match.group(1))
            continue
        if level:
            collected.append(line)
    assert level, f"README.md has no {title} section"
    return "\n".join(collected)


def _commands(section: str) -> list[str]:
    """Return the shell commands in the fenced code blocks of a README section."""
    commands: list[str] = []
    in_fence = False
    pending = ""
    for raw in section.splitlines():
        stripped = raw.strip()
        if stripped.startswith(("```", "~~~")):
            in_fence = not in_fence
            continue
        if not in_fence or not stripped or stripped.startswith("#"):
            continue
        line = stripped.removeprefix("$ ")
        if line.endswith("\\"):
            pending += line[:-1] + " "
            continue
        commands.append(" ".join((pending + line).split()))
        pending = ""
    return commands


def _available_commands() -> list[str]:
    readme = ROOT / "README.md"
    if not readme.is_file():
        return []
    try:
        return _commands(
            _section(readme.read_text(encoding="utf-8"), "Available Commands")
        )
    except AssertionError:
        return []


def _job_command_lines(job_id: str) -> set[str]:
    """Return the normalized command lines of a job, following local actions."""
    workflow = ROOT / ".github" / "workflows" / CI_WORKFLOW
    assert workflow.is_file(), f".github/workflows/{CI_WORKFLOW} does not exist"
    job = mapping(mapping(load_yaml(workflow).get("jobs")).get(job_id))
    collected = list(run_lines(job))
    for step in sequence(job.get("steps")):
        uses = str(mapping(step).get("uses", ""))
        if uses.startswith("./"):
            action_dir = ROOT / uses
            for name in ("action.yml", "action.yaml"):
                if (action_dir / name).is_file():
                    action = mapping(load_yaml(action_dir / name).get("runs"))
                    collected += run_lines(action)
    return {" ".join(line.split()) for line in collected if line.strip()}


@pytest.mark.parametrize("job", JOBS)
def test_readme_lists_a_check_command_of_each_job(job: str) -> None:
    """README's Available Commands lists the commands each job runs."""
    commands = set(_commands(_section(_readme(), "Available Commands")))
    shared = commands & _job_command_lines(job)
    assert shared, f"no command of the {job} job is listed in Available Commands"


@pytest.mark.parametrize("tool", ["gitleaks", "actionlint"])
def test_readme_explains_how_to_install_the_tool(tool: str) -> None:
    """README says how to install gitleaks and actionlint."""
    install = re.compile(
        r"install|インストール|brew |winget|scoop|go install|releases|download|apt",
        re.IGNORECASE,
    )
    found = [
        line
        for line in _readme().splitlines()
        if tool in line.lower() and install.search(line)
    ]
    assert found, f"README.md does not say how to install {tool}"


def test_readme_says_mutmut_runs_on_linux_or_wsl() -> None:
    """README says that mutmut is run on Linux or WSL."""
    paragraphs = re.split(r"\n\s*\n", _readme())
    found = [
        paragraph
        for paragraph in paragraphs
        if "mutmut" in paragraph and "Linux" in paragraph and "WSL" in paragraph
    ]
    assert found, "README.md does not say that mutmut runs on Linux or WSL"


NO_COMMANDS = "<README.md has no commands in Available Commands>"


@pytest.mark.parametrize("command", _available_commands() or [NO_COMMANDS])
def test_every_available_command_succeeds_on_an_unchanged_tree(
    sandbox: Sandbox,
    command: str,
) -> None:
    """Every command in Available Commands exits 0 on a tree without changes."""
    assert command != NO_COMMANDS, NO_COMMANDS
    if "mutmut" in command:
        _require_mutmut_platform()
    sandbox.start_pull_request()
    result = sandbox.bash(command + "\n")
    assert result.returncode == 0, _tail(result.output)
