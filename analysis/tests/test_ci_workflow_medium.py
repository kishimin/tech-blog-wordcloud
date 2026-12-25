"""The workflow and README keep the checks strict and agree with each other."""

import json
import os
import re
import shutil
import subprocess
import tomllib
from fnmatch import fnmatch
from pathlib import Path
from typing import cast

import pytest
import yaml

# Not a fixed number of parents: mutmut runs a copy of this file from
# analysis/mutants/tests, one level deeper than the original.
ROOT = next(
    parent
    for parent in Path(__file__).resolve().parents
    if (parent / ".github").is_dir()
)
WORKFLOWS = ROOT / ".github" / "workflows"
SANDBOX_MARKER = "TECH_BLOG_WORDCLOUD_ACCEPTANCE_SANDBOX"
# Steps that only prepare a job; every other command is a check README must list.
SETUP_COMMANDS = frozenset(
    {
        "uv sync --locked --project analysis",
        "bun install --frozen-lockfile --cwd web",
    }
)

type Mapping = dict[str, object]


def _load(path: Path) -> Mapping:
    return cast("Mapping", yaml.safe_load(path.read_text(encoding="utf-8")))


def _jobs(workflow: str) -> dict[str, Mapping]:
    return cast("dict[str, Mapping]", _load(WORKFLOWS / workflow)["jobs"])


def _steps(job: Mapping) -> list[Mapping]:
    return cast("list[Mapping]", job["steps"])


def _run_lines(workflow: str, job: str) -> list[str]:
    """Return the commands of a job, one per line, with whitespace normalized."""
    lines: list[str] = []
    for step in _steps(_jobs(workflow)[job]):
        run = step.get("run")
        if isinstance(run, str):
            lines.extend(" ".join(line.split()) for line in run.splitlines())
    return [line for line in lines if line]


def _ci_line(job: str, containing: str) -> str:
    [line] = [
        line for line in _run_lines("ci-pull-request.yml", job) if containing in line
    ]
    return line


def _readme_commands() -> set[str]:
    """Return the commands in the code blocks of README's Available Commands."""
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    section = text.split("## Available Commands", 1)[1].split("\n## ", 1)[0]
    blocks = re.findall(r"```bash\n(.*?)```", section, re.DOTALL)
    return {
        " ".join(line.split())
        for block in blocks
        for line in block.splitlines()
        if line.strip()
    }


def _bash() -> str:
    bash = shutil.which("bash")
    if bash is None:
        pytest.skip("bash is not installed")
    return bash


def _bash_status(script: str, cwd: Path, env: dict[str, str]) -> int:
    completed = subprocess.run(  # noqa: S603 -- the script comes from this repository
        [_bash(), "-c", script],
        cwd=cwd,
        env={**os.environ, **env},
        capture_output=True,
        check=False,
    )
    return completed.returncode


def test_readme_lists_every_check_command_of_the_pull_request_workflow() -> None:
    """Every `run` line except the installs is in README's Available Commands."""
    listed = _readme_commands()
    missing = [
        f"{job}: {line}"
        for job in _jobs("ci-pull-request.yml")
        for line in _run_lines("ci-pull-request.yml", job)
        if line not in SETUP_COMMANDS and line not in listed
    ]

    assert missing == []


@pytest.mark.parametrize("name", ["test_x.py", "x_test.py", "test_x_small.py"])
def test_pytest_collects_test_files_without_a_size_suffix(name: str) -> None:
    """A failing test must not be skipped for lacking `_small` or `_medium`."""
    config = tomllib.loads((ROOT / "analysis" / "pyproject.toml").read_text("utf-8"))
    patterns = cast(
        "list[str]", config["tool"]["pytest"]["ini_options"]["python_files"]
    )

    assert any(fnmatch(name, pattern) for pattern in patterns)


def test_vitest_collects_test_files_without_a_size_suffix() -> None:
    """The Vitest include has no size in it, and covers `src` as well as `tests`."""
    text = (ROOT / "web" / "vitest.config.ts").read_text(encoding="utf-8")

    assert '"*/{src,tests}/**/*.{test,spec}.{ts,tsx}"' in text


@pytest.mark.parametrize(
    "config", ["stryker.config.json", "stryker.weekly.config.json"]
)
def test_stryker_leaves_out_tests_that_live_beside_the_sources(config: str) -> None:
    """Tests under `src` are collected now, so they must not be mutated."""
    text = (ROOT / "web" / config).read_text(encoding="utf-8")

    assert '"!*/src/**/*.{test,spec}.{ts,tsx}"' in text


def test_the_python_coverage_gate_measures_all_of_analysis_src() -> None:
    """Files that no test imports must count as uncovered."""
    config = tomllib.loads((ROOT / "analysis" / "pyproject.toml").read_text("utf-8"))

    assert "--cov=analysis/src" in _ci_line("python", "pytest analysis/tests")
    assert config["tool"]["coverage"]["run"]["source"] == ["analysis/src"]
    assert config["tool"]["coverage"]["report"]["include_namespace_packages"] is True


def test_mutmut_mutates_all_of_analysis_src() -> None:
    """The mutation run covers every package under `src`, not only one."""
    config = tomllib.loads((ROOT / "analysis" / "pyproject.toml").read_text("utf-8"))

    assert config["tool"]["mutmut"]["source_paths"] == ["src/"]


