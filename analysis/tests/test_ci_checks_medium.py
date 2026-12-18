"""The CI checks run against real git repositories and files (medium)."""

import json
import sys
from collections.abc import Sequence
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
from tech_blog_wordcloud.ci.changes import changed_paths
from tech_blog_wordcloud.ci.git import run_git
from tech_blog_wordcloud.ci.mutation_python import Completed, run_command

NOQA = "# no" + "qa"
IDENTITY = ("-c", "user.name=test", "-c", "user.email=test@example.invalid")


def _git(repo: Path, *args: str) -> str:
    return run_git(repo, *IDENTITY, "-c", "commit.gpgsign=false", *args)


def _write(repo: Path, relative: str, content: str) -> None:
    path = repo / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def _commit(repo: Path, message: str) -> None:
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", message)


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    """Create a repository whose `main` branch holds one approved test."""
    _git(tmp_path, "init", "-q", "-b", "main")
    _write(tmp_path, "acceptance/test_a.py", "ORIGINAL = 1\n")
    _write(tmp_path, "analysis/src/tech_blog_wordcloud/old.py", "OLD = 1\n")
    _write(tmp_path, "notes.txt", "notes\n")
    _commit(tmp_path, "base")
    _git(tmp_path, "checkout", "-q", "-b", "feature")
    return tmp_path


def test_run_git_returns_the_output_of_the_command(repo: Path) -> None:
    """The output of git comes back as text."""
    assert run_git(repo, "rev-parse", "--abbrev-ref", "HEAD").strip() == "feature"


def test_run_git_fails_loudly_when_git_fails(repo: Path) -> None:
    """A failing git command is an error, not an empty answer."""
    with pytest.raises(RuntimeError, match="not-a-command"):
        run_git(repo, "not-a-command")


def test_changed_paths_lists_what_the_branch_added_modified_and_renamed(
    repo: Path,
) -> None:
    """Added, modified and renamed files count; deleted ones are gone."""
    _write(repo, "added.txt", "new\n")
    _write(repo, "notes.txt", "changed notes\n")
    _git(repo, "mv", "analysis/src/tech_blog_wordcloud/old.py", "moved.py")
    _git(repo, "rm", "-q", "acceptance/test_a.py")
    _commit(repo, "change")

    assert sorted(changed_paths(repo, "main")) == ["added.txt", "moved.py", "notes.txt"]


def test_changed_paths_counts_only_the_branch_since_the_merge_base(
    repo: Path,
) -> None:
    """A change that lands on main after the branch point is not the branch's."""
    _write(repo, "branch.txt", "branch\n")
    _commit(repo, "branch")
    _git(repo, "checkout", "-q", "main")
    _write(repo, "main.txt", "main\n")
    _commit(repo, "main moves on")
    _git(repo, "checkout", "-q", "feature")

    assert changed_paths(repo, "main") == ["branch.txt"]


def test_changed_paths_is_empty_without_changes(repo: Path) -> None:
    """A branch that changed nothing has no changed paths."""
    assert changed_paths(repo, "main") == []


