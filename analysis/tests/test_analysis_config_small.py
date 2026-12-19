"""Read the settings the Worker answers with (docs/api-design.md)."""

import copy

import pytest

from tech_blog_wordcloud.analysis_config import (
    AnalysisConfig,
    ConfigShapeError,
    parse_config,
)
from tech_blog_wordcloud.user_dictionary import DictionaryEntry

ENTRY = {
    "surface": "雲海手帳",
    "reading": "ウンカイテチョウ",
    "normalizedForm": "雲海,手帳",
    "pos": "proper",
}
PAYLOAD: dict[str, object] = {
    "qiitaUserId": "kitchen-notes",
    "zennUsername": "garden-notes",
    "includedPos": ["名詞", "動詞"],
    "excludedWords": ["こと", "もの"],
    "userDictionary": [ENTRY],
}


def _with(**changes: object) -> dict[str, object]:
    return {**copy.deepcopy(PAYLOAD), **changes}


def test_a_complete_answer_becomes_the_settings() -> None:
    """Every field is carried over, the dictionary in the order it came in."""
    second = {**ENTRY, "surface": "庭園手帳", "pos": "common"}

    config = parse_config(_with(userDictionary=[ENTRY, second]))

    assert config == AnalysisConfig(
        qiita_user_id="kitchen-notes",
        zenn_username="garden-notes",
        included_pos=("名詞", "動詞"),
        excluded_words=("こと", "もの"),
        user_dictionary=(
            DictionaryEntry("雲海手帳", "ウンカイテチョウ", "雲海,手帳", "proper"),
            DictionaryEntry("庭園手帳", "ウンカイテチョウ", "雲海,手帳", "common"),
        ),
    )


def test_unset_accounts_and_empty_lists_are_settings_too() -> None:
    """An empty string means that the medium is not set, and a list may be empty."""
    config = parse_config(
        _with(
            qiitaUserId="",
            zennUsername="",
            includedPos=[],
            excludedWords=[],
            userDictionary=[],
        )
    )

    assert config == AnalysisConfig("", "", (), (), ())


def test_a_key_that_the_analysis_does_not_know_is_ignored() -> None:
    """The Worker may add to its answer without breaking the analysis."""
    assert parse_config(_with(somethingNew=1)) == parse_config(PAYLOAD)


@pytest.mark.parametrize(
    "payload",
    [None, [], "settings", 12, True],
    ids=["null", "array", "string", "number", "boolean"],
)
def test_an_answer_that_is_not_an_object_is_refused(payload: object) -> None:
    """The settings are one JSON object."""
    with pytest.raises(ConfigShapeError):
        parse_config(payload)


@pytest.mark.parametrize(
    "name",
    ["qiitaUserId", "zennUsername", "includedPos", "excludedWords", "userDictionary"],
)
def test_an_answer_without_a_field_is_refused_with_its_name(name: str) -> None:
    """Whichever field is missing, the message says which."""
    payload = _with()
    del payload[name]

    with pytest.raises(ConfigShapeError, match=name):
        parse_config(payload)


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("qiitaUserId", 5),
        ("qiitaUserId", None),
        ("zennUsername", ["garden-notes"]),
        ("includedPos", "名詞"),
        ("includedPos", ["名詞", 3]),
        ("excludedWords", {"こと": 1}),
        ("excludedWords", ["こと", None]),
        ("userDictionary", ENTRY),
        ("userDictionary", ["雲海手帳"]),
    ],
)
def test_a_field_of_another_type_is_refused_with_its_name(
    name: str, value: object
) -> None:
    """A string list holds strings only, and the dictionary holds objects only."""
    with pytest.raises(ConfigShapeError, match=name):
        parse_config(_with(**{name: value}))


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("surface", 1),
        ("reading", None),
        ("normalizedForm", ["雲海"]),
        ("pos", "other"),
        ("pos", 1),
        ("pos", "Proper"),
    ],
)
def test_an_entry_with_a_wrong_field_is_refused(name: str, value: object) -> None:
    """The part of speech is one of the two the admin site offers."""
    with pytest.raises(ConfigShapeError, match=name):
        parse_config(_with(userDictionary=[{**ENTRY, name: value}]))


@pytest.mark.parametrize("name", ["surface", "reading", "normalizedForm", "pos"])
def test_an_entry_without_a_field_is_refused(name: str) -> None:
    """Each of the four is needed to build the dictionary."""
    entry = {key: value for key, value in ENTRY.items() if key != name}

    with pytest.raises(ConfigShapeError, match=name):
        parse_config(_with(userDictionary=[entry]))


def test_the_message_never_quotes_a_value_of_the_answer() -> None:
    """The answer holds the owner's words, which are not written anywhere."""
    owners_word = "秘密の語"

    with pytest.raises(ConfigShapeError) as error:
        parse_config(
            _with(
                userDictionary=[{**ENTRY, "surface": owners_word, "pos": owners_word}]
            )
        )

    assert owners_word not in str(error.value)
