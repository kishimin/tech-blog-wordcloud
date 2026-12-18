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


def mutmut_score(stats: Mapping[str, int]) -> float:
    """Return the score from `mutmut export-cicd-stats`."""
    return percentage(
        detected=stats.get("killed", 0) + stats.get("timeout", 0),
        undetected=stats.get("survived", 0) + stats.get("no_tests", 0),
    )


def stryker_score(report: Mapping[str, object]) -> float:
    """Return the score from Stryker's JSON report."""
    files = cast("Mapping[str, Mapping[str, object]]", report.get("files", {}))
    statuses = [
        cast("str", mutant["status"])
        for file in files.values()
        for mutant in cast("list[Mapping[str, object]]", file["mutants"])
    ]
    return percentage(
        detected=sum(status in STRYKER_DETECTED for status in statuses),
        undetected=sum(status in STRYKER_UNDETECTED for status in statuses),
    )
