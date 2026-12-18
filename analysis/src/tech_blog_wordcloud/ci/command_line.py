"""Read the command line the same way in every CI command."""

import sys
from collections.abc import Sequence


def arguments(argv: Sequence[str] | None) -> Sequence[str]:
    """Return `argv` when a caller gives it, and the process's own arguments if not."""
    return sys.argv[1:] if argv is None else argv