def test_changes_main_lists_the_changed_web_sources_for_stryker(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Stryker is given the changed sources, comma-separated, relative to web/."""
    _write(repo, "web/app/src/a.ts", "export const a = 1;\n")
    _write(repo, "web/app/src/b.tsx", "export const b = 2;\n")
    _write(repo, "web/app/tests/a.small.test.ts", "export {};\n")
    _commit(repo, "web sources")

    code = changes.main(["stryker", "--base", "main"], root=repo)

    assert code == 0
    assert capsys.readouterr().out == "app/src/a.ts,app/src/b.tsx\n"


def test_changes_main_prints_nothing_when_no_web_source_changed(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """An empty answer tells the workflow there is nothing to mutate."""
    _write(repo, "notes.txt", "changed\n")
    _commit(repo, "notes only")

    code = changes.main(["stryker", "--base", "main"], root=repo)

    assert code == 0
    assert capsys.readouterr().out == ""


def test_lock_passes_a_branch_that_only_adds_acceptance_files(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Adding an Acceptance Test is allowed."""
    _write(repo, "acceptance/test_b.py", "NEW = 1\n")
    _commit(repo, "add")

    code = acceptance_lock.main(["--base", "main"], root=repo, environ={})

    assert code == 0
    assert (
        capsys.readouterr().out
        == "The approved tests of the merge base are unchanged.\n"
    )


def test_lock_fails_a_modified_acceptance_file(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Editing an existing Acceptance Test fails and names the file."""
    _write(repo, "acceptance/test_a.py", "WEAKENED = 1\n")
    _commit(repo, "weaken")

    code = acceptance_lock.main(["--base", "main"], root=repo, environ={})

    assert code == 1
    assert capsys.readouterr().out == (
        "These approved tests may not change:\nacceptance/test_a.py: modified\n"
    )


def test_lock_fails_a_renamed_acceptance_file(repo: Path) -> None:
    """Renaming an existing Acceptance Test fails."""
    _git(repo, "mv", "acceptance/test_a.py", "acceptance/test_z.py")
    _commit(repo, "rename")

    assert acceptance_lock.main(["--base", "main"], root=repo, environ={}) == 1


def test_lock_ignores_what_main_changed_after_the_branch_point(repo: Path) -> None:
    """Only the branch's own changes are judged."""
    _git(repo, "checkout", "-q", "main")
    _write(repo, "acceptance/test_a.py", "MAIN EDIT = 1\n")
    _commit(repo, "main edits")
    _git(repo, "checkout", "-q", "feature")
    _write(repo, "other.txt", "other\n")
    _commit(repo, "other")

    assert acceptance_lock.main(["--base", "main"], root=repo, environ={}) == 0


def test_lock_lets_a_labeled_modification_through_and_lists_it(
    repo: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """With the label the edit passes; the file is listed in the log and summary."""
    summary = tmp_path.parent / f"{tmp_path.name}-summary.md"
    _write(repo, "acceptance/test_a.py", "APPROVED = 1\n")
    _commit(repo, "approved rewrite")

    code = acceptance_lock.main(
        ["--base", "main", "--labels", "bug,atdd-unlock-approved"],
        root=repo,
        environ={"GITHUB_STEP_SUMMARY": str(summary)},
    )

    assert code == 0
    listing = "Edited with the atdd-unlock-approved label:\n- `acceptance/test_a.py`\n"
    assert capsys.readouterr().out == listing
    assert summary.read_text(encoding="utf-8") == listing


def test_lock_reads_the_labels_from_the_environment(repo: Path) -> None:
    """The workflow passes the labels in LABELS, so the command line stays fixed."""
    _write(repo, "acceptance/test_a.py", "APPROVED = 1\n")
    _commit(repo, "approved rewrite")

    code = acceptance_lock.main(
        ["--base", "main"],
        root=repo,
        environ={"LABELS": "bug,atdd-unlock-approved"},
    )

    assert code == 0


def test_lock_prefers_the_labels_option_to_the_environment(repo: Path) -> None:
    """An explicit option wins over the environment."""
    _write(repo, "acceptance/test_a.py", "APPROVED = 1\n")
    _commit(repo, "approved rewrite")

    code = acceptance_lock.main(
        ["--base", "main", "--labels", "bug"],
        root=repo,
        environ={"LABELS": "atdd-unlock-approved"},
    )

    assert code == 1


def test_lock_fails_a_labeled_deletion(repo: Path) -> None:
    """The label never approves a deletion."""
    _git(repo, "rm", "-q", "acceptance/test_a.py")
    _commit(repo, "delete")

    code = acceptance_lock.main(
        ["--base", "main", "--labels", "atdd-unlock-approved"], root=repo, environ={}
    )

    assert code == 1


def test_suppression_scan_passes_reasoned_comments(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A repository whose suppressions all have reasons passes."""
    _git(tmp_path, "init", "-q", "-b", "main")
    _write(tmp_path, "ok.py", f"VALUE = 1  {NOQA}: E501 -- a long URL\n")

    assert suppression.main([str(tmp_path)]) == 0
    assert capsys.readouterr().out == ""


def test_suppression_scan_reports_the_file_and_line(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A suppression without a reason fails and is reported as path:line."""
    _git(tmp_path, "init", "-q", "-b", "main")
    _write(tmp_path, "pkg/bad.py", f"FIRST = 1\nSECOND = 2  {NOQA}: E501\n")

    assert suppression.main([str(tmp_path)]) == 1
    assert "pkg/bad.py:2: noqa without a reason" in capsys.readouterr().out.replace(
        "\\", "/"
    )


def test_suppression_scan_skips_ignored_files(tmp_path: Path) -> None:
    """Files that git ignores (virtual environments) are not scanned."""
    _git(tmp_path, "init", "-q", "-b", "main")
    _write(tmp_path, ".gitignore", ".venv/\n")
    _write(tmp_path, ".venv/lib/vendor.py", f"VALUE = 1  {NOQA}: E501\n")

    assert suppression.main([str(tmp_path)]) == 0


def test_suppression_scan_covers_untracked_files(tmp_path: Path) -> None:
    """A new file that is not yet committed is scanned too."""
    _git(tmp_path, "init", "-q", "-b", "main")
    _write(tmp_path, "new.py", f"VALUE = 1  {NOQA}: E501\n")

    assert suppression.main([str(tmp_path)]) == 1


def test_suppression_scan_reads_only_python_files(tmp_path: Path) -> None:
    """Other files may mention the markers freely."""
    _git(tmp_path, "init", "-q", "-b", "main")
    _write(tmp_path, "README.md", f"Use `{NOQA}: E501` sparingly.\n")

    assert suppression.main([str(tmp_path)]) == 0


def _coverage_file(tmp_path: Path, totals: dict[str, int]) -> Path:
    path = tmp_path / "coverage.json"
    path.write_text(json.dumps({"totals": totals}), encoding="utf-8")
    return path


def test_coverage_gate_passes_a_report_at_80_percent(tmp_path: Path) -> None:
    """The gate reads the totals of coverage.py's JSON report."""
    path = _coverage_file(
        tmp_path,
        {
            "covered_lines": 80,
            "num_statements": 100,
            "covered_branches": 8,
            "num_branches": 10,
        },
    )

    assert coverage_gate.main([str(path)]) == 0


def test_coverage_gate_fails_and_explains_a_low_figure(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A figure below 80% fails the gate with a message."""
    path = _coverage_file(
        tmp_path,
        {
            "covered_lines": 100,
            "num_statements": 100,
            "covered_branches": 1,
            "num_branches": 10,
        },
    )

    assert coverage_gate.main([str(path)]) == 1
    assert capsys.readouterr().out == "branch coverage 10.0% is below 80%\n"


def test_run_command_returns_the_exit_code_and_the_output(tmp_path: Path) -> None:
    """Both streams of the command end up in the output."""
    script = "import sys; print('out'); print('err', file=sys.stderr); sys.exit(3)"

    completed = run_command(tmp_path)([sys.executable, "-c", script])

    assert completed.returncode == 3
    assert "out" in completed.output
    assert "err" in completed.output


def test_run_command_runs_in_the_given_directory(tmp_path: Path) -> None:
    """The command starts in the directory it was prepared for."""
    completed = run_command(tmp_path)(
        [sys.executable, "-c", "import os; print(os.getcwd())"]
    )

    assert Path(completed.output.strip()).resolve() == tmp_path.resolve()


def _fake_mutmut(stats: dict[str, int], calls: list[Sequence[str]]):  # noqa: ANN202 -- a closure type adds nothing here
    def run(args: Sequence[str]) -> Completed:
        calls.append(tuple(args))
        if args[-1] == "export-cicd-stats":
            target = Path("mutants")
            target.mkdir(exist_ok=True)
            (target / "mutmut-cicd-stats.json").write_text(
                json.dumps(stats), encoding="utf-8"
            )
        return Completed(0, "")

    return run


def test_mutation_python_main_does_nothing_when_no_module_changed(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A branch that touches no analysis/src file passes without running mutmut."""
    _write(repo, "web/app/src/a.ts", "export const a = 1;\n")
    _commit(repo, "web only")
    calls: list[Sequence[str]] = []

    code = mutation_python.main(
        ["--base", "main"], root=repo, run=_fake_mutmut({}, calls)
    )

    assert code == 0
    assert calls == []
    assert (
        capsys.readouterr().out
        == "No analysis/src module changed; nothing to mutate.\n"
    )


def test_mutation_python_main_scores_the_changed_modules(
    repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """The changed module is mutated and its score gates the run."""
    _write(repo, "analysis/src/tech_blog_wordcloud/new.py", "NEW = 1\n")
    _commit(repo, "new module")
    (repo / "analysis").mkdir(exist_ok=True)
    monkeypatch.chdir(repo / "analysis")
    calls: list[Sequence[str]] = []
    stats = {"killed": 1, "timeout": 0, "survived": 1, "no_tests": 0}

    code = mutation_python.main(
        ["--base", "main"], root=repo, run=_fake_mutmut(stats, calls)
    )

    assert code == 1
    assert calls[0][-2:] == ("run", "tech_blog_wordcloud.new.*")
    assert capsys.readouterr().out == (
        "Python mutation score of the changed modules: 50.0% (gate: 80%)\n"
    )


def test_weekly_reports_the_scores_in_the_job_summary(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Both scores go to stdout and to the job summary file."""
    mutmut = tmp_path / "mutmut.json"
    mutmut.write_text(
        json.dumps({"killed": 9, "timeout": 0, "survived": 1, "no_tests": 0}),
        encoding="utf-8",
    )
    stryker = tmp_path / "stryker.json"
    stryker.write_text(
        json.dumps({"files": {"a.ts": {"mutants": [{"status": "Killed"}]}}}),
        encoding="utf-8",
    )
    summary = tmp_path / "summary.md"

    code = mutation_weekly.main(
        ["--mutmut", str(mutmut), "--stryker", str(stryker)],
        environ={"GITHUB_STEP_SUMMARY": str(summary)},
    )

    assert code == 0
    assert "- Python: 90.0%" in capsys.readouterr().out
    assert "- TypeScript: 100.0%" in summary.read_text(encoding="utf-8")


def test_weekly_fails_with_one_and_writes_the_issue_body_below_the_gate(
    tmp_path: Path,
) -> None:
    """Exit code 1 tells the workflow to open an Issue; its body is written."""
    mutmut = tmp_path / "mutmut.json"
    mutmut.write_text(
        json.dumps({"killed": 1, "timeout": 0, "survived": 9, "no_tests": 0}),
        encoding="utf-8",
    )
    stryker = tmp_path / "stryker.json"
    stryker.write_text(json.dumps({"files": {}}), encoding="utf-8")
    body = tmp_path / "issue.md"

    code = mutation_weekly.main(
        ["--mutmut", str(mutmut), "--stryker", str(stryker), "--issue-body", str(body)],
        environ={},
    )

    assert code == 1
    assert "Python" in body.read_text(encoding="utf-8")
    assert "10.0%" in body.read_text(encoding="utf-8")


def test_weekly_writes_no_issue_body_when_both_scores_are_healthy(
    tmp_path: Path,
) -> None:
    """No Issue means no body file."""
    mutmut = tmp_path / "mutmut.json"
    mutmut.write_text(
        json.dumps({"killed": 1, "timeout": 0, "survived": 0, "no_tests": 0}),
        encoding="utf-8",
    )
    stryker = tmp_path / "stryker.json"
    stryker.write_text(json.dumps({"files": {}}), encoding="utf-8")
    body = tmp_path / "issue.md"

    code = mutation_weekly.main(
        ["--mutmut", str(mutmut), "--stryker", str(stryker), "--issue-body", str(body)],
        environ={},
    )

    assert code == 0
    assert not body.exists()


def test_suppression_scan_covers_type_stubs(tmp_path: Path) -> None:
    """A `.pyi` file is Python source for the checkers, so it is scanned."""
    _git(tmp_path, "init", "-q", "-b", "main")
    _write(tmp_path, "stubs/lib.pyi", f"VALUE: int  {NOQA}: E501\n")

    assert suppression.main([str(tmp_path)]) == 1
