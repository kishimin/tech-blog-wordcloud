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
    assert pytest.approx(80.0) == THRESHOLD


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


@pytest.mark.parametrize("missing", ["killed", "survived", "no_tests", "timeout"])
def test_mutmut_statistics_without_a_count_are_an_error(missing: str) -> None:
    """A renamed or absent count must not read as zero and pass the gate."""
    stats = {"killed": 1, "survived": 1, "no_tests": 0, "timeout": 0, "total": 2}
    del stats[missing]

    with pytest.raises(ValueError, match=missing):
        mutmut_score(stats)


def test_mutmut_with_mutants_but_no_verdict_is_an_error() -> None:
    """Mutants that all crashed or were never judged are not a perfect score."""
    stats = {
        "killed": 0,
        "survived": 0,
        "no_tests": 0,
        "timeout": 0,
        "suspicious": 9,
        "segfault": 3,
        "total": 12,
    }

    with pytest.raises(ValueError, match="no mutant"):
        mutmut_score(stats)


def test_mutmut_without_any_mutant_is_complete() -> None:
    """A run that created no mutant has nothing left undetected."""
    stats = {"killed": 0, "survived": 0, "no_tests": 0, "timeout": 0, "total": 0}

    assert mutmut_score(stats) == pytest.approx(100.0)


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


def test_stryker_report_without_the_files_key_is_an_error() -> None:
    """A report in another shape must not read as a perfect score."""
    with pytest.raises(ValueError, match="files"):
        stryker_score({})
