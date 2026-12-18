"""Mutation scores follow docs/design.md 7.1 for both tools."""

import pytest

from tech_blog_wordcloud.ci.mutation_score import (
    THRESHOLD,
    mutmut_score,
    percentage,
    stryker_score,
)


def test_the_threshold_is_80_percent() -> None:
    """The gate of every mutation run is 80%."""
    assert THRESHOLD == pytest.approx(80.0)


def test_percentage_is_detected_over_all_mutants() -> None:
    """Detected mutants divided by detected plus undetected, in percent."""
    assert percentage(detected=3, undetected=1) == pytest.approx(75.0)


def test_percentage_without_mutants_is_complete() -> None:
    """Nothing to mutate means nothing survived."""
    assert percentage(detected=0, undetected=0) == pytest.approx(100.0)


def test_mutmut_counts_killed_and_timeout_as_detected() -> None:
    """Killed and timed-out mutants are detected; survived and untested are not."""
    stats = {
        "killed": 6,
        "timeout": 2,
        "survived": 1,
        "no_tests": 1,
        "skipped": 5,
        "suspicious": 5,
        "total": 20,
    }

    assert mutmut_score(stats) == pytest.approx(80.0)


def test_mutmut_ignores_mutants_that_were_not_selected() -> None:
    """Mutants that were never run (total minus the counted ones) do not weigh."""
    stats = {"killed": 1, "timeout": 0, "survived": 0, "no_tests": 0, "total": 500}

    assert mutmut_score(stats) == pytest.approx(100.0)


def test_mutmut_without_a_count_reads_it_as_zero() -> None:
    """A statistic that mutmut leaves out counts as zero."""
    assert mutmut_score({"killed": 1, "survived": 1}) == pytest.approx(50.0)


def _report(*statuses: str) -> dict[str, object]:
    return {
        "files": {
            "app/src/a.ts": {"mutants": [{"status": s} for s in statuses[:2]]},
            "app/src/b.ts": {"mutants": [{"status": s} for s in statuses[2:]]},
        }
    }


def test_stryker_counts_killed_and_timeout_as_detected() -> None:
    """Killed and timed-out mutants are detected; survived and uncovered are not."""
    report = _report("Killed", "Timeout", "Survived", "NoCoverage")

    assert stryker_score(report) == pytest.approx(50.0)


def test_stryker_sums_the_mutants_of_every_file() -> None:
    """Every file of the report counts toward one score."""
    report = _report("Killed", "Killed", "Killed", "Survived")

    assert stryker_score(report) == pytest.approx(75.0)


def test_stryker_ignores_mutants_that_cannot_be_judged() -> None:
    """Compile errors, runtime errors and ignored mutants do not weigh."""
    report = _report("Killed", "CompileError", "RuntimeError", "Ignored")

    assert stryker_score(report) == pytest.approx(100.0)


def test_stryker_report_without_files_is_complete() -> None:
    """A report with no mutants scores 100%."""
    assert stryker_score({"files": {}}) == pytest.approx(100.0)
    assert stryker_score({}) == pytest.approx(100.0)
