"""The command `python -m tech_blog_wordcloud analyze` and its exit codes."""

import logging
import runpy

import pytest

from tech_blog_wordcloud.cli import main
from tests.fake_site import (
    ENVIRON,
    WORKER,
    Site,
    answer_with,
    raise_error,
    settings,
)

ARGV = ["analyze", "--run-id", "12", "--worker-url", WORKER]
NO_ACCOUNT = settings(qiita="", zenn="")


def test_a_successful_analysis_exits_with_0() -> None:
    """The settings are read, and with no account that is all."""
    site = Site(config=NO_ACCOUNT)

    assert main(ARGV, environ=ENVIRON, transport=site) == 0
    assert site.names() == ["issuer", "config"]


def test_an_expected_failure_exits_with_1() -> None:
    """The Worker did not give the settings."""
    site = Site(config=NO_ACCOUNT, replies={"config": answer_with(500)})

    assert main(ARGV, environ=ENVIRON, transport=site) == 1


def test_the_reason_of_a_failure_is_written_to_the_standard_error(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """The log of the job is all that is left of it."""
    # pytest has handlers of its own, beside which the program would add none.
    monkeypatch.setattr(logging.getLogger(), "handlers", [])
    site = Site(config=NO_ACCOUNT, replies={"config": answer_with(500)})

    main(ARGV, environ=ENVIRON, transport=site)

    assert capsys.readouterr().err == (
        "WARNING tech_blog_wordcloud.analyze: the analysis failed: "
        f"GET {WORKER}/api/internal/analysis-config: unexpected status 500\n"
    )


def test_the_job_environment_is_read_when_none_is_given(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The two variables of Actions come from the environment of the process."""
    for name, value in ENVIRON.items():
        monkeypatch.setenv(name, value)
    site = Site(config=NO_ACCOUNT)

    assert main(ARGV, transport=site) == 0
    assert site.names() == ["issuer", "config"]


def test_a_bug_of_the_program_exits_with_2_and_names_no_word(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """It is not an expected failure, and its message could hold a word."""
    site = Site(
        config=NO_ACCOUNT, replies={"config": raise_error(KeyError("秘密の語"))}
    )

    assert main(ARGV, environ=ENVIRON, transport=site) == 2

    (record,) = [r for r in caplog.records if r.levelno >= logging.ERROR]
    assert record.exc_info is None
    assert record.getMessage().startswith("unexpected error: KeyError at ")
    assert "秘密の語" not in caplog.text


def test_running_the_package_as_a_program_exits_with_the_code_of_the_command(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Without the variables of Actions no identity can be had, which is exit code 1."""
    for name in ENVIRON:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr("sys.argv", ["tech_blog_wordcloud", *ARGV])

    with pytest.raises(SystemExit) as raised:
        runpy.run_module("tech_blog_wordcloud", run_name="__main__")

    assert raised.value.code == 1


def test_importing_the_program_runs_nothing(monkeypatch: pytest.MonkeyPatch) -> None:
    """Only running it as the main program starts the analysis."""
    started: list[str] = []
    monkeypatch.setattr("tech_blog_wordcloud.cli.main", lambda: started.append("main"))

    runpy.run_module(
        "tech_blog_wordcloud.__main__", run_name="tech_blog_wordcloud.main"
    )

    assert started == []
