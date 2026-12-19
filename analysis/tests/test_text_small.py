"""Take the sentences out of an article's HTML (docs/design.md 4.2)."""

import time
from datetime import UTC, datetime

import pytest

from tech_blog_wordcloud.articles import Article
from tech_blog_wordcloud.text import extract_text

TITLE = "朝の散歩"
QIITA = "qiita"
ZENN = "zenn"
# A pathological input is as long as an article could ever be, many times over.
LONG = 100_000
# Seconds that a scan of such an input may take.
TIME_LIMIT = 10


def _article(html: str, *, source: str = ZENN, title: str = TITLE) -> Article:
    return Article(
        source=source,
        source_id="sample",
        title=title,
        url="https://example.com/sample",
        published_at=datetime(2026, 4, 1, tzinfo=UTC),
        html=html,
    )


def _lines(html: str, *, source: str = ZENN) -> list[str]:
    """Return the lines after the title."""
    return extract_text(_article(html, source=source)).split("\n")[1:]


# --- the title and the lines


def test_the_title_is_the_first_line_and_each_paragraph_has_a_line() -> None:
    """Title and body are told apart by the lines, with no trailing newline."""
    text = extract_text(_article("<p>空が高い。</p><p>風が涼しい。</p>"))

    assert text == f"{TITLE}\n空が高い。\n風が涼しい。"


def test_a_body_without_sentences_leaves_only_the_title() -> None:
    """Nothing but the title remains, and no empty line follows it."""
    assert extract_text(_article("")) == TITLE
    assert extract_text(_article("<p> </p>\n<hr>")) == TITLE


def test_a_title_stays_on_the_first_line_even_when_it_has_a_line_break() -> None:
    """The first line is the title as a whole, so the break becomes a space."""
    text = extract_text(_article("<p>本文</p>", title="朝の\n散歩  記"))

    assert text == "朝の 散歩 記\n本文"


@pytest.mark.parametrize(
    "html",
    [
        pytest.param("<h1>文</h1>", id="h1"),
        pytest.param("<h6>文</h6>", id="h6"),
        pytest.param("<p>文</p>", id="paragraph"),
        pytest.param("<ul><li>文</li></ul>", id="list-item"),
        pytest.param("<table><tr><th>文</th></tr></table>", id="table-header"),
        pytest.param("<table><tr><td>文</td></tr></table>", id="table-cell"),
        pytest.param("<blockquote><p>文</p></blockquote>", id="quotation"),
        pytest.param("<figure><figcaption>文</figcaption></figure>", id="caption"),
    ],
)
@pytest.mark.parametrize("source", [QIITA, ZENN])
def test_every_kind_of_sentence_is_kept(html: str, source: str) -> None:
    """The sentence of each element the design names reaches the text."""
    assert _lines(html, source=source) == ["文"]


def test_inline_elements_stand_on_lines_of_their_own() -> None:
    """A word does not join the text beside a `strong`, an `a` or a `br`."""
    html = "<p>前<strong>中</strong>後<a href='#x'>リンク</a>末<br>改行後</p>"

    assert _lines(html) == ["前", "中", "後", "リンク", "末", "改行後"]


def test_elements_without_any_white_space_between_them_stay_apart() -> None:
    """Tags that touch each other in the source still give separate lines."""
    html = (
        "<h2>見出し</h2><p>段落</p><ul><li>一</li><li>二<ul><li>三</li></ul></li></ul>"
    )

    assert _lines(html) == ["見出し", "段落", "一", "二", "三"]


def test_a_line_break_inside_a_text_does_not_split_the_sentence() -> None:
    """Only elements separate lines; white space in the source only separates words."""
    assert _lines("<p>火を\n  弱める\u3000こと</p>") == ["火を 弱める こと"]


def test_character_references_are_decoded() -> None:
    """The text is what the reader sees, not the markup."""
    assert _lines("<p>塩 &amp; 胡椒 &lt;少々&gt;</p>") == ["塩 & 胡椒 <少々>"]


def test_comments_are_not_text() -> None:
    """A comment is not read by anyone."""
    assert _lines("<p>前<!-- 隠す -->後</p>") == ["前", "後"]


def test_broken_html_is_read_as_a_browser_would() -> None:
    """Unclosed tags do not lose the text."""
    assert _lines("<p>一つ目<p>二つ目<ul><li>三つ目") == [
        "一つ目",
        "二つ目",
        "三つ目",
    ]


# --- what is left out