@pytest.mark.parametrize("command", ["ruff format --check", "ruff check"])
def test_ruff_checks_the_acceptance_tests_too(command: str) -> None:
    """Python files outside `analysis/` are formatted and linted as well."""
    line = _ci_line("python", f"{command} ")

    assert line.endswith(" analysis acceptance")


def test_the_acceptance_tests_may_use_assert_and_are_type_checked() -> None:
    """Tests there state expectations with `assert`, and pyright strict covers them."""
    config = tomllib.loads((ROOT / "analysis" / "pyproject.toml").read_text("utf-8"))
    ignores = cast(
        "dict[str, list[str]]", config["tool"]["ruff"]["lint"]["per-file-ignores"]
    )

    assert ignores["**/acceptance/**"] == ["S101"]
    assert "../acceptance" in config["tool"]["pyright"]["include"]


def test_secrets_scan_ignores_inline_allowances_and_merge_commit_diffs() -> None:
    """`gitleaks:allow` in a line is no way out, and merge commits are scanned."""
    line = _ci_line("secrets", "gitleaks")

    assert "--ignore-gitleaks-allow" in line
    assert "--diff-merges=first-parent" in line


def test_secrets_scan_allows_nothing_but_the_access_audience() -> None:
    """The one approved exception is the whole value that wrangler.jsonc deploys."""
    config = tomllib.loads((ROOT / ".gitleaks.toml").read_text(encoding="utf-8"))
    wrangler = (ROOT / "web" / "wrangler.jsonc").read_text(encoding="utf-8")
    [audience] = re.findall(r'"ACCESS_AUD": "([0-9a-f]{64})"', wrangler)

    # Compared as a whole: a disabled rule or a second exception fails here too.
    [allowlist] = config.pop("allowlists")
    assert config == {"extend": {"useDefault": True}}
    assert allowlist.pop("description")
    assert allowlist == {"regexes": [f"^{audience}$"]}


def test_workflows_job_forbids_the_inline_zizmor_escape(tmp_path: Path) -> None:
    """A `zizmor: ignore` comment under .github fails the check; none passes."""
    line = _ci_line("workflows", "grep")
    workflow = tmp_path / ".github" / "workflows" / "w.yml"
    workflow.parent.mkdir(parents=True)
    workflow.write_text("on: push\n", encoding="utf-8")

    assert _bash_status(line, tmp_path, {}) == 0

    marker = "zizmor" + ": ignore[unpinned-uses]"
    workflow.write_text(f"uses: a/b@v1 # {marker}\n", encoding="utf-8")

    assert _bash_status(line, tmp_path, {}) != 0


def test_the_zizmor_escape_check_fails_when_grep_itself_fails(tmp_path: Path) -> None:
    """A missing `.github` is an error of grep, which must not count as a pass."""
    line = _ci_line("workflows", "grep")

    assert _bash_status(line, tmp_path, {}) != 0


def _acceptance_line() -> str:
    return _ci_line("python", "pytest acceptance")


@pytest.mark.parametrize(
    ("pytest_status", "environment", "expected"),
    [
        (5, {SANDBOX_MARKER: "1"}, 0),
        (5, {SANDBOX_MARKER: ""}, 1),
        (1, {SANDBOX_MARKER: "1"}, 1),
        (0, {}, 0),
    ],
)
def test_nothing_collected_passes_only_inside_the_sandbox(
    tmp_path: Path, pytest_status: int, environment: dict[str, str], expected: int
) -> None:
    """Exit code 5 of the acceptance run is a pass only with the sandbox marker."""
    line = _acceptance_line()
    after_pytest = line.split(" || ", 1)[1]
    script = f"(exit {pytest_status}) || {after_pytest}"
    env = {SANDBOX_MARKER: "", **environment}

    assert bool(_bash_status(script, tmp_path, env)) is bool(expected)


@pytest.mark.parametrize("workflow", ["ci-pull-request.yml", "mutation-weekly.yml"])
def test_tool_versions_are_pinned_in_every_workflow(workflow: str) -> None:
    """Bun and uv are installed at an exact version, not whatever is latest."""
    uses = [
        (cast("str", step["uses"]), cast("Mapping", step.get("with", {})))
        for job in _jobs(workflow).values()
        for step in _steps(job)
        if "uses" in step
    ]
    bun = [options for name, options in uses if name.startswith("oven-sh/setup-bun@")]
    uv = [options for name, options in uses if name.startswith("astral-sh/setup-uv@")]

    assert all(options.get("bun-version") == "1.3.13" for options in bun)
    assert all(
        re.fullmatch(r"\d+\.\d+\.\d+", str(options.get("version", "")))
        for options in uv
    )


def test_stryker_runs_in_one_line_that_skips_an_empty_change_list() -> None:
    """The weekly-independent mutation job keeps its whole logic in one command."""
    assert _ci_line("mutation-typescript", "bun run") == (
        "[ ! -s changed-web-sources.txt ] || bun run --cwd web mutation --mutate"
        ' "$(cat changed-web-sources.txt)"'
    )


def test_the_weekly_stryker_run_names_its_configuration_as_an_argument() -> None:
    """Stryker takes the configuration file by position and has no option for it."""
    package = cast(
        "dict[str, dict[str, str]]",
        json.loads((ROOT / "web" / "package.json").read_text(encoding="utf-8")),
    )

    assert package["scripts"]["mutation:weekly"] == (
        "stryker run stryker.weekly.config.json"
    )
