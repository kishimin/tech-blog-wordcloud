"""Find what a pull request changed, and turn it into a mutation run's scope."""

import argparse
import sys
from collections.abc import Iterable, Sequence
from pathlib import Path, PurePosixPath

from tech_blog_wordcloud.ci.command_line import arguments
from tech_blog_wordcloud.ci.git import run_git

TYPESCRIPT_SUFFIXES = frozenset({".ts", ".tsx"})


def mutmut_patterns(paths: Iterable[str]) -> list[str]:
    """Return mutmut name patterns for the changed `analysis/src` modules."""
    patterns: list[str] = []
    for path in map(PurePosixPath, paths):
        if path.parts[:2] != ("analysis", "src") or path.suffix != ".py":
            continue
        module = path.with_suffix("").parts[2:]
        if module[-1] == "__init__":
            module = module[:-1]
        if module:
            patterns.append(".".join(module) + ".*")
    return patterns


def stryker_targets(paths: Iterable[str]) -> list[str]:
    """Return the changed `web/<package>/src` files, relative to `web/`."""
    return [
        "/".join(path.parts[1:])
        for path in map(PurePosixPath, paths)
        if path.parts[0] == "web"
        and path.parts[2:3] == ("src",)
        and path.suffix in TYPESCRIPT_SUFFIXES
    ]


def changed_paths(root: Path, base: str = "origin/main") -> list[str]:
    """Return the files the branch added, changed or renamed since the merge base."""
    merge_base = run_git(root, "merge-base", base, "HEAD").strip()
    listing = run_git(
        root, "diff", "--name-only", "--diff-filter=ACMR", "-z", merge_base, "HEAD"
    )
    return [name for name in listing.split("\0") if name]


def main(argv: Sequence[str] | None = None, *, root: Path | None = None) -> int:
    """Print the changed web sources, comma-separated, for `stryker --mutate`."""
    parser = argparse.ArgumentParser()
    parser.add_argument("target", choices=["stryker"])
    parser.add_argument("--base", default="origin/main")
    options = parser.parse_args(arguments(argv))
    repository = Path.cwd() if root is None else root
    targets = stryker_targets(changed_paths(repository, options.base))
    if targets:
        sys.stdout.write(",".join(targets) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
