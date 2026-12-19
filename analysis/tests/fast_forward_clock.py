"""An asyncio event loop whose clock jumps to the next timer instead of waiting."""

# The fetching measures every wait and deadline with the event loop's clock alone
# (docs/design.md 4.1). Moving that clock when nothing is left to do but wait makes
# the 1 second intervals and the 30 second limit observable without spending that
# time. The program under test is not replaced.
#
# Waiting for something that no timer will wake would block the test run, so it
# raises instead.

import asyncio
import selectors
from collections.abc import Coroutine

# A real machine's monotonic clock is not at zero when a program starts either.
START = 1000.0
CLOCK_RESOLUTION = 1e-9


class NeverFinishedError(AssertionError):
    """The program under test would have kept waiting forever."""


class _JumpingSelector(selectors.DefaultSelector):
    """Moves the clock by the time it is asked to wait, and returns at once."""

    def __init__(self) -> None:
        super().__init__()
        self.now = START

    def select(
        self, timeout: float | None = None
    ) -> list[tuple[selectors.SelectorKey, int]]:
        ready = super().select(0)
        if ready:
            return ready
        if timeout is None:
            message = "the program waits for something that never happens"
            raise NeverFinishedError(message)
        self.now += max(timeout, 0)
        return ready


class _JumpingLoop(asyncio.SelectorEventLoop):
    """Reads the time from the selector that moves it."""

    def __init__(self) -> None:
        self._jumping = _JumpingSelector()
        super().__init__(self._jumping)
        # asyncio runs timers that are due within the clock's resolution, which is
        # about 16 ms on Windows and would let a correct 1 second wait end early.
        self._clock_resolution = CLOCK_RESOLUTION

    def time(self) -> float:
        return self._jumping.now


def run_fast_forward[T](program: Coroutine[object, object, T]) -> T:
    """Run the program to its end without waiting for its timers."""
    with asyncio.Runner(loop_factory=_JumpingLoop) as runner:
        return runner.run(program)
