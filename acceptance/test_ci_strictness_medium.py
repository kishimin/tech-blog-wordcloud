"""Acceptance test for Issue #13: weakening the pull request CI makes a test fail."""

# How a criterion is held
# -----------------------
# The CI is strict today, so each criterion is checked twice with one judgement:
# - on this repository, where it has to hold. This is the check that fails when a
#   later change weakens the setting;
# - on a throwaway copy weakened in the way the criterion names, where the
#   judgement has to notice. This keeps showing that the first check can fail.
# Settings are judged by reading what the CI really uses (ci_strictness.py). The
# ESLint and unread-file criteria are judged by the conclusion of the
# `typescript` job, reproduced as in test_dev_foundation_ci_medium.py.
#
# The forms of workflow, script and configuration that can be followed, and the
# wording the tests depend on, are listed at the top of ci_strictness.py.
#
# Why this is Medium: it uses the file system, local git repositories and local
# processes, and opens no connection to GitHub or a package registry
# (sandbox_repository.py closes them). It assumes what README's setup installs.
# The scenarios share one sandbox, so they must not run in parallel.

# pyright: strict

from __future__ import annotations

import json
import os
from typing import TYPE_CHECKING

import pytest
import yaml

from acceptance import ci_strictness as ci
from acceptance import dev_foundation_probes as probes
from acceptance.local_actions import load_yaml, mapping
from acceptance.sandbox_repository import ROOT, SANDBOX_MARKER, Sandbox

if TYPE_CHECKING:
    from pathlib import Path

    from acceptance.local_actions import JobResult

if os.environ.get(SANDBOX_MARKER) == "1":
    pytest.skip(
        "this run is a job reproduced inside the acceptance test's own sandbox;"
        " running the acceptance test again there would recurse",
        allow_module_level=True,
    )

OUTPUT_TAIL = 6000
JUST_BELOW = 79


@pytest.fixture(scope="session")
def sandbox(tmp_path_factory: pytest.TempPathFactory) -> Sandbox:
    """Provide a throwaway repository with the web dependencies installed."""
    box = Sandbox(tmp_path_factory.mktemp("issue-13"))
    box.create()
    # Every registry is closed in the sandbox: this succeeds only from Bun's cache.
    installed = box.run(["bun", "install", "--frozen-lockfile"], box.work / "web")
    assert installed.returncode == 0, (
        "web/ dependencies could not be installed offline from Bun's cache; run the"
        f" python job's install and bun_cache commands first\n{installed.output}"
    )
    return box


# === README


def test_readme_lists_every_check_command_of_every_job() -> None:
    """Available Commands has each command of each job, except the installs."""
    commands = ci.check_commands(ROOT)
    assert [job for job, found in commands.items() if not found] == []
    assert ci.unlisted_commands(ROOT) == []


def test_removing_any_one_command_from_readme_is_noticed(tmp_path: Path) -> None:
    """Whichever check command README loses, that command is reported."""
    # Two jobs may share a command, which README then loses for both.
    commands = {
        command for found in ci.check_commands(ROOT).values() for command in found
    }
    copy = ci.copy_ci_files(ROOT, tmp_path / "copy")
    readme = (copy / "README.md").read_text(encoding="utf-8")
    noticed: dict[str, set[str]] = {}
    for command in commands:
        (copy / "README.md").write_text(readme, encoding="utf-8")
        ci.remove_from_readme(copy, command)
        noticed[command] = set(ci.unlisted_commands(copy))
    assert noticed == {command: {command} for command in commands}


# === pull_request triggers


def test_pull_request_workflow_runs_on_every_required_event() -> None:
    """`types` has the five events, and no branch filter excludes a pull request."""
    assert ci.trigger_violations(ROOT) == []


def _with_pull_request(root: Path, target: Path, changes: dict[str, object]) -> Path:
    """Copy the CI and change settings of `pull_request`; None removes one."""
    copy = ci.copy_ci_files(root, target)
    workflow = load_yaml(copy / ci.CI_WORKFLOW)
    settings = {**mapping(mapping(workflow["on"])["pull_request"]), **changes}
    workflow["on"] = {
        "pull_request": {
            key: value for key, value in settings.items() if value is not None
        }
    }
    (copy / ci.CI_WORKFLOW).write_text(yaml.safe_dump(workflow), encoding="utf-8")
    return copy


@pytest.mark.parametrize("event", ci.REQUIRED_TYPES)
def test_removing_an_event_from_types_is_noticed(tmp_path: Path, event: str) -> None:
    """Without one of the five events in `types`, that event is reported."""
    types = [name for name in ci.REQUIRED_TYPES if name != event]
    copy = _with_pull_request(ROOT, tmp_path / "copy", {"types": types})
    assert ci.trigger_violations(copy) == [f"types lacks {event}"]


