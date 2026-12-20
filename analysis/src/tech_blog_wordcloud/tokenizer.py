"""Open Sudachi with the owner's dictionary (docs/design.md 4.3)."""

import json
import subprocess
import sys
import tempfile
from collections.abc import Callable, Generator, Sequence
from contextlib import contextmanager
from importlib.resources import files
from pathlib import Path

from sudachipy.sudachipy import Dictionary, SplitMode, Tokenizer

from tech_blog_wordcloud.user_dictionary import DictionaryEntry, dictionary_csv

_SYSTEM_DICTIONARY = Path(
    str(files("sudachidict_core").joinpath("resources", "system.dic"))
)


class UserDictionaryBuildError(Exception):
    """Sudachi could not build the user dictionary."""


@contextmanager
def open_tokenizer(entries: Sequence[DictionaryEntry]) -> Generator[Tokenizer]:
    """Yield a tokenizer of the longest split mode, with the entries when there are.

    The built dictionary lives in a directory that goes away with the context.
    """
    system = Dictionary(dict="core")
    try:
        if not entries:
            yield system.tokenizer(SplitMode.C)
            return
        # Windows cannot delete a file that is still open, which Sudachi may keep
        # after closing; a leftover in the temporary directory does no harm.
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as directory:
            built = _build(entries, system.text_normalizer().normalize, Path(directory))
            user = Dictionary(
                config=json.dumps({"userDict": [str(built)]}), dict="core"
            )
            try:
                yield user.tokenizer(SplitMode.C)
            finally:
                user.close()
    finally:
        system.close()


def _build(
    entries: Sequence[DictionaryEntry],
    normalize: Callable[[str], str],
    directory: Path,
) -> Path:
    """Build the entries with Sudachi's own command and return the dictionary."""
    source = directory / "user.csv"
    built = directory / "user.dic"
    source.write_text(dictionary_csv(entries, normalize), encoding="utf-8", newline="")
    # A failed build prints the words it choked on, and it does not raise here, so
    # the output is dropped and only the exit code is reported.
    done = subprocess.run(  # noqa: S603 -- the arguments are fixed here
        [
            sys.executable,
            "-m",
            "sudachipy.command_line",
            "ubuild",
            "-s",
            str(_SYSTEM_DICTIONARY),
            "-o",
            str(built),
            str(source),
        ],
        stdin=subprocess.DEVNULL,
        capture_output=True,
        check=False,
    )
    if done.returncode != 0 or not built.exists():
        message = (
            f"the user dictionary could not be built (exit code {done.returncode})"
        )
        raise UserDictionaryBuildError(message)
    return built
