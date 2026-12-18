"""Require a reason on every `noqa` and `pyright: ignore` comment.

Ruff and pyright accept these suppressions without a reason, so this check
supplies the rule of docs/design.md 7.2: the reason follows the marker (and its
rule names) after ` -- ` on the same line.
"""

import io
import re
import sys
import tokenize
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from tech_blog_wordcloud.ci.command_line import arguments
from tech_blog_wordcloud.ci.git import run_git

MARKERS = {
    "noqa": re.compile(r"#\s*noqa\b", re.IGNORECASE),
    "pyright: ignore": re.compile(r"#\s*pyright:\s*ignore\b", re.IGNORECASE),
}
# ` -- ` and then something that is not whitespace.
REASON = re.compile(r"\s--\s+\S")


@dataclass(frozen=True)
class Violation:
    """A suppression comment without a reason."""

    line: int
    marker: str


def find_unreasoned(source: str) -> list[Violation]:
    """Return the suppression comments of `source` that give no reason."""
    found: list[tuple[int, int, str]] = []
    for token in tokenize.generate_tokens(io.StringIO(source).readline):
        if token.type != tokenize.COMMENT:
            continue
        for marker, pattern in MARKERS.items():
            for match in pattern.finditer(token.string):
                # The reason of one marker ends where the next comment starts.
                reason_area = token.string[match.end() :].split("#")[0]
                if REASON.search(reason_area) is None:
                    found.append((token.start[0], match.start(), marker))
    return [Violation(line=line, marker=marker) for line, _, marker in sorted(found)]


def main(argv: Sequence[str] | None = None) -> int:
    """Scan the Python files of a repository; the first argument is its root."""
    given = arguments(argv)
    root = Path(given[0]) if given else Path.cwd()
    listing = run_git(
        root,
        "ls-files",
        "-z",
        "--cached",
        "--others",
        "--exclude-standard",
        "--",
        "*.py",
    )
    failed = False
    for name in filter(None, listing.split("\0")):
        source = (root / name).read_text(encoding="utf-8")
        for violation in find_unreasoned(source):
            sys.stdout.write(
                f"{name}:{violation.line}: {violation.marker} without a reason\n"
            )
            failed = True
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