def test_removing_types_altogether_is_noticed(tmp_path: Path) -> None:
    """Without `types`, GitHub's default leaves out labeled and unlabeled."""
    copy = _with_pull_request(ROOT, tmp_path / "copy", {"types": None})
    assert ci.trigger_violations(copy) == [
        "types lacks labeled",
        "types lacks unlabeled",
    ]


@pytest.mark.parametrize("key", ["branches", "branches-ignore"])
def test_adding_a_branch_filter_is_noticed(tmp_path: Path, key: str) -> None:
    """A `branches` or `branches-ignore` filter on `pull_request` is reported."""
    copy = _with_pull_request(ROOT, tmp_path / "copy", {key: ["main"]})
    assert ci.trigger_violations(copy) == [f"{key} filters pull requests"]


# === How the CI's commands are read (small inputs, without the sandbox)

WEB: dict[str, object] = {"working-directory": "web"}
COVERAGE = {"cov": "vitest run --coverage"}
VITEST_COVERAGE = ["vitest", "run", "--coverage"]


def _tree(
    root: Path,
    run: str,
    scripts: dict[str, str] | None = None,
    settings: dict[str, dict[str, object]] | None = None,
) -> Path:
    """Write a workflow whose jobs run one step, and web/package.json.

    `settings` adds keys to the "step", the "job" or the "workflow".
    """
    extra = settings or {}
    body = {"steps": [{"run": run, **extra.get("step", {})}], **extra.get("job", {})}
    jobs = {"typescript": body, "mutation-typescript": body}
    path = root / ci.CI_WORKFLOW
    path.parent.mkdir(parents=True)
    path.write_text(
        yaml.safe_dump({"jobs": jobs, **extra.get("workflow", {})}), "utf-8"
    )
    (root / "web").mkdir()
    package = json.dumps({"scripts": scripts or {}})
    (root / "web" / "package.json").write_text(package, "utf-8")
    return root


@pytest.mark.parametrize(
    ("run", "scripts"),
    [
        ("bun run --cwd web cov", COVERAGE),
        ("bun --cwd=web cov", COVERAGE),
        ("cd web && bun run cov", COVERAGE),
        ("cd web\nbun run cov", COVERAGE),
        ("cd web && bunx vitest run --coverage", {"vitest": "echo skipped"}),
        ("cd web && bun x vitest run --coverage", {"vitest": "echo skipped"}),
        ("bun run --cwd web vitest", {"vitest": "vitest run --coverage"}),
        ("bun run --cwd web vitest run --coverage", {}),
        ("bun run --cwd web all", {**COVERAGE, "all": "tsc && bun run cov"}),
        ("bun run --cwd web cov # don't skip", COVERAGE),
        ("echo a # don't\nbun run --cwd web cov", COVERAGE),
        ("cat <<E\ndon't\nE\nbun run --cwd web cov", COVERAGE),
        ("if [ -s x ]; then CI=1 bun run --cwd web cov; fi", COVERAGE),
        ("bun run --cwd web cov > a.log 2>&1", COVERAGE),
        ("cd web; vitest run 2>&1 --coverage>a.log", {}),
    ],
)
def test_the_command_that_starts_a_tool_is_found(
    tmp_path: Path, run: str, scripts: dict[str, str]
) -> None:
    """Each usual way to write the step leads to the same command in web/."""
    root = _tree(tmp_path, run, scripts)
    assert ci.tool_calls(root, "typescript", "vitest") == [
        ci.ToolCall(root / "web", VITEST_COVERAGE)
    ]


@pytest.mark.parametrize("level", ["step", "job", "workflow"])
def test_the_working_directory_is_followed(tmp_path: Path, level: str) -> None:
    """`working-directory` of the step, or of either `defaults.run`, is used."""
    in_defaults: dict[str, object] = {"defaults": {"run": WEB}}
    setting = WEB if level == "step" else in_defaults
    root = _tree(tmp_path, "bun run cov", COVERAGE, {level: setting})
    assert ci.tool_calls(root, "typescript", "vitest") == [
        ci.ToolCall(root / "web", VITEST_COVERAGE)
    ]


def test_a_cd_inside_a_package_script_is_followed(tmp_path: Path) -> None:
    """The tool is judged where the script starts it, not where the script is."""
    scripts = {"cov": "cd app && vitest run --coverage"}
    root = _tree(tmp_path, "bun run --cwd web cov", scripts)
    assert ci.tool_calls(root, "typescript", "vitest") == [
        ci.ToolCall(root / "web" / "app", VITEST_COVERAGE)
    ]


