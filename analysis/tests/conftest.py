"""Fixtures for every test of the analysis project."""

import pytest


@pytest.fixture(autouse=True)
def apart_from_the_ci_job(monkeypatch: pytest.MonkeyPatch) -> None:
    """Hide the variables of the CI job.

    Passing a made-up environment to the code is not enough: mutmut also mutates
    the line that prefers it, and such a mutant would write to the real summary.
    """
    for name in ("GITHUB_STEP_SUMMARY", "LABELS"):
        monkeypatch.delenv(name, raising=False)
