"""Read the JSON a medium returned, and fail when it is not of the expected shape."""

from datetime import datetime
from typing import TypeGuard

type JsonObject = dict[str, object]


class MediaFailedError(Exception):
    """A medium did not answer in the way the design expects."""


def _is_object(value: object) -> TypeGuard[JsonObject]:
    # JSON object keys are always strings.
    return isinstance(value, dict)


def _is_array(value: object) -> TypeGuard[list[object]]:
    return isinstance(value, list)


def as_object(value: object) -> JsonObject:
    """Return the value when it is an object."""
    if not _is_object(value):
        message = "an object was expected"
        raise MediaFailedError(message)
    return value


def as_array(value: object) -> list[object]:
    """Return the value when it is an array."""
    if not _is_array(value):
        message = "an array was expected"
        raise MediaFailedError(message)
    return value


def object_of(fields: JsonObject, name: str) -> JsonObject:
    """Return the field when it is an object."""
    return as_object(fields.get(name))


def array_of(fields: JsonObject, name: str) -> list[object]:
    """Return the field when it is an array."""
    return as_array(fields.get(name))


def text_of(fields: JsonObject, name: str) -> str:
    """Return the field when it is a string."""
    value = fields.get(name)
    if not isinstance(value, str):
        message = f"{name} should be a string"
        raise MediaFailedError(message)
    return value


def flag_of(fields: JsonObject, name: str) -> bool:
    """Return the field when it is a boolean."""
    value = fields.get(name)
    if not isinstance(value, bool):
        message = f"{name} should be a boolean"
        raise MediaFailedError(message)
    return value


def page_of(fields: JsonObject, name: str) -> int | None:
    """Return the field when it is an integer or null."""
    value = fields.get(name, ...)
    if value is None:
        return None
    # A boolean is an integer in Python but not in JSON.
    if isinstance(value, bool) or not isinstance(value, int):
        message = f"{name} should be an integer or null"
        raise MediaFailedError(message)
    return value


def moment_of(fields: JsonObject, name: str) -> datetime:
    """Return the field when it is an ISO 8601 date and time with a time zone."""
    text = text_of(fields, name)
    try:
        moment = datetime.fromisoformat(text)
    except ValueError as error:
        message = f"{name} should be a date and time"
        raise MediaFailedError(message) from error
    if moment.utcoffset() is None:
        message = f"{name} should have a time zone"
        raise MediaFailedError(message)
    return moment