@pytest.mark.parametrize(
    ("run", "scripts"),
    [
        # Bun's own test runner, not the package script.
        ("cd web && bun test", {"test": "vitest run --coverage"}),
        ("bun run --cwd web cov", {"cov": "bun run cov"}),
        ("bun run --cwd web a", {"a": "bun run b", "b": "bun run a"}),
        ("uv run python -m checks vitest > vitest", {}),
        ("echo 'vitest run --coverage", {}),
    ],
)
def test_a_command_that_does_not_start_the_tool_is_not_taken_for_it(
    tmp_path: Path, run: str, scripts: dict[str, str]
) -> None:
    """A name in passing, an endless script or an unreadable line is no start."""
    root = _tree(tmp_path, run, scripts)
    assert ci.coverage_threshold_violations(Sandbox(tmp_path), root) == [
        "the typescript job does not run Vitest"
    ]


@pytest.mark.parametrize(
    "line",
    [
        "uv sync --locked --project analysis --no-dev",
        "bun install --frozen-lockfile --cwd web",
        "bun --cwd web install && bunx playwright install chromium",
        "bun x playwright install --with-deps chromium",
    ],
)
def test_a_line_that_only_installs_is_an_install(line: str) -> None:
    """Installing dependencies, however it is written, need not be in README."""
    assert ci.is_install(line)


@pytest.mark.parametrize(
    "line",
    [
        "bun install && actionlint",
        "bun install || true",
        "bun run install",
        "bun run playwright install",
        "bunx playwright test",
        "uv run --project analysis pytest",
        "echo 'uv sync",
    ],
)
def test_a_line_that_does_anything_else_is_a_check(line: str) -> None:
    """A line that may check something has to be in README."""
    assert not ci.is_install(line)


@pytest.mark.parametrize(
    "command",
    [
        "stryker run loose.json",
        "stryker run --incremental loose.json",
        "stryker run --logLevel=info loose.json",
        "stryker run --mutate a.ts loose.json",
        "stryker run loose.json>a.log",
    ],
)
@pytest.mark.parametrize("script", ["mutation", "stryker"])
def test_a_loose_stryker_configuration_is_found_wherever_it_is_named(
    tmp_path: Path, command: str, script: str
) -> None:
    """The file the command names counts, not the strict default beside it."""
    root = _tree(tmp_path, f"bun run --cwd web {script}", {script: command})
    for name, value in (("stryker.config.json", 80), ("loose.json", JUST_BELOW)):
        text = json.dumps({"thresholds": {"break": value}})
        (root / "web" / name).write_text(text, "utf-8")
    assert ci.mutation_break_violations(Sandbox(tmp_path), root) == [
        f"Stryker's break is {JUST_BELOW}"
    ]


@pytest.mark.parametrize(
    ("suffix", "prefix"),
    [(".json", ""), (".mjs", "export default "), (".cjs", "module.exports = ")],
)
def test_each_form_of_stryker_configuration_can_be_read_and_weakened(
    tmp_path: Path, suffix: str, prefix: str
) -> None:
    """A strict configuration passes in each form, and lowering it is noticed."""
    root = _tree(tmp_path, "cd web && bunx stryker run")
    config = root / "web" / f"stryker.config{suffix}"
    config.write_text(prefix + '{ "thresholds": { "break": 80 } }', "utf-8")
    box = Sandbox(tmp_path)
    assert ci.mutation_break_violations(box, root) == []
    ci.set_stryker_break(box, config, JUST_BELOW)
    assert ci.mutation_break_violations(box, root) == [
        f"Stryker's break is {JUST_BELOW}"
    ]


def test_the_shorthand_for_full_coverage_is_strict() -> None:
    """`thresholds: { 100: true }` holds every figure; false holds none."""
    assert ci.threshold_violations({"100": True}) == []
    assert len(ci.threshold_violations({"100": False})) == len(ci.COVERAGE_METRICS)


# === Coverage thresholds


def test_typescript_job_holds_every_coverage_figure_at_80_percent(
    sandbox: Sandbox,
) -> None:
    """The thresholds in effect in the typescript job are all 80 or more."""
    sandbox.start_pull_request()
    assert ci.coverage_threshold_violations(sandbox, sandbox.work) == []


