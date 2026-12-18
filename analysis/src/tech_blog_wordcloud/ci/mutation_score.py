"""The mutation score of docs/design.md 7.1, for mutmut and Stryker.

Detected mutants are the killed and timed-out ones; undetected are the survived
and the uncovered ones. The score is detected over both.
"""

from collections.abc import Mapping
from typing import cast

THRESHOLD = 80.0
STRYKER_DETECTED = frozenset({"Killed", "Timeout"})
STRYKER_UNDETECTED = frozenset({"Survived", "NoCoverage"})


def percentage(*, detected: int, undetected: int) -> float:
    """Return the share of detected mutants in percent; no mutants score 100."""
    total = detected + undetected
    return 100.0 if total == 0 else detected / total * 100.0


def _count(stats: Mapping[str, int], key: str) -> int:
    if key not in stats:
        message = f"the mutmut statistics have no {key!r} count"
        raise ValueError(message)
    return stats[key]


def mutmut_score(stats: Mapping[str, int]) -> float:
    """Return the score from `mutmut export-cicd-stats`."""
    detected = _count(stats, "killed") + _count(stats, "timeout")
    undetected = _count(stats, "survived") + _count(stats, "no_tests")
    if stats.get("total", 0) > 0 and detected + undetected == 0:
        message = "mutmut created mutants but no mutant was detected or undetected"
        raise ValueError(message)
    return percentage(detected=detected, undetected=undetected)


def stryker_score(report: Mapping[str, object]) -> float:
    """Return the score from Stryker's JSON report."""
    if "files" not in report:
        message = "the Stryker report has no 'files' entry"
        raise ValueError(message)
    files = cast("Mapping[str, Mapping[str, object]]", report["files"])
    statuses = [
        cast("str", mutant["status"])
        for file in files.values()
        for mutant in cast("list[Mapping[str, object]]", file["mutants"])
    ]
    return percentage(
        detected=sum(status in STRYKER_DETECTED for status in statuses),
        undetected=sum(status in STRYKER_UNDETECTED for status in statuses),
    )
