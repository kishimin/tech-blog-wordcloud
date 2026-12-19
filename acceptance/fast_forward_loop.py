"""An asyncio event loop whose clock jumps to the next timer instead of waiting."""

# The design lets every wait and deadline be measured by the event loop's clock
# alone (docs/design.md 4.1). Moving that clock when nothing is left to do but wait
# makes the 1 second intervals and the 30 second limit observable without spending
# that time. Nothing about the program under test is replaced.
#
# Two ways of never finishing would otherwise block the test run, so both raise:
# waiting for something no timer will wake, and sleeping again and again.

# pyright: strict

from __future__ import annotations

import asyncio
import selectors
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Coroutine

# A real machine's monotonic clock is not at zero when a program starts either.
START = 1000.0
# No scenario needs more than a few minutes of the loop's time.
LONGEST_RUN = 3600.0
# Real seconds a worker thread gets to wake the loop before it counts as stuck.
STUCK_AFTER = 2.0
CLOCK_RESOLUTION = 1e-9


class NeverFinishedError(AssertionError):
    """The program under test would have kept waiting forever."""


class _FastForwardSelector(selectors.DefaultSelector):
    """Moves the clock by the time it is asked to wait, and returns at once."""

    def __init__(self) -> None:
        super().__init__()
        self.now = START

    def select(
        self, timeout: float | None = None
    ) -> list[tuple[selectors.SelectorKey, int]]:
        if timeout is None:
            ready = super().select(STUCK_AFTER)
            if not ready:
                message = "the program waits for something that never happens"
                raise NeverFinishedError(message)
            return ready
        ready = super().select(0)
        if not ready and timeout > 0:
            self.now += timeout
            if self.now > START + LONGEST_RUN:
                message = f"still running after {LONGEST_RUN} s of the loop's time"
                raise NeverFinishedError(message)
        return ready


class _FastForwardLoop(asyncio.SelectorEventLoop):
    """Reads the time from the selector that moves it."""

    def __init__(self) -> None:
        self._fast_forward = _FastForwardSelector()
        super().__init__(self._fast_forward)
        # asyncio runs timers that are due within the clock's resolution. That is
        # about 16 ms on Windows, which would let a correct 1 second wait end early.
        self._clock_resolution = CLOCK_RESOLUTION

    def time(self) -> float:
        return self._fast_forward.now


def run_fast_forward[T](program: Coroutine[object, object, T]) -> T:
    """Run the program to its end without waiting for its timers."""
    with asyncio.Runner(loop_factory=_FastForwardLoop) as runner:
        return runner.run(program)
