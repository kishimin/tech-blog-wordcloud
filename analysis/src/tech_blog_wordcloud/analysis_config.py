"""Read the settings that the Worker answers with (docs/api-design.md)."""

from dataclasses import dataclass

from tech_blog_wordcloud.media_json import (
    JsonObject,
    MediaFailedError,
    array_of,
    as_object,
    text_of,
)
from tech_blog_wordcloud.user_dictionary import DictionaryEntry, PosKind

_POS_KINDS: dict[str, PosKind] = {"proper": "proper", "common": "common"}


class ConfigShapeError(Exception):
    """The settings are not of the shape the contract promises."""


@dataclass(frozen=True)
class AnalysisConfig:
    """What the owner set on the admin site. An empty account means not set."""

    qiita_user_id: str
    zenn_username: str
    included_pos: tuple[str, ...]
    excluded_words: tuple[str, ...]
    user_dictionary: tuple[DictionaryEntry, ...]


def parse_config(payload: object) -> AnalysisConfig:
    """Return the settings, or raise ConfigShapeError naming what is wrong.

    The message names a field and never quotes a value: the owner's words must not
    reach the log.
    """
    try:
        return _parse(as_object(payload))
    except MediaFailedError as error:
        raise ConfigShapeError(str(error)) from error


def _parse(fields: JsonObject) -> AnalysisConfig:
    return AnalysisConfig(
        qiita_user_id=text_of(fields, "qiitaUserId"),
        zenn_username=text_of(fields, "zennUsername"),
        included_pos=_texts_of(fields, "includedPos"),
        excluded_words=_texts_of(fields, "excludedWords"),
        user_dictionary=tuple(_entries_of(fields)),
    )


def _items_of(fields: JsonObject, name: str) -> list[object]:
    """Return the field as a list, naming it when it is not one."""
    try:
        return array_of(fields, name)
    except MediaFailedError as error:
        message = f"{name} should be an array"
        raise MediaFailedError(message) from error


def _entries_of(fields: JsonObject) -> list[DictionaryEntry]:
    items = _items_of(fields, "userDictionary")
    if not all(isinstance(item, dict) for item in items):
        message = "userDictionary should hold objects only"
        raise MediaFailedError(message)
    return [_entry_of(as_object(item)) for item in items]


def _texts_of(fields: JsonObject, name: str) -> tuple[str, ...]:
    items = _items_of(fields, name)
    if not all(isinstance(item, str) for item in items):
        message = f"{name} should hold strings only"
        raise MediaFailedError(message)
    return tuple(str(item) for item in items)


def _entry_of(fields: JsonObject) -> DictionaryEntry:
    pos = _POS_KINDS.get(text_of(fields, "pos"))
    if pos is None:
        message = "pos should be proper or common"
        raise MediaFailedError(message)
    return DictionaryEntry(
        surface=text_of(fields, "surface"),
        reading=text_of(fields, "reading"),
        normalized_form=text_of(fields, "normalizedForm"),
        pos=pos,
    )
