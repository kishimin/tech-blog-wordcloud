"""Line and branch coverage must each reach 80% (docs/design.md 7.2)."""

from tech_blog_wordcloud.ci.coverage_gate import check_totals


def _totals(
    covered_lines: int,
    num_statements: int,
    covered_branches: int,
    num_branches: int,
) -> dict[str, object]:
    return {
        "covered_lines": covered_lines,
        "num_statements": num_statements,
        "covered_branches": covered_branches,
        "num_branches": num_branches,
    }


def test_both_figures_at_the_threshold_pass() -> None:
    """Exactly 80% of lines and exactly 80% of branches is enough."""
    assert check_totals(_totals(80, 100, 8, 10)) == []


def test_line_coverage_below_the_threshold_fails_alone() -> None:
    """Line coverage just under 80% fails even when branches are all covered."""
    failures = check_totals(_totals(79, 100, 10, 10))

    assert failures == ["line coverage 79.0% is below 80%"]


def test_branch_coverage_below_the_threshold_fails_alone() -> None:
    """Branch coverage just under 80% fails even when every line is covered."""
    failures = check_totals(_totals(100, 100, 79, 100))

    assert failures == ["branch coverage 79.0% is below 80%"]


def test_both_figures_below_the_threshold_report_both() -> None:
    """Each figure under the threshold is reported on its own."""
    failures = check_totals(_totals(10, 100, 1, 10))

    assert failures == [
        "line coverage 10.0% is below 80%",
        "branch coverage 10.0% is below 80%",
    ]


def test_a_combined_figure_above_the_threshold_does_not_hide_a_low_branch_figure() -> (
    None
):
    """The two figures are not averaged: 100% of lines cannot offset the branches."""
    assert check_totals(_totals(1000, 1000, 5, 10)) == [
        "branch coverage 50.0% is below 80%"
    ]


def test_no_statements_count_as_fully_covered() -> None:
    """A package without statements has nothing left uncovered."""
    assert check_totals(_totals(0, 0, 0, 0)) == []


def test_no_branches_count_as_fully_covered() -> None:
    """Straight-line code has no branch to leave untaken."""
    assert check_totals(_totals(90, 100, 0, 0)) == []