@pytest.mark.parametrize(
    "removed",
    [
        pytest.param("<pre>消える</pre>", id="pre"),
        pytest.param("<code>消える</code>", id="inline-code"),
        pytest.param("<pre><code>消える</code></pre>", id="code-in-pre"),
        pytest.param('<div class="code-frame">消える</div>', id="qiita-code-frame"),
        pytest.param(
            '<div class="code-frame" data-lang="math">'
            "<pre><code>消える</code></pre></div>",
            id="qiita-math-frame",
        ),
        pytest.param(
            '<div class="code-block-container"><span>消える</span></div>',
            id="zenn-code-block",
        ),
        pytest.param("<embed-katex>消える</embed-katex>", id="zenn-math"),
        pytest.param(
            '<section><eqn><embed-katex display-mode="1">消える</embed-katex></eqn>'
            "</section>",
            id="zenn-math-block",
        ),
        pytest.param('<img alt="消える" src="a.png">', id="image"),
        pytest.param('<p><img alt="消える" src="a.png"></p>', id="image-paragraph"),
        pytest.param("<iframe>消える</iframe>", id="iframe"),
        pytest.param("<script>消える()</script>", id="script"),
        pytest.param(
            '<blockquote class="twitter-tweet"><p>消える</p>消える</blockquote>',
            id="qiita-embedded-post",
        ),
        pytest.param(
            '<blockquote class="x twitter-tweet y"><p>消える</p></blockquote>',
            id="qiita-embedded-post-among-classes",
        ),
        pytest.param('<span class="embed-block">消える</span>', id="embed-block"),
        pytest.param(
            '<div class="zenn-embedded embed-block"><span>消える</span></div>',
            id="embed-block-among-classes",
        ),
    ],
)
@pytest.mark.parametrize("source", [QIITA, ZENN])
def test_what_is_not_a_sentence_is_left_out_and_its_neighbours_stay(
    removed: str, source: str
) -> None:
    """Each element of the design's table goes, with everything inside it."""
    assert _lines(f"<p>前</p>{removed}<p>後</p>", source=source) == ["前", "後"]


@pytest.mark.parametrize(
    "kept",
    [
        pytest.param('<div class="code-frames">残る</div>', id="similar-class"),
        pytest.param('<span class="code-frame">残る</span>', id="code-frame-not-a-div"),
        pytest.param(
            '<span class="code-block-container">残る</span>',
            id="code-block-container-not-a-div",
        ),
        pytest.param('<div class="twitter-tweet">残る</div>', id="not-a-blockquote"),
        pytest.param("<blockquote>残る</blockquote>", id="plain-quotation"),
        pytest.param('<blockquote class="quote">残る</blockquote>', id="other-quote"),
        pytest.param('<div class="embed-blocks">残る</div>', id="similar-embed"),
        pytest.param("<figure><figcaption>残る</figcaption></figure>", id="caption"),
        pytest.param('<a href="#a">残る</a>', id="link"),
    ],
)
def test_what_only_looks_like_a_removed_element_stays(kept: str) -> None:
    """A class that merely resembles one of the table's, or another tag, is text."""
    assert _lines(f"<p>前</p>{kept}<p>後</p>") == ["前", "残る", "後"]


def test_a_caption_stays_when_the_image_beside_it_goes() -> None:
    """A figure keeps its text and loses its picture."""
    html = (
        '<figure><img src="a.png" alt="消える"><figcaption>残る</figcaption></figure>'
    )

    assert _lines(html) == ["残る"]


def test_removing_the_inline_code_splits_the_sentence_around_it() -> None:
    """The two halves of a sentence do not join into one word."""
    assert _lines("<p>火力は<code>w</code>で表す。</p>") == ["火力は", "で表す。"]


def test_the_hidden_link_that_follows_an_embed_leaves_no_text() -> None:
    """Zenn's link to the embedded page is a URL, which is left out."""
    html = (
        '<p>前</p><span class="embed-block"><iframe src="https://e.example.com">'
        "</iframe></span>"
        '<a href="https://park.example.com/tour" style="display:none">'
        "https://park.example.com/tour</a><p>後</p>"
    )

    assert _lines(html) == ["前", "後"]


# --- URLs