def test_lowering_or_removing_any_one_coverage_threshold_is_noticed(
    sandbox: Sandbox,
) -> None:
    """A threshold of 79, or none, is reported for each of the four figures."""
    sandbox.start_pull_request()
    web = sandbox.work / "web"
    # Changed in place, so that whatever the configuration imports is there.
    files = [web / "package.json", web / "vitest.config.ts"]
    noticed: list[list[str]] = []
    expected: list[list[str]] = []
    for metric in ci.COVERAGE_METRICS:
        # A command line flag (`thresholds.lines=80`) or a setting (`lines: 80`).
        lowered = rf"(\b{metric}\s*[=:]\s*)\d+"
        removed = rf"(?:--coverage\.thresholds\.)?\b{metric}\s*[=:]\s*\d+,?"
        for pattern, replacement, effective in (
            (lowered, rf"\g<1>{JUST_BELOW}", JUST_BELOW),
            (removed, "", None),
        ):
            with ci.restored(files):
                ci.replace_in_files(files, pattern, replacement)
                noticed.append(ci.coverage_threshold_violations(sandbox, sandbox.work))
            expected.append([f"{metric} threshold is {effective}"])
    assert noticed == expected


# === Stryker's break


def test_mutation_typescript_breaks_below_80_percent(sandbox: Sandbox) -> None:
    """The `break` that the mutation-typescript job uses is 80 or more."""
    sandbox.start_pull_request()
    assert ci.mutation_break_violations(sandbox, sandbox.work) == []


@pytest.mark.parametrize("value", [JUST_BELOW, None])
def test_lowering_or_removing_stryker_break_is_noticed(
    sandbox: Sandbox, value: int | None
) -> None:
    """A `break` of 79, or none (Stryker then never fails), is reported."""
    sandbox.start_pull_request()
    calls = ci.tool_calls(sandbox.work, "mutation-typescript", "stryker")
    configs = {config for call in calls for config in ci.stryker_config_files(call)}
    with ci.restored(list(configs)):
        for config in configs:
            ci.set_stryker_break(sandbox, config, value)
        violations = ci.mutation_break_violations(sandbox, sandbox.work)
    assert set(violations) == {f"Stryker's break is {value}"}


# === The typescript job


def _run_typescript_job(sandbox: Sandbox, files: dict[Path, str]) -> JobResult:
    """Add formatted files to the staged pull request and run the job on it."""
    for path, content in files.items():
        sandbox.write(path.relative_to(sandbox.work).as_posix(), content)
    formatted = sandbox.run(
        ["bun", "x", "biome", "format", "--write", *(p.as_posix() for p in files)],
        sandbox.work / "web",
    )
    assert formatted.returncode == 0, formatted.output
    sandbox.commit("acceptance probe")
    event = sandbox.pull_request_event()
    return sandbox.run_job(ci.CI_WORKFLOW.name, "typescript", event)


# strictTypeChecked has this rule; recommendedTypeChecked, stylisticTypeChecked and
# ESLint's own recommended set do not. That the job accepts the probe once the
# configuration is weakened shows it, whatever typescript-eslint is installed.
STRICT_ONLY_RULE = "@typescript-eslint/no-unnecessary-boolean-literal-compare"
STRICT_ONLY_PROBE = probes.lines(
    "export const isOn = (flag: boolean): boolean => flag === true;"
)


def _strict_only_files(sandbox: Sandbox) -> dict[Path, str]:
    package = probes.first_web_package(sandbox.work)
    source = package / "src" / "acceptance-probe-strict-only.ts"
    tests = probes.typescript_tests_dir(package)
    return {
        source: STRICT_ONLY_PROBE,
        tests / "acceptance-probe-strict-only.small.test.ts": probes.lines(
            'import { expect, test } from "vitest";',
            f'import {{ isOn }} from "{probes.import_specifier(tests, source)}";',
            "",
            'test("reads the flag", () => {',
            "  expect(isOn(true)).toBe(true);",
            "});",
        ),
    }


def test_typescript_job_fails_on_a_violation_of_a_strict_only_rule(
    sandbox: Sandbox,
) -> None:
    """Code that only strictTypeChecked rejects fails the typescript job."""
    sandbox.start_pull_request()
    result = _run_typescript_job(sandbox, _strict_only_files(sandbox))
    assert result.conclusion == "failure", result.log[-OUTPUT_TAIL:]
    assert STRICT_ONLY_RULE in result.log, result.log[-OUTPUT_TAIL:]


def test_recommended_type_checked_would_let_the_violation_through(
    sandbox: Sandbox,
) -> None:
    """With recommendedTypeChecked the job passes, so the test above would fail."""
    sandbox.start_pull_request()
    config = [sandbox.work / "web" / "eslint.config.mjs"]
    ci.replace_in_files(config, r"\bstrictTypeChecked\b", "recommendedTypeChecked")
    # A reasoned suppression of a strict-only rule, which the design allows, would
    # be reported as unused under the weaker set and fail the job for that reason.
    ci.replace_in_files(
        config,
        r"(\breportUnusedDisableDirectives:\s*)[^,}\s]+",
        r'\g<1>"off"',
        required=False,
    )
    result = _run_typescript_job(sandbox, _strict_only_files(sandbox))
    assert result.conclusion == "success", result.log[-OUTPUT_TAIL:]


