"""The weekly run reports both scores and opens an Issue below 80%."""

from tech_blog_wordcloud.ci.mutation_weekly import (
    issue_body,
    low_languages,
    summary_lines,
)


def test_the_summary_has_one_line_per_language_with_its_score() -> None:
    """Each language gets a line that states its score in percent."""
    lines = summary_lines({"Python": 85.0, "TypeScript": 92.5})

    assert "- Python: 85.0%" in lines
    assert "- TypeScript: 92.5%" in lines


def test_the_summary_states_the_gate() -> None:
    """The reader sees which score counts as low."""
    lines = summary_lines({"Python": 85.0, "TypeScript": 92.5})

    assert any("80%" in line for line in lines)


def test_a_language_below_80_percent_is_low() -> None:
    """Only scores under 80% are low; 80% itself is enough."""
    scores = {"Python": 79.9, "TypeScript": 80.0}

    assert low_languages(scores) == ["Python"]


def test_both_languages_can_be_low() -> None:
    """The languages come out in the order of the scores."""
    scores = {"Python": 10.0, "TypeScript": 20.0}

    assert low_languages(scores) == ["Python", "TypeScript"]


def test_no_language_is_low_when_every_score_reaches_80_percent() -> None:
    """Nothing to report for healthy scores."""
    assert low_languages({"Python": 100.0, "TypeScript": 80.0}) == []


def test_the_issue_body_names_the_low_languages_and_every_score() -> None:
    """The Issue says which score fell and shows both figures."""
    body = issue_body({"Python": 70.0, "TypeScript": 90.0})

    assert "Python" in body
    assert "70.0%" in body
    assert "90.0%" in body