@pytest.mark.parametrize("source", [QIITA, ZENN])
@pytest.mark.parametrize(
    ("body", "lines"),
    [
        pytest.param("https://example.com/a?b=1#c", [], id="whole-line"),
        pytest.param("見る http://example.com/a 続き", ["見る", "続き"], id="http"),
        pytest.param("見るhttps://example.com/aを見る", ["見る", "を見る"], id="https"),
        pytest.param("末尾は https://example.com/end", ["末尾は"], id="at-the-end"),
        pytest.param(
            "一 https://a.example.com/x 二 https://b.example.com/y 三",
            ["一", "二", "三"],
            id="two-urls",
        ),
        pytest.param(
            "括弧 (https://example.com/p) 続き",
            ["括弧 (", "続き"],
            id="ascii-up-to-a-space",
        ),
        pytest.param(
            "見る https://example.com/a、続き", ["見る", "、続き"], id="comma"
        ),
        pytest.param("example.com は URL ではない", None, id="no-scheme"),
        pytest.param("ftp://example.com/a は対象外", None, id="other-scheme"),
        pytest.param("http:/example.com は対象外", None, id="one-slash"),
        pytest.param("https は安全", None, id="the-word-https"),
    ],
)
def test_urls_are_left_out_up_to_a_space_or_a_non_ascii_character(
    body: str, lines: list[str] | None, source: str
) -> None:
    """The URL goes, and the text on both sides of it stays on separate lines."""
    assert _lines(f"<p>{body}</p>", source=source) == (
        [body] if lines is None else lines
    )


def test_a_url_in_the_text_of_a_link_is_left_out_with_the_link_text_kept() -> None:
    """The visible URL goes, and the words of another link stay."""
    html = (
        '<p><a href="https://example.com/a">https://example.com/a</a>'
        '<a href="https://example.com/b">棚の整理術</a></p>'
    )

    assert _lines(html) == ["棚の整理術"]


# --- formulas written as text on Qiita


@pytest.mark.parametrize(
    ("body", "lines"),
    [
        pytest.param("$x$", [], id="inline-alone"),
        pytest.param("火力を$W_{fire}$と置く", ["火力を", "と置く"], id="inline"),
        pytest.param("$a$ と $b$", ["と"], id="two-formulas"),
        pytest.param("合計は$$\\sum T$$となる", ["合計は", "となる"], id="display"),
        pytest.param("$$ x $$", [], id="display-with-spaces"),
        pytest.param("前$$a$$中$$b$$後", ["前", "中", "後"], id="two-displays"),
        pytest.param("$x$a", ["a"], id="a-letter-after"),
        pytest.param("$x$。", ["。"], id="a-full-stop-after"),
        pytest.param("$ab$", [], id="two-characters"),
        pytest.param("$a b$", [], id="a-space-inside"),
        pytest.param("$100 と $200", ["$100 と $200"], id="prices"),
        pytest.param("$100 と $200 です", ["$100 と $200 です"], id="prices-then-text"),
        pytest.param("$$$$", ["$$$$"], id="empty-display"),
        pytest.param("$$", ["$$"], id="two-dollars"),
        pytest.param("$", ["$"], id="one-dollar"),
        pytest.param("$x", ["$x"], id="not-closed"),
        pytest.param("$ x$", ["$ x$"], id="space-after-the-opening"),
        pytest.param("$x $", ["$x $"], id="space-before-the-closing"),
        pytest.param("$\u3000x$", ["$ x$"], id="wide-space-after-the-opening"),
        pytest.param("$x\u3000$", ["$x $"], id="wide-space-before-the-closing"),
        pytest.param("$x$2", ["$x$2"], id="a-digit-after"),
        pytest.param("$x$9", ["$x$9"], id="the-digit-nine-after"),
        pytest.param("$x$0", ["$x$0"], id="the-digit-zero-after"),
        pytest.param("$特売$の札", ["の札"], id="japanese-inside"),
        # U+FF12, the full-width digit two: a `\d` would take it for a digit.
        pytest.param("$x$\uff12", ["\uff12"], id="a-wide-digit-after"),
        pytest.param("$$a$b$$", [], id="a-lone-dollar-inside-a-display"),
    ],
)
def test_qiita_formulas_in_the_text_are_left_out_but_prices_are_not(
    body: str, lines: list[str]
) -> None:
    """The rule of design 4.2: what opens, closes and follows a `$` decides."""
    assert _lines(f"<p>{body}</p>", source=QIITA) == lines


@pytest.mark.parametrize(
    "body",
    [
        "看板には$特売$という飾り文字があった。",
        "合計は$$\\sum T$$となる",
        "$x$",
        "火力を$W_{fire}$と置く",
    ],
)
def test_zenn_dollar_signs_are_never_formulas(body: str) -> None:
    """Zenn marks a formula with an element, so its dollar signs are plain text."""
    assert _lines(f"<p>{body}</p>", source=ZENN) == [body]


