"""Suppression comments must carry a reason after ` -- ` (docs/design.md 7.2)."""

import pytest

from tech_blog_wordcloud.ci.suppression import Violation, find_unreasoned

NOQA = "# no" + "qa"
PYRIGHT_IGNORE = "# pyright" + ": ignore"
RUFF_NOQA = "# ruff" + ": noqa"
RUFF_DISABLE = "# ruff" + ": disable"
RUFF_IGNORE = "# ruff" + ": ignore"
TYPE_IGNORE = "# type" + ": ignore"
PYRIGHT_SETTING = "# pyright" + ": reportAssignmentType=false"


def test_noqa_with_a_reason_is_allowed() -> None:
    """A noqa followed by ` -- reason` reports nothing."""
    source = f"VALUE = 1  {NOQA}: E501 -- a long URL\n"

    assert find_unreasoned(source) == []


def test_noqa_without_a_reason_is_reported() -> None:
    """A noqa that ends after its rule code is reported with its line."""
    source = f"VALUE = 1  {NOQA}: E501\n"

    assert find_unreasoned(source) == [Violation(line=1, marker="noqa")]


def test_noqa_with_an_empty_reason_is_reported() -> None:
    """A `--` with nothing after it is not a reason."""
    source = f"VALUE = 1  {NOQA}: E501 --\n"

    assert find_unreasoned(source) == [Violation(line=1, marker="noqa")]


def test_noqa_with_a_reason_of_spaces_is_reported() -> None:
    """A reason made of spaces only is not a reason."""
    source = f"VALUE = 1  {NOQA}: E501 --   \n"

    assert find_unreasoned(source) == [Violation(line=1, marker="noqa")]


def test_a_dash_pair_glued_to_the_text_is_not_a_separator() -> None:
    """The separator is ` -- `: `--reason` and `a--b` do not count."""
    glued = f"VALUE = 1  {NOQA}: E501 --reason\n"
    inside = f"VALUE = 1  {NOQA}: E501--reason\n"

    assert find_unreasoned(glued) == [Violation(line=1, marker="noqa")]
    assert find_unreasoned(inside) == [Violation(line=1, marker="noqa")]


def test_a_blanket_noqa_with_a_reason_is_allowed() -> None:
    """The reason rule does not depend on a rule code being present."""
    source = f"VALUE = 1  {NOQA} -- generated\n"

    assert find_unreasoned(source) == []


def test_noqa_is_recognised_in_any_letter_case_and_spacing() -> None:
    """`# NOQA` and `#noqa` are noqa comments for ruff too."""
    upper = "VALUE = 1  # NOQA: E501\n"
    tight = "VALUE = 1  #noqa: E501\n"

    assert find_unreasoned(upper) == [Violation(line=1, marker="noqa")]
    assert find_unreasoned(tight) == [Violation(line=1, marker="noqa")]


def test_pyright_ignore_with_a_reason_is_allowed() -> None:
    """A pyright ignore with a rule list and a reason reports nothing."""
    source = f"NUMBER: int = '1'  {PYRIGHT_IGNORE}[reportAssignmentType] -- stubs\n"

    assert find_unreasoned(source) == []


def test_pyright_ignore_without_a_reason_is_reported() -> None:
    """A pyright ignore that ends after its rule list is reported."""
    source = f"NUMBER: int = '1'  {PYRIGHT_IGNORE}[reportAssignmentType]\n"

    assert find_unreasoned(source) == [Violation(line=1, marker="pyright: ignore")]


def test_a_bare_pyright_ignore_without_a_reason_is_reported() -> None:
    """A pyright ignore without a rule list needs a reason as well."""
    source = f"NUMBER: int = '1'  {PYRIGHT_IGNORE}\n"

    assert find_unreasoned(source) == [Violation(line=1, marker="pyright: ignore")]


def test_other_pyright_comments_are_not_suppressions() -> None:
    """`# pyright: strict` configures the checker and suppresses nothing."""
    source = "# pyright: strict\nVALUE = 1\n"

    assert find_unreasoned(source) == []


