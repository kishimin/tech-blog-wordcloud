"""Report the whole-code mutation scores of the weekly run (docs/design.md 7.1)."""

import argparse
import json
import os
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import cast

from tech_blog_wordcloud.ci.command_line import arguments
from tech_blog_wordcloud.ci.mutation_score import (
    THRESHOLD,
    mutmut_score,
    stryker_score,
)


def summary_lines(scores: Mapping[str, float]) -> list[str]:
    """Return the Markdown that states each score and the gate."""
    return [
        "## Mutation score",
        "",
        *(f"- {language}: {score:.1f}%" for language, score in scores.items()),
        "",
        f"Each score is expected to reach {THRESHOLD:.0f}%.",
    ]


def low_languages(scores: Mapping[str, float]) -> list[str]:
    """Return the languages whose score is below the threshold."""
    return [language for language, score in scores.items() if score < THRESHOLD]


def issue_body(scores: Mapping[str, float]) -> str:
    """Return the body of the Issue that reports a low score."""
    low = ", ".join(low_languages(scores))
    return "\n".join(
        [
            f"The weekly mutation run scored below {THRESHOLD:.0f}% for: {low}.",
            "",
            *summary_lines(scores),
            "",
        ]
    )


def _read_json(path: str) -> Mapping[str, object]:
    return cast(
        "Mapping[str, object]", json.loads(Path(path).read_text(encoding="utf-8"))
    )


def main(
    argv: Sequence[str] | None = None, *, environ: Mapping[str, str] | None = None
) -> int:
    """Print the scores; return 1 when one is low, after writing the Issue body."""
    parser = argparse.ArgumentParser()
    parser.add_argument("--mutmut", required=True)
    parser.add_argument("--stryker", required=True)
    parser.add_argument("--issue-body")
    options = parser.parse_args(arguments(argv))
    environment = os.environ if environ is None else environ

    scores = {
        "Python": mutmut_score(cast("Mapping[str, int]", _read_json(options.mutmut))),
        "TypeScript": stryker_score(_read_json(options.stryker)),
    }
    text = "\n".join(summary_lines(scores)) + "\n"
    sys.stdout.write(text)
    if "GITHUB_STEP_SUMMARY" in environment:
        with Path(environment["GITHUB_STEP_SUMMARY"]).open(
            "a", encoding="utf-8"
        ) as stream:
            stream.write(text)
    if not low_languages(scores):
        return 0
    if options.issue_body:
        Path(options.issue_body).write_text(issue_body(scores), encoding="utf-8")
    return 1


if __name__ == "__main__":
    sys.exit(main())
