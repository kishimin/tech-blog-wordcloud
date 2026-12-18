"""Keep the approved tests of the merge base unchanged (ADR-0067, ADR-0073, ADR-0080).

Adding files is always fine. Editing a file needs the `atdd-unlock-approved`
label. Deleting or renaming a file is never fine, label or not.
"""

import argparse
import os
import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from tech_blog_wordcloud.ci.command_line import arguments
from tech_blog_wordcloud.ci.git import run_git

UNLOCK_LABEL = "atdd-unlock-approved"
ADDITIONS = frozenset({"A", "C"})


@dataclass(frozen=True)
class Change:
    """One line of `git diff --name-status`: a status letter and the paths."""

    status: str
    paths: tuple[str, ...]


@dataclass(frozen=True)
class Verdict:
    """The changes that fail the check and the edits the label let through."""

    blocked: list[str]
    approved: list[str]


def parse_name_status(output: str) -> list[Change]:
    """Read `git diff --name-status` output; a score such as `R100` is dropped."""
    changes: list[Change] = []
    for line in output.splitlines():
        if line.strip():
            status, *paths = line.split("\t")
            changes.append(Change(status=status[0], paths=tuple(paths)))
    return changes


def _describe(change: Change) -> str:
    if change.status == "R":
        return f"{change.paths[0]}: renamed to {change.paths[1]}"
    reasons = {"M": "modified", "D": "deleted", "T": "changed its type"}
    return f"{change.paths[0]}: {reasons.get(change.status, 'changed')}"


def judge(changes: Sequence[Change], *, approved: bool) -> Verdict:
    """Split the changes into blocked ones and edits approved by the label."""
    blocked: list[str] = []
    edits: list[str] = []
    for change in changes:
        if change.status in ADDITIONS:
            continue
        if change.status == "M" and approved:
            edits.append(change.paths[0])
        else:
            blocked.append(_describe(change))
    return Verdict(blocked=blocked, approved=edits)


def has_unlock_label(labels: str) -> bool:
    """Whether a comma-separated list of label names holds the unlock label."""
    return UNLOCK_LABEL in (label.strip() for label in labels.split(","))


def main(
    argv: Sequence[str] | None = None,
    *,
    root: Path | None = None,
    environ: Mapping[str, str] | None = None,
) -> int:
    """Check the tests directory of the checked-out branch against its merge base."""
    environment = os.environ if environ is None else environ
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", default="origin/main")
    parser.add_argument("--labels", default=environment.get("LABELS", ""))
    options = parser.parse_args(arguments(argv))
    repository = Path.cwd() if root is None else root

    merge_base = run_git(repository, "merge-base", options.base, "HEAD").strip()
    output = run_git(
        repository,
        "-c",
        "core.quotepath=false",
        "diff",
        "--name-status",
        "-M",
        merge_base,
        "HEAD",
        "--",
        "acceptance",
    )
    verdict = judge(
        parse_name_status(output), approved=has_unlock_label(options.labels)
    )
    if verdict.blocked:
        sys.stdout.write(
            "\n".join(["These approved tests may not change:", *verdict.blocked, ""])
        )
        return 1
    if not verdict.approved:
        sys.stdout.write("The approved tests of the merge base are unchanged.\n")
        return 0
    listing = [f"- `{path}`" for path in verdict.approved]
    report = "\n".join([f"Edited with the {UNLOCK_LABEL} label:", *listing, ""])
    sys.stdout.write(report)
    if "GITHUB_STEP_SUMMARY" in environment:
        with Path(environment["GITHUB_STEP_SUMMARY"]).open(
            "a", encoding="utf-8"
        ) as stream:
            stream.write(report)
    return 0


if __name__ == "__main__":
    sys.exit(main())
