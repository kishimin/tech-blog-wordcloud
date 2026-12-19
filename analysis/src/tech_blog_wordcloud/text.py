"""Take the sentences out of an article's HTML (docs/design.md 4.2)."""

import re

from selectolax.lexbor import LexborHTMLParser, LexborNode

from tech_blog_wordcloud.articles import Article

# What is not a sentence, by the selectors of the table in docs/design.md 4.2. The
# same list serves both media: no class of one medium means something else on the
# other, and the table's rows differ only in where each medium puts the element.
_NOT_SENTENCES = (
    "pre, code, img, iframe, script, embed-katex, "
    "div.code-frame, div.code-block-container, blockquote.twitter-tweet, .embed-block"
)

_QIITA = "qiita"

# The elements that sit inside a line of a paragraph, as Qiita renders one.
_INLINE_TAGS = frozenset(
    {"a", "b", "em", "i", "strong", "span", "del", "s", "u", "mark", "sub", "sup"}
)

# Separates two pieces of text. A control character never appears in an article, and
# the formula pattern below must not reach across it.
_LINE_BREAK = "\x1f"
# Stands for a `br` that sits inside a paragraph. Unlike the mark above it keeps the
# pieces on its two sides in one run, which is the only way a `$$…$$` can reach across
# lines. It is not one of \x1c-\x1f, which `str.split` would take for white space.
_SOFT_BREAK = "\x01"

# From the scheme to a space or a character outside ASCII, so that a URL that is
# followed directly by Japanese does not take the Japanese along.
_URL = re.compile(r"https?://[\x21-\x7e]*")
# Qiita keeps a formula in the text as it was typed. `$$…$$` is a formula unless it
# is empty; the content may hold a lone `$` but never two in a row.
_DISPLAY_FORMULA = re.compile(r"\$\$(?:[^$]|\$(?!\$))+\$\$")
# `$…$` is a formula only when neither side of it touches a space and no digit
# follows, which keeps "$100 と $200" apart from a formula. The content never holds
# a `$`, so each attempt ends at the next one and the scan stays linear.
_INLINE_FORMULA = re.compile(r"\$(?![\s$])[^$\x1f\x01]*?(?<![\s$])\$(?![0-9])")


def extract_text(article: Article) -> str:
    """Return the title and the sentences of the body, one element per line."""
    tree = LexborHTMLParser(article.html)
    # Children come after their parents, so removing from the end never touches a
    # node that went away together with its parent.
    for node in reversed(tree.css(_NOT_SENTENCES)):
        node.decompose()
    formulas = article.source == _QIITA
    if formulas:
        for line_break in tree.css("br"):
            if _is_inside_text(line_break):
                line_break.replace_with(_SOFT_BREAK)
    pieces = (tree.text(separator=_LINE_BREAK) or "").split(_LINE_BREAK)
    lines = [
        line for run in _runs(pieces) for line in _sentences(run, formulas=formulas)
    ]
    return "\n".join([_one_line(article.title), *lines])


def _is_inside_text(line_break: LexborNode) -> bool:
    """Tell whether words or an inline element stand on both sides of the `br`."""
    return _has_inline_beside(line_break, "prev") and _has_inline_beside(
        line_break, "next"
    )


def _has_inline_beside(line_break: LexborNode, side: str) -> bool:
    """Tell whether the nearest content on a side of the `br` is part of its line.

    A block element there means that the `br` stands between paragraphs, where no
    formula can continue.
    """
    neighbour = getattr(line_break, side)
    while neighbour is not None:
        if neighbour.tag == "-text":
            if neighbour.text_content.strip():
                return True
        elif neighbour.tag in _INLINE_TAGS:
            return True
        elif neighbour.tag != "br":
            return False
        neighbour = getattr(neighbour, side)
    return False


def _runs(pieces: list[str]) -> list[str]:
    """Join the pieces that only a `br` of a paragraph separates, into one run each."""
    runs: list[list[str]] = []
    after_break = False
    for piece in map(_one_line, pieces):
        if not piece:
            continue
        if piece == _SOFT_BREAK:
            after_break = True
            continue
        if after_break and runs:
            runs[-1].append(piece)
        else:
            runs.append([piece])
        after_break = False
    return [_SOFT_BREAK.join(run) for run in runs]


def _one_line(text: str) -> str:
    """Join the words of the text with single spaces."""
    return " ".join(text.split())


def _sentences(run: str, *, formulas: bool) -> list[str]:
    """Return the lines a run of text leaves once URLs and formulas are removed."""
    text = _URL.sub(_LINE_BREAK, run)
    if formulas:
        text = _DISPLAY_FORMULA.sub(_LINE_BREAK, text)
        text = _INLINE_FORMULA.sub(_LINE_BREAK, text)
    return [
        line
        for part in text.replace(_SOFT_BREAK, _LINE_BREAK).split(_LINE_BREAK)
        if (line := part.strip())
    ]
