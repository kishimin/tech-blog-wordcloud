"""Mutate only the `analysis/src` modules a pull request changed (docs/design.md 7.2).

`mutmut run` takes name patterns, so the run is narrowed to the changed modules.
"""

import argparse
import json
import subprocess
import sys
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import cast

from tech_blog_wordcloud.ci.changes import changed_paths, mutmut_patterns
from tech_blog_wordcloud.ci.command_line import arguments
from tech_blog_wordcloud.ci.mutation_score import THRESHOLD, mutmut_score

# mutmut asserts when the patterns select no mutant, e.g. a module without code.
NOTHING_MATCHES = "but nothing matches"


@dataclass(frozen=True)
class Completed:
    """The exit code and the combined output of a finished command."""

    returncode: int
    output: str


type Runner = Callable[[Sequence[str]], Completed]


def run_command(cwd: Path) -> Runner:
    """Return a runner that executes commands in `cwd`."""

    def run(args: Sequence[str]) -> Completed:
        completed = subprocess.run(  # noqa: S603 -- the arguments are built by this module
            list(args),
            cwd=cwd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
        return Completed(completed.returncode, completed.stdout)

    return run


def gate_changed_modules(
    patterns: Sequence[str],
    run: Runner,
    read_stats: Callable[[], Mapping[str, int]],
    out: Callable[[str], object],
) -> int:
    """Run mutmut on the patterns and return 0 when the score reaches the gate."""
    if not patterns:
        out("No analysis/src module changed; nothing to mutate.")
        return 0
    mutmut = [sys.executable, "-m", "mutmut"]
    mutated = run([*mutmut, "run", *patterns])
    if mutated.returncode != 0:
        if NOTHING_MATCHES in mutated.output:
            out("The changed modules have no mutants.")
            return 0
        out(mutated.output)
        return mutated.returncode
    exported = run([*mutmut, "export-cicd-stats"])
    if exported.returncode != 0:
        out(exported.output)
        return exported.returncode
    score = mutmut_score(read_stats())
    out(
        f"Python mutation score of the changed modules: {score:.1f}%"
        f" (gate: {THRESHOLD:.0f}%)"
    )
    return 0 if score >= THRESHOLD else 1


def main(
    argv: Sequence[str] | None = None,
    *,
    root: Path | None = None,
    run: Runner | None = None,
) -> int:
    """Gate the modules changed since the merge base with `--base`."""
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", default="origin/main")
    options = parser.parse_args(arguments(argv))
    repository = Path.cwd() if root is None else root
    analysis = repository / "analysis"
    stats = analysis / "mutants" / "mutmut-cicd-stats.json"

    def read_stats() -> Mapping[str, int]:
        return cast("Mapping[str, int]", json.loads(stats.read_text(encoding="utf-8")))

    return gate_changed_modules(
        mutmut_patterns(changed_paths(repository, options.base)),
        run or run_command(analysis),
        read_stats,
        lambda message: sys.stdout.write(message + "\n"),
    )


if __name__ == "__main__":
    sys.exit(main())