def test_a_url_with_dollar_signs_is_removed_whole_before_formulas_are_looked_for() -> (
    None
):
    """The dollar signs of a URL cannot open a formula that reaches past it."""
    html = "<p>前 https://example.com/a$b 中 $c$ 後 $</p>"

    assert _lines(html, source=QIITA) == ["前", "中", "後 $"]


def test_a_removed_formula_does_not_let_the_text_around_it_form_another() -> None:
    """The two halves left by a formula are separate lines, so they cannot close."""
    assert _lines("<p>$a $$b$$ c$</p>", source=QIITA) == ["$a", "c$"]


# --- formulas that Qiita breaks across lines


_MULTI_LINE_DISPLAY = "前<br>\n$$<br>\nx = y<br>\n$$<br>\n後"


def test_a_qiita_display_formula_is_left_out_when_br_breaks_it_across_lines() -> None:
    """Qiita turns each line break of a paragraph into a `br`, formulas included."""
    assert _lines(f"<p>{_MULTI_LINE_DISPLAY}</p>", source=QIITA) == ["前", "後"]


def test_a_br_inside_a_display_formula_may_stand_beside_another_element() -> None:
    """An inline element between the lines does not stop the formula from closing."""
    html = "<p>前<br>$$<br><strong>x</strong><br>$$<br>後</p>"

    assert _lines(html, source=QIITA) == ["前", "後"]


def test_zenn_leaves_the_dollar_signs_around_a_br_as_text() -> None:
    """Zenn has no formula in the text, so nothing joins the lines of a paragraph."""
    assert _lines(f"<p>{_MULTI_LINE_DISPLAY}</p>", source=ZENN) == [
        "前",
        "$$",
        "x = y",
        "$$",
        "後",
    ]


@pytest.mark.parametrize(
    "html",
    [
        pytest.param("<p>$$a</p><p>文章</p><p>b$$</p>", id="paragraphs"),
        pytest.param("<p>$$a<br></p><p>文章<br></p><p>b$$</p>", id="last-br-of-each"),
        pytest.param("<p>$$a</p><br><p>文章</p><br><p>b$$</p>", id="br-between"),
        pytest.param("<h2>$$a</h2><ul><li>文章</li></ul><p>b$$</p>", id="block-kinds"),
    ],
)
def test_a_display_formula_never_reaches_across_another_element(html: str) -> None:
    """Two `$$` far apart are not a formula, so the text between them stays."""
    lines = _lines(html, source=QIITA)

    assert "文章" in lines
    assert len(lines) == 3


def test_an_inline_formula_does_not_reach_across_a_br() -> None:
    """Only `$$…$$` may span lines; `$…$` closes in the line it opened."""
    assert _lines("<p>$a<br>b$</p>", source=QIITA) == ["$a", "b$"]


def test_the_words_around_a_br_stay_apart_when_a_formula_is_removed() -> None:
    """What is left on each side of the formula is its own line."""
    html = "<p>前<br>$$<br>x<br>$$<br>後<br>続き</p>"

    assert _lines(html, source=QIITA) == ["前", "後", "続き"]


# --- long inputs


@pytest.mark.parametrize(
    ("body", "lines"),
    [
        pytest.param("$a" * LONG, ["a"] * (LONG // 2), id="openings-without-closings"),
        pytest.param(
            "$a$1" * LONG,
            ["$a", *["a"] * (LONG - 2), "a$1"],
            id="closings-blocked-by-digits",
        ),
        pytest.param("$1" * LONG, ["$1" * LONG], id="closings-all-before-digits"),
        pytest.param(
            "$ a " * LONG, [("$ a " * LONG).strip()], id="spaces-after-the-openings"
        ),
        pytest.param("$$a$" * LONG, ["$a"] * (LONG // 2 - 1), id="display-openings"),
        pytest.param("$" * LONG, ["$" * LONG], id="only-dollar-signs"),
        pytest.param("http" * LONG, ["http" * LONG], id="schemes-that-never-complete"),
        pytest.param("http://" * LONG, [], id="urls-without-a-body"),
    ],
)
def test_a_long_line_is_read_in_linear_time(body: str, lines: list[str]) -> None:
    """Every input ends in a moment and leaves the right lines.

    The time is the real one, because a quadratic scan is slow in the CPU and no
    clock of the test could tell. The limit is far above what a linear scan takes
    (about 0.02 s) and far below what a quadratic one takes (minutes), so a slow
    machine does not fail it and a regression cannot pass it.
    """
    started = time.perf_counter()
    result = _lines(f"<p>{body}</p>", source=QIITA)
    elapsed = time.perf_counter() - started

    assert result == lines
    assert elapsed < TIME_LIMIT
