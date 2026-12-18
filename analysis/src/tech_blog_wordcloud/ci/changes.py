"""Find what a pull request changed, and turn it into a mutation run's scope."""

import argparse
import sys
from collections.abc import Iterable, Sequence
from pathlib import Path, PurePosixPath

from tech_blog_wordcloud.ci.command_line import arguments
from tech_blog_wordcloud.ci.git import run_git

TYPESCRIPT_SUFFIXES = frozenset({".ts", ".tsx"})
TEST_MARKERS = frozenset({".test", ".spec"})


# mutmut names the mutants of a function `x_<name>` and those of a method
# `x\u01c1<Class>\u01c1<name>`, followed by `__mutmut_<n>`.
FUNCTION_NAME_START = "x[_\u01c1]*"


def mutmut_patterns(paths: Iterable[str]) -> list[str]:
    """Return mutmut name patterns for the changed `analysis/src` modules.

    mutmut matches them with `fnmatch`, where `*` also spans dots. The mutants
    of an `__init__.py` carry the package as their module, so its pattern asks
    for a function name right after the package and leaves the modules next to
    it out.
    """
    patterns: list[str] = []
    for path in map(PurePosixPath, paths):
        if path.parts[:2] != ("analysis", "src") or path.suffix != ".py":
            continue
        module = path.with_suffix("").parts[2:]
        if module[-1] == "__init__":
            module = module[:-1]
            suffix = FUNCTION_NAME_START
        else:
            suffix = "*"
        if module:
            patterns.append(".".join(module) + "." + suffix)
    return patterns


def stryker_targets(paths: Iterable[str]) -> list[str]:
    """Return the changed `web/<package>/src` files, relative to `web/`.

    Tests beside the sources are left out here, because `--mutate` replaces the
    exclusions of the Stryker configuration.
    """
    return [
        "/".join(path.parts[1:])
        for path in map(PurePosixPath, paths)
        if path.parts[0] == "web"
        and path.parts[2:3] == ("src",)
        and path.suffix in TYPESCRIPT_SUFFIXES
        and TEST_MARKERS.isdisjoint(path.suffixes[-2:-1])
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
