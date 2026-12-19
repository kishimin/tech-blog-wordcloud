"""Read the JSON a medium returned, and fail when it is not of the expected shape."""

from datetime import UTC, datetime

import pytest

from tech_blog_wordcloud.media_json import (
    MediaFailedError,
    array_of,
    as_array,
    as_object,
    flag_of,
    moment_of,
    object_of,
    page_of,
    text_of,
)

_NOT_OBJECTS = [None, 1, 1.5, True, "a", ["a"], []]
_NOT_ARRAYS = [None, 1, 1.5, True, "a", {"a": 1}, {}]


@pytest.mark.parametrize("value", _NOT_OBJECTS)
def test_only_an_object_is_an_object(value: object) -> None:
    """Anything else is a shape the design does not describe."""
    with pytest.raises(MediaFailedError, match=r"^an object was expected$"):
        as_object(value)


@pytest.mark.parametrize("value", _NOT_ARRAYS)
def test_only_an_array_is_an_array(value: object) -> None:
    """Anything else is a shape the design does not describe."""
    with pytest.raises(MediaFailedError, match=r"^an array was expected$"):
        as_array(value)


def test_an_object_and_an_array_are_returned_as_they_are() -> None:
    """Empty ones are objects and arrays as well."""
    assert as_object({}) == {}
    assert as_object({"a": [1]}) == {"a": [1]}
    assert as_array([]) == []
    assert as_array([1, "a"]) == [1, "a"]


def test_a_field_of_the_right_kind_is_returned() -> None:
    """The fields are read by name, and the other fields are left alone."""
    fields: dict[str, object] = {
        "text": "本文",
        "empty": "",
        "flag": False,
        "object": {"a": 1},
        "array": [1],
        "other": 5,
    }

    assert text_of(fields, "text") == "本文"
    assert text_of(fields, "empty") == ""
    assert flag_of(fields, "flag") is False
    assert object_of(fields, "object") == {"a": 1}
    assert array_of(fields, "array") == [1]


@pytest.mark.parametrize("value", [None, 1, True, ["a"], {"a": 1}])
def test_a_field_that_is_not_text_fails_with_its_name(value: object) -> None:
    """The message names the field, so that a changed API can be told apart."""
    with pytest.raises(MediaFailedError, match=r"^title should be a string$"):
        text_of({"title": value}, "title")


def test_a_missing_field_fails_with_its_name() -> None:
    """A field that is absent is no better than one of the wrong kind."""
    with pytest.raises(MediaFailedError, match=r"^title should be a string$"):
        text_of({}, "title")
    with pytest.raises(MediaFailedError, match=r"^private should be a boolean$"):
        flag_of({}, "private")
    with pytest.raises(MediaFailedError, match=r"^an object was expected$"):
        object_of({}, "article")
    with pytest.raises(MediaFailedError, match=r"^an array was expected$"):
        array_of({}, "articles")


@pytest.mark.parametrize("value", [None, 0, 1, "true", "false", [], {}])
def test_a_field_that_is_not_a_boolean_fails_with_its_name(value: object) -> None:
    """Zero and one are numbers, not booleans."""
    with pytest.raises(MediaFailedError, match=r"^private should be a boolean$"):
        flag_of({"private": value}, "private")


@pytest.mark.parametrize("value", [True, False])
def test_both_booleans_are_read(value: object) -> None:
    """True and false are both answers."""
    assert flag_of({"private": value}, "private") is value


@pytest.mark.parametrize("value", [1, 2, 10, 0, -1])
def test_an_integer_is_a_page(value: int) -> None:
    """Which integer is a good page is for the caller to say."""
    assert page_of({"next_page": value}, "next_page") == value


def test_null_means_that_there_is_no_next_page() -> None:
    """Null is the end of the list, and is not a failure."""
    assert page_of({"next_page": None}, "next_page") is None


@pytest.mark.parametrize("value", ["2", 2.0, 2.5, True, False, [2], {"page": 2}])
def test_a_page_that_is_not_an_integer_fails_with_its_name(value: object) -> None:
    """A boolean is an integer in Python but not in JSON."""
    with pytest.raises(
        MediaFailedError, match=r"^next_page should be an integer or null$"
    ):
        page_of({"next_page": value}, "next_page")


def test_a_missing_page_fails_instead_of_ending_the_list() -> None:
    """Only an explicit null ends the list."""
    with pytest.raises(
        MediaFailedError, match=r"^next_page should be an integer or null$"
    ):
        page_of({}, "next_page")


@pytest.mark.parametrize(
    ("text", "moment"),
    [
        ("2026-03-01T21:15:30Z", datetime(2026, 3, 1, 21, 15, 30, tzinfo=UTC)),
        ("2026-03-01T21:15:30+00:00", datetime(2026, 3, 1, 21, 15, 30, tzinfo=UTC)),
        ("2026-03-02T06:15:30+09:00", datetime(2026, 3, 1, 21, 15, 30, tzinfo=UTC)),
    ],
)
def test_a_date_with_a_time_zone_is_the_moment_it_names(
    text: str, moment: datetime
) -> None:
    """The offset is applied, not dropped."""
    assert moment_of({"at": text}, "at") == moment


@pytest.mark.parametrize("text", ["", "now", "2026-13-01T00:00:00Z", "01/02/2026"])
def test_text_that_is_not_a_date_fails_with_its_name(text: str) -> None:
    """An unreadable date is a shape the design does not describe."""
    with pytest.raises(MediaFailedError, match=r"^at should be a date and time$"):
        moment_of({"at": text}, "at")


@pytest.mark.parametrize("text", ["2026-03-01T21:15:30", "2026-03-01"])
def test_a_date_without_a_time_zone_fails_with_its_name(text: str) -> None:
    """Without a zone the moment is not known."""
    with pytest.raises(MediaFailedError, match=r"^at should have a time zone$"):
        moment_of({"at": text}, "at")


def test_a_date_that_is_not_text_fails_as_any_other_field_does() -> None:
    """The field has to be a string before it can be a date."""
    with pytest.raises(MediaFailedError, match=r"^at should be a string$"):
        moment_of({"at": 20260301}, "at")
