"""The CSV of the user dictionary in the V1 form of Sudachi (docs/design.md 4.3)."""

import csv
import io

import pytest

from tech_blog_wordcloud.user_dictionary import (
    HEADER,
    DictionaryEntry,
    dictionary_csv,
)

PROPER = DictionaryEntry("雲海手帳", "ウンカイテチョウ", "雲海手帳", "proper")
COMMON = DictionaryEntry("庭園手帳", "テイエンテチョウ", "庭園手帳", "common")


def _identity(text: str) -> str:
    return text


def _rows(text: str) -> list[dict[str, str]]:
    """Read the CSV back the way a reader of any CSV does, quotes and breaks too."""
    reader = csv.DictReader(io.StringIO(text, newline=""))
    assert tuple(reader.fieldnames or ()) == HEADER
    return list(reader)


def test_the_first_line_names_the_eighteen_columns_of_the_form() -> None:
    """Sudachi needs the header, and the last column carries the registered form."""
    assert HEADER == (
        "IndexForm",
        "LeftId",
        "RightId",
        "Cost",
        "Headword",
        "POS1",
        "POS2",
        "POS3",
        "POS4",
        "POS5",
        "POS6",
        "ReadingForm",
        "NormalizedForm",
        "DictionaryForm",
        "SplitA",
        "SplitB",
        "WordStructure",
        "UserData",
    )
    assert dictionary_csv([], _identity).splitlines() == [",".join(HEADER)]


def test_a_proper_noun_is_a_proper_noun_of_the_connection_id_4786() -> None:
    """The cost is the one that asks Sudachi to estimate it."""
    (row,) = _rows(dictionary_csv([PROPER], _identity))

    assert row == {
        "IndexForm": "雲海手帳",
        "LeftId": "4786",
        "RightId": "4786",
        "Cost": "-32768",
        "Headword": "雲海手帳",
        "POS1": "名詞",
        "POS2": "固有名詞",
        "POS3": "一般",
        "POS4": "*",
        "POS5": "*",
        "POS6": "*",
        "ReadingForm": "ウンカイテチョウ",
        "NormalizedForm": "",
        "DictionaryForm": "",
        "SplitA": "",
        "SplitB": "",
        "WordStructure": "",
        "UserData": "雲海手帳",
    }


def test_a_common_noun_is_a_common_noun_of_the_connection_id_5146() -> None:
    """The two kinds differ in the connection ids and in the second part of speech."""
    (row,) = _rows(dictionary_csv([COMMON], _identity))

    assert (row["LeftId"], row["RightId"]) == ("5146", "5146")
    assert (row["POS1"], row["POS2"], row["POS3"]) == ("名詞", "普通名詞", "一般")


def test_the_index_form_is_the_normalized_surface_and_the_headword_is_not() -> None:
    """Sudachi normalizes a text before it looks a word up, so the index must match."""
    entry = DictionaryEntry("Kumo Memo", "クモメモ", "Kumo Memo", "proper")

    (row,) = _rows(dictionary_csv([entry], str.lower))

    assert row["IndexForm"] == "kumo memo"
    assert row["Headword"] == "Kumo Memo"
    assert row["UserData"] == "Kumo Memo"


@pytest.mark.parametrize(
    "normalized",
    [
        "朝霧,手帳",
        '引用"符"と""',
        "行\n改め",
        "行\r\n改め",
        " 前後の空白 ",
        "\uff41\uff42\uff43 \uff21\uff22\uff23",
        "😀",
    ],
)
def test_the_registered_form_is_kept_exactly_in_the_user_data_column(
    normalized: str,
) -> None:
    """A comma in the NormalizedForm column would be read as a reference."""
    entry = DictionaryEntry("朝霧手帳", "アサギリテチョウ", normalized, "proper")

    (row,) = _rows(dictionary_csv([entry], _identity))

    assert row["UserData"] == normalized
    assert row["NormalizedForm"] == ""


def test_a_backslash_is_escaped_because_sudachi_reads_it_as_an_escape() -> None:
    """Left alone, a form like \\u0041 would be registered as the letter A."""
    entry = DictionaryEntry("\\猫", "\\ネコ", "\\u0041", "proper")

    (row,) = _rows(dictionary_csv([entry], _identity))

    assert row["IndexForm"] == r"\u005c猫"
    assert row["Headword"] == r"\u005c猫"
    assert row["ReadingForm"] == r"\u005cネコ"
    assert row["UserData"] == r"\u005cu0041"


def test_the_entries_keep_their_order() -> None:
    """When two surfaces are the same, the first row wins in Sudachi."""
    rows = _rows(dictionary_csv([COMMON, PROPER], _identity))

    assert [row["Headword"] for row in rows] == ["庭園手帳", "雲海手帳"]
