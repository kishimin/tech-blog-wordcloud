"""Take the sentences out of an article's HTML (docs/design.md 4.2)."""

from tech_blog_wordcloud.articles import Article


def extract_text(article: Article) -> str:
    """Return the title and the sentences of the body, one element per line."""
    raise NotImplementedError
