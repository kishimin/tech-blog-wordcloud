"""Split a long line for Sudachi without cutting a character (docs/design.md 4.3)."""

import pytest

from tech_blog_wordcloud.line_split import MAX_BYTES, split_line

# The fullwidth marks are written as code points: they look like the ASCII ones.
BANG = "\uff01"
QUESTION = "\uff1f"
COMMA = "\uff0c"
# Three bytes in UTF-8, and the most that fit in a piece.
KANA = "あ"
MOST_KANA = MAX_BYTES // 3


def _bytes(text: str) -> int:
    return len(text.encode("utf-8"))


def test_the_limit_is_the_most_sudachi_takes_at_once() -> None:
    """Sudachi fails on a text of more bytes than this."""
    assert MAX_BYTES == 49_149


@pytest.mark.parametrize("line", ["", "猫が走る。", "a" * MAX_BYTES, KANA * MOST_KANA])
def test_a_line_within_the_limit_is_passed_on_whole(line: str) -> None:
    """The limit itself is still allowed, in bytes and not in characters."""
    assert split_line(line) == [line]


def test_a_line_one_byte_over_the_limit_is_split_in_two() -> None:
    """Every piece fits, and together the pieces are the line."""
    line = "a" * (MAX_BYTES + 1)

    pieces = split_line(line)

    assert [len(piece) for piece in pieces] == [MAX_BYTES, 1]
    assert "".join(pieces) == line


def test_a_character_is_never_cut_in_the_middle() -> None:
    """The first piece ends at the last whole character that fits."""
    line = KANA * (MOST_KANA + 1)

    pieces = split_line(line)

    assert [len(piece) for piece in pieces] == [MOST_KANA, 1]
    assert "".join(pieces) == line


def test_a_line_many_times_over_the_limit_makes_pieces_that_all_fit() -> None:
    """No piece is empty or too large, and nothing is lost or added."""
    line = "猫が走る。" * 40_000

    pieces = split_line(line)

    assert len(pieces) > 2
    assert all(0 < _bytes(piece) <= MAX_BYTES for piece in pieces)
    assert "".join(pieces) == line


def test_the_line_is_cut_after_the_last_end_of_a_sentence_that_fits() -> None:
    """A sentence is not cut in two when one can be kept whole."""
    line = KANA * 100 + "。" + KANA * 100 + BANG + KANA * (MOST_KANA + 5)

    pieces = split_line(line)

    assert pieces[0] == KANA * 100 + "。" + KANA * 100 + BANG
    assert "".join(pieces) == line


@pytest.mark.parametrize("end", ["。", BANG, QUESTION, "!", "?"])
def test_each_end_of_a_sentence_is_a_place_to_cut(end: str) -> None:
    """The mark stays with the sentence it ends."""
    line = KANA * 100 + end + KANA * MOST_KANA

    assert split_line(line)[0] == KANA * 100 + end


@pytest.mark.parametrize("pause", ["、", COMMA, " ", "\u3000", "\t"])
def test_without_an_end_of_a_sentence_the_line_is_cut_after_a_pause(
    pause: str,
) -> None:
    """A comma or a space is the next best place."""
    line = KANA * 100 + pause + KANA * MOST_KANA

    assert split_line(line)[0] == KANA * 100 + pause


def test_an_end_of_a_sentence_is_preferred_to_a_later_pause() -> None:
    """The kind of place counts before how far it lets the piece go."""
    line = KANA * 10 + "。" + KANA * 10 + "、" + KANA * MOST_KANA

    assert split_line(line)[0] == KANA * 10 + "。"


def test_a_place_to_cut_beyond_the_limit_is_not_used() -> None:
    """The mark that does not fit in the first piece is for the second."""
    line = KANA * MOST_KANA + "。" + KANA * 10

    assert split_line(line) == [KANA * MOST_KANA, "。" + KANA * 10]


def test_without_a_place_to_cut_the_line_is_cut_where_the_limit_is() -> None:
    """A word that is longer than a piece cannot be kept whole."""
    line = KANA * (2 * MOST_KANA + 1)

    assert [len(piece) for piece in split_line(line)] == [MOST_KANA, MOST_KANA, 1]


def test_a_dot_is_not_a_place_to_cut() -> None:
    """A number such as 1.2 must not be split, so the dot is not told from the rest."""
    line = KANA * 100 + "1.2" + KANA * MOST_KANA

    first = split_line(line)[0]

    assert _bytes(first) > MAX_BYTES - 3
    assert "1.2" in first
