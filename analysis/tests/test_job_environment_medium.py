"""The tests run apart from the CI job that starts them."""

import os

import pytest


@pytest.mark.parametrize("name", ["GITHUB_STEP_SUMMARY", "LABELS"])
def test_the_variables_of_the_job_are_out_of_reach(name: str) -> None:
    """A test neither writes to the real job summary nor depends on the labels."""
    # Compared outside the assertion: pytest would print the whole environment.
    visible = name in os.environ

    assert not visible
