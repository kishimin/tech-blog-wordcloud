"""The CI commands work as the workflows call them: no options, in the checkout."""

import json
import sys
from pathlib import Path

import pytest

from tech_blog_wordcloud.ci import (
    acceptance_lock,
    changes,
    coverage_gate,
    mutation_python,
    mutation_weekly,
    suppression,
)
from tech_blog_wordcloud.ci.git import run_git

IDENTITY = ("-c", "user.name=test", "-c", "user.email=test@example.invalid")
NOQA = "# no" + "qa"


def _git(repo: Path, *args: str) -> str:
    return run_git(repo, *IDENTITY, "-c", "commit.gpgsign=false", *args)


def _commit_file(repo: Path, relative: str, content: str) -> None:
    path = repo / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", f"write {relative}")


@pytest.fixture
def checkout(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Create a checkout like the one CI makes: `origin/main` exists and is HEAD~."""
    _git(tmp_path, "init", "-q", "-b", "main")
    _commit_file(tmp_path, "acceptance/test_a.py", "ORIGINAL = 1\n")
    _git(tmp_path, "update-ref", "refs/remotes/origin/main", "HEAD")
    _git(tmp_path, "checkout", "-q", "-b", "feature")
    monkeypatch.chdir(tmp_path)
    return tmp_path


def test_lock_compares_with_origin_main_in_the_current_directory(
    checkout: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """With no option the lock judges the checkout against `origin/main`."""
    _commit_file(checkout, "acceptance/test_a.py", "WEAKENED = 1\n")
    monkeypatch.setattr(sys, "argv", ["acceptance_lock"])
    monkeypatch.delenv("LABELS", raising=False)

    assert acceptance_lock.main() == 1


@pytest.mark.usefixtures("checkout")
def test_lock_without_changes_passes_as_the_workflow_calls_it(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A branch without changes passes with the real environment and arguments."""
    monkeypatch.setattr(sys, "argv", ["acceptance_lock"])
    monkeypatch.delenv("LABELS", raising=False)

    assert acceptance_lock.main() == 0


def test_changes_compares_with_origin_main_in_the_current_directory(
    checkout: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """With no option the changed sources are those since `origin/main`."""
    _commit_file(checkout, "web/app/src/a.ts", "export const a = 1;\n")
    monkeypatch.setattr(sys, "argv", ["changes", "stryker"])

    assert changes.main() == 0
    assert capsys.readouterr().out == "app/src/a.ts\n"


@pytest.mark.usefixtures("checkout")
def test_changes_rejects_an_unknown_target(monkeypatch: pytest.MonkeyPatch) -> None:
    """Only the targets the workflows use are accepted."""
    monkeypatch.setattr(sys, "argv", ["changes", "everything"])

    with pytest.raises(SystemExit):
        changes.main()


@pytest.mark.usefixtures("checkout")
def test_mutation_python_without_changed_modules_passes_as_the_workflow_calls_it(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """With no option the run compares with `origin/main` and finds nothing to do."""
    monkeypatch.setattr(sys, "argv", ["mutation_python"])

    assert mutation_python.main() == 0
    assert "nothing to mutate" in capsys.readouterr().out


def test_suppression_scans_the_current_directory_by_default(
    checkout: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """With no argument the checkout the command runs in is scanned."""
    _commit_file(checkout, "bad.py", f"VALUE = 1  {NOQA}: E501\n")
    monkeypatch.setattr(sys, "argv", ["suppression"])

    assert suppression.main() == 1


@pytest.mark.usefixtures("checkout")
def test_suppression_takes_the_root_from_the_command_line(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The first argument names the root, wherever the command runs."""
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    _git(elsewhere, "init", "-q", "-b", "main")
    monkeypatch.setattr(sys, "argv", ["suppression", str(elsewhere)])

    assert suppression.main() == 0


def test_coverage_gate_takes_the_report_from_the_command_line(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The first argument names the JSON report."""
    report = tmp_path / "coverage.json"
    totals = {
        "covered_lines": 0,
        "num_statements": 10,
        "covered_branches": 0,
        "num_branches": 10,
    }
    report.write_text(json.dumps({"totals": totals}), encoding="utf-8")
    monkeypatch.setattr(sys, "argv", ["coverage_gate", str(report)])

    assert coverage_gate.main() == 1


def test_weekly_takes_its_options_from_the_command_line(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Both reports are named on the command line, and the environment is real."""
    mutmut = tmp_path / "mutmut.json"
    mutmut.write_text(
        json.dumps({"killed": 1, "timeout": 0, "survived": 0, "no_tests": 0}),
        encoding="utf-8",
    )
    stryker = tmp_path / "stryker.json"
    stryker.write_text(json.dumps({"files": {}}), encoding="utf-8")
    monkeypatch.delenv("GITHUB_STEP_SUMMARY", raising=False)
    monkeypatch.setattr(
        sys, "argv", ["weekly", "--mutmut", str(mutmut), "--stryker", str(stryker)]
    )

    assert mutation_weekly.main() == 0