# Enough code to bring every figure of all of web/**/src below 80% on its own,
# until the workspace has about four times as much covered code as this.
UNREAD_FUNCTIONS = 600


def _unread_source(package: Path) -> Path:
    """Return where to add the file: below src/, and .tsx where React is used.

    With one test per package, a `coverage.include` narrowed to one package, to .ts
    or to the top directory of src/ leaves out at least one of the files.
    """
    manifest = (package / "package.json").read_text(encoding="utf-8")
    suffix = ".tsx" if '"react"' in manifest else ".ts"
    return package / "src" / "acceptance-probe" / f"unread{suffix}"


def _unread_file() -> str:
    parts: list[str] = []
    for index in range(UNREAD_FUNCTIONS):
        parts += [
            f"const step{index} = (flag: boolean): number => {{",
            "  let total = 0;",
            "  if (flag) {",
            *(["    total += 1;"] * 3),
            "  } else {",
            *(["    total -= 1;"] * 3),
            "  }",
            "  return total;",
            "};",
        ]
    return probes.lines(
        *parts,
        "const steps = [",
        *(f"  step{index}," for index in range(UNREAD_FUNCTIONS)),
        "];",
        "export const runSteps = (flag: boolean): number =>",
        "  steps.reduce((sum, step) => sum + step(flag), 0);",
    )


def _unread_file_is_noticed(result: JobResult) -> bool:
    """Whether the job failed because every coverage figure is below 80%."""
    figures = ci.failed_thresholds(result.log)
    return (
        result.failed
        and set(figures) == set(ci.COVERAGE_METRICS)
        and max(figures.values()) < ci.MINIMUM_PERCENT
    )


@pytest.mark.parametrize("name", [path.name for path in probes.web_packages(ROOT)])
def test_typescript_job_fails_when_an_unread_file_lowers_the_coverage(
    sandbox: Sandbox, name: str
) -> None:
    """In each package, a src file that no test imports takes every figure down."""
    sandbox.start_pull_request()
    files = {_unread_source(sandbox.work / "web" / name): _unread_file()}
    result = _run_typescript_job(sandbox, files)
    assert _unread_file_is_noticed(result), result.log[-OUTPUT_TAIL:]


def test_typescript_job_passes_when_the_same_file_is_tested(sandbox: Sandbox) -> None:
    """Control: the same file, run by a test, passes the typescript job."""
    sandbox.start_pull_request()
    package = probes.first_web_package(sandbox.work)
    source = _unread_source(package)
    tests = probes.typescript_tests_dir(package)
    files = {
        source: _unread_file(),
        tests / "acceptance-probe-unread.small.test.ts": probes.lines(
            'import { expect, test } from "vitest";',
            f'import {{ runSteps }} from "{probes.import_specifier(tests, source)}";',
            "",
            'test("runs every step both ways", () => {',
            "  expect(runSteps(true) + runSteps(false)).toBe(0);",
            "});",
        ),
    }
    result = _run_typescript_job(sandbox, files)
    assert result.conclusion == "success", result.log[-OUTPUT_TAIL:]


def test_no_coverage_include_would_let_the_unread_file_through(
    sandbox: Sandbox,
) -> None:
    """Without `coverage.include`, the unread file is no longer noticed."""
    sandbox.start_pull_request()
    config = sandbox.work / "web" / "vitest.config.ts"
    ci.replace_in_files(
        [config],
        r"(\bcoverage:\s*\{(?:(?!\binclude:).)*)include:\s*\[[^\]]*\],?",
        r"\g<1>",
    )
    files = {
        _unread_source(probes.first_web_package(sandbox.work)): _unread_file(),
        config: config.read_text(encoding="utf-8"),
    }
    result = _run_typescript_job(sandbox, files)
    # Not "the job passes": without `include`, helpers outside src/ that the tests
    # load are measured too, and may one day take a figure below 80% on their own.
    # The job has to get as far as the coverage, though, for this to mean anything.
    reached_coverage = result.conclusion == "success" or ci.failed_thresholds(
        result.log
    )
    assert reached_coverage, result.log[-OUTPUT_TAIL:]
    assert not _unread_file_is_noticed(result), result.log[-OUTPUT_TAIL:]