def test_each_marker_of_one_comment_needs_its_own_reason() -> None:
    """A reason given to one marker does not cover the marker after it."""
    source = f"VALUE = 1  {NOQA}: E501 -- reason  {PYRIGHT_IGNORE}\n"

    assert find_unreasoned(source) == [Violation(line=1, marker="pyright: ignore")]


def test_violations_carry_their_own_line_numbers() -> None:
    """Every violation reports the line of its comment, in file order."""
    source = (
        "FIRST = 1\n"
        f"SECOND = 2  {NOQA}: E501\n"
        f"THIRD = 3  {NOQA}: E501 -- reason\n"
        f"FOURTH = 4  {PYRIGHT_IGNORE}\n"
    )

    assert find_unreasoned(source) == [
        Violation(line=2, marker="noqa"),
        Violation(line=4, marker="pyright: ignore"),
    ]


def test_a_marker_inside_a_string_is_not_a_comment() -> None:
    """Only comments count: text in a string literal is data."""
    source = f'TEXT = "{NOQA}: E501"\n'

    assert find_unreasoned(source) == []


def test_a_marker_inside_a_docstring_is_not_a_comment() -> None:
    """A docstring that explains the markers is not a suppression."""
    source = f'"""Explain {NOQA}: E501 and {PYRIGHT_IGNORE}."""\n'

    assert find_unreasoned(source) == []


def test_source_without_comments_reports_nothing() -> None:
    """Plain code has nothing to report."""
    assert find_unreasoned("VALUE = 1\n") == []


@pytest.mark.parametrize("marker", ["noqa", "pyright: ignore"])
def test_a_violation_names_its_marker(marker: str) -> None:
    """The violation says which kind of suppression lacks a reason."""
    comment = NOQA if marker == "noqa" else PYRIGHT_IGNORE
    source = f"VALUE = 1  {comment}\n"

    assert [violation.marker for violation in find_unreasoned(source)] == [marker]


def test_a_reason_may_mention_an_issue_number() -> None:
    """A `#` inside the reason does not end it."""
    source = f"VALUE = 1  {NOQA}: E501 -- #12 workaround\n"

    assert find_unreasoned(source) == []


def test_a_marker_before_another_is_still_reported_without_its_own_reason() -> None:
    """The reason of the later marker does not belong to the earlier one."""
    source = f"VALUE = 1  {NOQA}: E501 {PYRIGHT_IGNORE}[x] -- reason\n"

    assert find_unreasoned(source) == [Violation(line=1, marker="noqa")]


@pytest.mark.parametrize(
    ("comment", "marker"),
    [
        (f"{RUFF_NOQA}: F401", "ruff: noqa"),
        (f"{RUFF_DISABLE}[F401]", "ruff: disable"),
        (f"{RUFF_IGNORE}[F401]", "ruff: ignore"),
        (f"{TYPE_IGNORE}[assignment]", "type: ignore"),
        (PYRIGHT_SETTING, "pyright: setting"),
        ("# pyright: basic", "pyright: setting"),
        ("# pyright: strict, reportAssignmentType=false", "pyright: setting"),
    ],
)
def test_other_ways_to_silence_a_checker_need_a_reason_too(
    comment: str, marker: str
) -> None:
    """File-wide and type-checker suppressions are held to the same rule."""
    source = f"VALUE = 1  {comment}\n"

    assert find_unreasoned(source) == [Violation(line=1, marker=marker)]


@pytest.mark.parametrize(
    "comment",
    [
        f"{RUFF_NOQA}: F401 -- re-exported",
        f"{RUFF_DISABLE}[F401] -- re-exported",
        f"{RUFF_IGNORE}[F401] -- re-exported",
        f"{TYPE_IGNORE}[assignment] -- stub is wrong",
        f"{PYRIGHT_SETTING} -- generated code",
    ],
)
def test_other_ways_to_silence_a_checker_pass_with_a_reason(comment: str) -> None:
    """A reason after ` -- ` is enough for every suppression."""
    assert find_unreasoned(f"VALUE = 1  {comment}\n") == []
