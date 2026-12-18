"""Require a reason on every comment that silences ruff or pyright.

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
    "ruff: noqa": re.compile(r"#\s*ruff:\s*noqa\b", re.IGNORECASE),
    "ruff: disable": re.compile(r"#\s*ruff:\s*disable\b", re.IGNORECASE),
    "ruff: ignore": re.compile(r"#\s*ruff:\s*ignore\b", re.IGNORECASE),
    "type: ignore": re.compile(r"#\s*type:\s*ignore\b", re.IGNORECASE),
    "pyright: ignore": re.compile(r"#\s*pyright:\s*ignore\b", re.IGNORECASE),
    # Any other pyright configuration comment changes the rules of the file; only the
    # plain `strict` (which tightens them) is free of a reason.
    "pyright: setting": re.compile(
        r"#\s*pyright:\s*+(?!ignore\b)(?!strict\s*\Z)", re.IGNORECASE
    ),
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
    found: list[Violation] = []
    for token in tokenize.generate_tokens(io.StringIO(source).readline):
        if token.type != tokenize.COMMENT:
            continue
        comment = token.string
        markers = sorted(
            (match.start(), match.end(), marker)
            for marker, pattern in MARKERS.items()
            for match in pattern.finditer(comment)
        )
        for index, (_, end, marker) in enumerate(markers):
            # The reason of a marker ends where the next marker starts, so a
            # "#" inside the reason (an issue number) does not cut it short.
            following = markers[index + 1][0] if index + 1 < len(markers) else None
            if REASON.search(comment[end:following]) is None:
                found.append(Violation(line=token.start[0], marker=marker))
    return found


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
        "*.pyi",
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
