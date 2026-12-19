"""The clock that jumps turns a loop that never ends into a failure."""

import asyncio
import itertools

import pytest

from tests.fast_forward_clock import (
    LONGEST_RUN,
    START,
    NeverFinishedError,
    run_fast_forward,
)


def test_a_program_that_keeps_waiting_for_timers_fails_instead_of_hanging() -> None:
    """Every second brings another second to wait for, which never comes to an end."""

    async def forever() -> None:
        for _ in itertools.count():
            await asyncio.sleep(1)

    with pytest.raises(NeverFinishedError, match="still running"):
        run_fast_forward(forever())


def test_a_program_that_ends_within_the_limit_is_not_stopped() -> None:
    """The limit is on the loop's time, so a long wait that ends is allowed."""

    async def wait() -> float:
        await asyncio.sleep(LONGEST_RUN - 1)
        return asyncio.get_running_loop().time()

    assert run_fast_forward(wait()) == pytest.approx(START + LONGEST_RUN - 1)


def test_a_program_that_waits_for_nothing_fails_as_before() -> None:
    """A wait that no timer will end is still reported at once."""

    async def stuck() -> None:
        await asyncio.Event().wait()

    with pytest.raises(NeverFinishedError, match="never happens"):
        run_fast_forward(stuck())
