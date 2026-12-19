"""The command line of the analysis and how an unexpected error is described."""

import re

import pytest

from tech_blog_wordcloud.cli import Arguments, describe_failure, parse_arguments

WORKER = "https://wordcloud.example.test"


def test_the_usage_names_the_program_and_the_command(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """A person who mistypes the command is shown how to run it."""
    with pytest.raises(SystemExit) as raised:
        parse_arguments(["--help"])

    shown = capsys.readouterr().out
    assert raised.value.code == 0
    assert "usage: python -m tech_blog_wordcloud" in shown
    assert "analyze" in shown
    assert "count the words and register them" in shown


def test_the_run_and_the_worker_are_taken_from_the_arguments() -> None:
    """`analyze --run-id <runId> --worker-url <URL>` is the command of the design."""
    arguments = parse_arguments(["analyze", "--run-id", "12", "--worker-url", WORKER])

    assert arguments == Arguments(run_id=12, worker_url=WORKER)


@pytest.mark.parametrize(
    "argv",
    [
        pytest.param([], id="no-command"),
        pytest.param(["--run-id", "12", "--worker-url", WORKER], id="no-subcommand"),
        pytest.param(
            ["count", "--run-id", "12", "--worker-url", WORKER], id="another-command"
        ),
        pytest.param(["analyze", "--worker-url", WORKER], id="no-run"),
        pytest.param(["analyze", "--run-id", "12"], id="no-worker"),
        pytest.param(
            ["analyze", "--run-id", "twelve", "--worker-url", WORKER], id="run-text"
        ),
        pytest.param(
            ["analyze", "--run-id", "1.5", "--worker-url", WORKER], id="run-decimal"
        ),
    ],
)
def test_arguments_that_are_not_the_command_are_refused_with_the_usage_exit(
    argv: list[str],
) -> None:
    """Python's own exit code for a wrong command line is 2."""
    with pytest.raises(SystemExit) as raised:
        parse_arguments(argv)

    assert raised.value.code == 2


# --- describing an error


def _fail_with(error: Exception) -> None:
    raise error


def _caught(error: Exception) -> Exception:
    try:
        _fail_with(error)
    except Exception as caught:  # noqa: BLE001 -- the error is the test's subject
        return caught
    message = "nothing was raised"
    raise AssertionError(message)


def test_an_error_is_described_by_its_type_and_where_it_was_raised() -> None:
    """The message of an error may hold a word of an article, so it is left out."""
    described = describe_failure(_caught(KeyError("秘密の語")))

    assert "秘密の語" not in described
    assert described.startswith("unexpected error: KeyError at ")
    assert " in _fail_with" in described
    assert "test_cli_small.py:" in described


def test_the_type_is_the_name_of_the_class_without_its_module() -> None:
    """Both of them are enough to find the error in the code."""
    described = describe_failure(_caught(UnicodeEncodeError("utf-8", "x", 0, 1, "y")))

    assert "UnicodeEncodeError" in described
    assert "builtins" not in described


def test_a_group_is_described_by_each_error_in_it() -> None:
    """The media are fetched side by side, so a bug of one comes in a group."""
    group = ExceptionGroup(
        "秘密のグループ", [_caught(KeyError("a")), _caught(ValueError("b"))]
    )

    described = describe_failure(group)

    assert re.fullmatch(
        r"unexpected error: KeyError at test_cli_small\.py:\d+ in _fail_with; "
        r"ValueError at test_cli_small\.py:\d+ in _fail_with",
        described,
    )


def test_an_error_that_was_never_raised_has_no_place_to_name() -> None:
    """It still has a type."""
    assert describe_failure(RuntimeError("x")) == "unexpected error: RuntimeError"
