"""The command `python -m tech_blog_wordcloud analyze` (docs/design.md 4.6)."""

import argparse
import asyncio
import logging
import os
import traceback
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import cast

import httpx

from tech_blog_wordcloud.analyze import analyze

# What the command exits with when the program itself is wrong. It is neither the
# success (0) nor the failure that the design expects (1), and it is the code that
# Python gives to a command line it cannot read.
UNEXPECTED = 2

_LOG = logging.getLogger(__name__)


@dataclass(frozen=True)
class Arguments:
    """What `analyze` is asked to do."""

    run_id: int
    worker_url: str


def parse_arguments(argv: Sequence[str] | None = None) -> Arguments:
    """Read the command line, and exit with Python's usage error when it is wrong."""
    parser = argparse.ArgumentParser(prog="python -m tech_blog_wordcloud")
    commands = parser.add_subparsers(dest="command", required=True)
    analyzing = commands.add_parser("analyze", help="count the words and register them")
    analyzing.add_argument("--run-id", type=int, required=True)
    analyzing.add_argument("--worker-url", required=True)
    parsed = parser.parse_args(argv)
    return Arguments(run_id=parsed.run_id, worker_url=parsed.worker_url)


def main(
    argv: Sequence[str] | None = None,
    *,
    environ: Mapping[str, str] | None = None,
    transport: httpx.AsyncBaseTransport | None = None,
) -> int:
    """Run the command and return its exit code."""
    arguments = parse_arguments(argv)
    logging.basicConfig(
        level=logging.INFO, format="%(levelname)s %(name)s: %(message)s"
    )
    try:
        return asyncio.run(
            analyze(
                arguments.run_id,
                arguments.worker_url,
                environ=os.environ if environ is None else environ,
                transport=transport,
            )
        )
    except Exception as error:  # noqa: BLE001 -- reported below without its message
        _LOG.error("%s", describe_failure(error))
        return UNEXPECTED


def describe_failure(error: BaseException) -> str:
    """Name the type and the place of an error, and nothing that it says.

    A traceback would print the message of the error, and the message of a bug that
    meets a word of an article can hold that word.
    """
    places = "; ".join(_place_of(leaf) for leaf in _leaves(error))
    return f"unexpected error: {places}"


def _leaves(error: BaseException) -> Iterator[BaseException]:
    if isinstance(error, BaseExceptionGroup):
        group = cast("BaseExceptionGroup[BaseException]", error)
        for inner in group.exceptions:
            yield from _leaves(inner)
    else:
        yield error


def _place_of(error: BaseException) -> str:
    name = type(error).__qualname__
    frames = traceback.extract_tb(error.__traceback__)
    if not frames:
        return name
    innermost = frames[-1]
    file = Path(innermost.filename).name
    return f"{name} at {file}:{innermost.lineno} in {innermost.name}"
