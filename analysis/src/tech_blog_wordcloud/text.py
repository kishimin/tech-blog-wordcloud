"""Take the sentences out of an article's HTML (docs/design.md 4.2)."""

import re

from selectolax.lexbor import LexborHTMLParser

from tech_blog_wordcloud.articles import Article

# What is not a sentence, by the selectors of the table in docs/design.md 4.2. The
# same list serves both media: no class of one medium means something else on the
# other, and the table's rows differ only in where each medium puts the element.
_NOT_SENTENCES = (
    "pre, code, img, iframe, script, embed-katex, "
    "div.code-frame, div.code-block-container, blockquote.twitter-tweet, .embed-block"
)

_QIITA = "qiita"

# Separates two pieces of text. A control character never appears in an article, and
# the formula pattern below must not reach across it.
_LINE_BREAK = "\x1f"

# From the scheme to a space or a character outside ASCII, so that a URL that is
# followed directly by Japanese does not take the Japanese along.
_URL = re.compile(r"https?://[\x21-\x7e]*")
# Qiita keeps a formula in the text as it was typed. `$$…$$` is a formula unless it
# is empty; the content may hold a lone `$` but never two in a row.
_DISPLAY_FORMULA = re.compile(r"\$\$(?:[^$]|\$(?!\$))+\$\$")
# `$…$` is a formula only when neither side of it touches a space and no digit
# follows, which keeps "$100 と $200" apart from a formula. The content never holds
# a `$`, so each attempt ends at the next one and the scan stays linear.
_INLINE_FORMULA = re.compile(r"\$(?![\s$])[^$\x1f]*?(?<![\s$])\$(?![0-9])")


def extract_text(article: Article) -> str:
    """Return the title and the sentences of the body, one element per line."""
    tree = LexborHTMLParser(article.html)
    # Children come after their parents, so removing from the end never touches a
    # node that went away together with its parent.
    for node in reversed(tree.css(_NOT_SENTENCES)):
        node.decompose()
    pieces = (tree.text(separator=_LINE_BREAK) or "").split(_LINE_BREAK)
    lines = [
        line
        for piece in pieces
        for line in _sentences(piece, formulas=article.source == _QIITA)
    ]
    return "\n".join([_one_line(article.title), *lines])


def _one_line(text: str) -> str:
    """Join the words of the text with single spaces."""
    return " ".join(text.split())


def _sentences(piece: str, *, formulas: bool) -> list[str]:
    """Return the lines a piece of text leaves once URLs and formulas are removed."""
    text = _URL.sub(_LINE_BREAK, _one_line(piece))
    if formulas:
        text = _DISPLAY_FORMULA.sub(_LINE_BREAK, text)
        text = _INLINE_FORMULA.sub(_LINE_BREAK, text)
    return [line for part in text.split(_LINE_BREAK) if (line := part.strip())]
