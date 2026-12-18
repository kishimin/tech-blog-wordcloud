"""Every CI command reads its arguments the same way."""

import sys

import pytest

from tech_blog_wordcloud.ci.command_line import arguments


def test_given_arguments_are_used_as_they_are() -> None:
    """A caller that passes arguments gets exactly those."""
    assert arguments(["--base", "main"]) == ["--base", "main"]


def test_an_empty_list_is_not_replaced_by_the_process_arguments(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Passing no arguments at all is different from passing none."""
    monkeypatch.setattr(sys, "argv", ["command", "--ignored"])

    assert arguments([]) == []


def test_the_process_arguments_are_used_without_the_program_name(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Without arguments from the caller the command line of the process counts."""
    monkeypatch.setattr(sys, "argv", ["command", "first", "second"])

    assert arguments(None) == ["first", "second"]
