"""Fail when line coverage or branch coverage is below 80% (docs/design.md 7.2).

coverage.py's own `fail_under` compares one combined figure, which lets high
line coverage hide untaken branches, so the two figures are checked apart.
"""

import json
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import cast

from tech_blog_wordcloud.ci.command_line import arguments

THRESHOLD = 80.0


def _percent(covered: int, total: int) -> float:
    return 100.0 if total == 0 else covered / total * 100.0


def check_totals(totals: Mapping[str, object]) -> list[str]:
    """Return one message per figure of coverage.py's `totals` below the threshold."""
    figures = {
        "line": _percent(
            cast("int", totals["covered_lines"]), cast("int", totals["num_statements"])
        ),
        "branch": _percent(
            cast("int", totals["covered_branches"]), cast("int", totals["num_branches"])
        ),
    }
    return [
        f"{kind} coverage {figure:.1f}% is below {THRESHOLD:.0f}%"
        for kind, figure in figures.items()
        if figure < THRESHOLD
    ]


def main(argv: Sequence[str] | None = None) -> int:
    """Check the JSON report named by the first argument."""
    report = cast(
        "Mapping[str, object]",
        json.loads(Path(arguments(argv)[0]).read_text(encoding="utf-8")),
    )
    failures = check_totals(cast("Mapping[str, object]", report["totals"]))
    for failure in failures:
        sys.stdout.write(failure + "\n")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
