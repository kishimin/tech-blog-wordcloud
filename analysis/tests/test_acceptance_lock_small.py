"""The Acceptance Tests of the merge base stay as they are (ADR-0067, ADR-0073)."""

from tech_blog_wordcloud.ci.acceptance_lock import (
    UNLOCK_LABEL,
    Change,
    Verdict,
    has_unlock_label,
    judge,
    parse_name_status,
)


def test_the_unlock_label_is_atdd_unlock_approved() -> None:
    """The label that lets a human-approved rewrite through."""
    assert UNLOCK_LABEL == "atdd-unlock-approved"


def test_parse_reads_added_modified_and_deleted_files() -> None:
    """Each line of `git diff --name-status` becomes one change."""
    output = "A\tacceptance/new.py\nM\tacceptance/old.py\nD\tacceptance/gone.py\n"

    assert parse_name_status(output) == [
        Change(status="A", paths=("acceptance/new.py",)),
        Change(status="M", paths=("acceptance/old.py",)),
        Change(status="D", paths=("acceptance/gone.py",)),
    ]


def test_parse_reads_both_names_of_a_rename() -> None:
    """A rename carries a similarity score and the old and the new name."""
    output = "R100\tacceptance/old.py\tacceptance/new.py\n"

    assert parse_name_status(output) == [
        Change(status="R", paths=("acceptance/old.py", "acceptance/new.py")),
    ]


def test_parse_ignores_blank_lines() -> None:
    """Empty output means no change."""
    assert parse_name_status("") == []
    assert parse_name_status("\n\n") == []


def test_only_added_files_pass() -> None:
    """Adding files to acceptance/ never touches an existing Acceptance Test."""
    verdict = judge([Change(status="A", paths=("acceptance/new.py",))], approved=False)

    assert verdict.blocked == []
    assert verdict.approved == []


def test_a_modification_is_blocked_without_the_label() -> None:
    """Editing an existing file fails and names the file."""
    verdict = judge([Change(status="M", paths=("acceptance/old.py",))], approved=False)

    assert verdict.blocked == ["acceptance/old.py: modified"]
    assert verdict.approved == []


def test_a_modification_passes_with_the_label_and_is_listed() -> None:
    """With the label the edit passes, and the file is listed for the log."""
    verdict = judge([Change(status="M", paths=("acceptance/old.py",))], approved=True)

    assert verdict.blocked == []
    assert verdict.approved == ["acceptance/old.py"]


def test_a_deletion_is_blocked_even_with_the_label() -> None:
    """Deleting an Acceptance Test is never approved."""
    verdict = judge([Change(status="D", paths=("acceptance/gone.py",))], approved=True)

    assert verdict.blocked == ["acceptance/gone.py: deleted"]


def test_a_rename_is_blocked_even_with_the_label() -> None:
    """Renaming an Acceptance Test is never approved; the old name is reported."""
    change = Change(status="R", paths=("acceptance/old.py", "acceptance/new.py"))

    verdict = judge([change], approved=True)

    assert verdict.blocked == ["acceptance/old.py: renamed to acceptance/new.py"]
    assert verdict.approved == []


def test_a_type_change_is_blocked_even_with_the_label() -> None:
    """Replacing a file by a link or the reverse is not an edit of its content."""
    verdict = judge([Change(status="T", paths=("acceptance/x.py",))], approved=True)

    assert verdict.blocked == ["acceptance/x.py: changed its type"]


def test_an_unknown_status_is_blocked() -> None:
    """A status the check does not know is never let through."""
    verdict = judge([Change(status="U", paths=("acceptance/x.py",))], approved=True)

    assert verdict.blocked == ["acceptance/x.py: changed"]


def test_an_added_and_a_copied_file_do_not_count_as_edits_with_the_label() -> None:
    """Additions are not reported as approved edits."""
    changes = [
        Change(status="A", paths=("acceptance/new.py",)),
        Change(status="C", paths=("acceptance/a.py", "acceptance/b.py")),
    ]

    verdict = judge(changes, approved=True)

    assert verdict == Verdict(blocked=[], approved=[])


def test_a_copy_is_an_addition() -> None:
    """A copy leaves the original in place, so it only adds a file."""
    change = Change(status="C", paths=("acceptance/a.py", "acceptance/b.py"))

    verdict = judge([change], approved=False)

    assert verdict.blocked == []


def test_every_change_is_judged_on_its_own() -> None:
    """One blocked change does not hide an approved one, and the reverse."""
    changes = [
        Change(status="M", paths=("acceptance/edited.py",)),
        Change(status="D", paths=("acceptance/gone.py",)),
        Change(status="A", paths=("acceptance/new.py",)),
    ]

    verdict = judge(changes, approved=True)

    assert verdict.approved == ["acceptance/edited.py"]
    assert verdict.blocked == ["acceptance/gone.py: deleted"]


def test_the_label_is_found_in_a_comma_separated_list() -> None:
    """The workflow passes the pull request's labels joined with commas."""
    assert has_unlock_label("bug,atdd-unlock-approved,docs")
    assert has_unlock_label("atdd-unlock-approved")


def test_the_label_must_match_a_whole_name() -> None:
    """A label that merely contains the name does not unlock anything."""
    assert not has_unlock_label("")
    assert not has_unlock_label("not-atdd-unlock-approved,atdd-unlock-approved-ish")
