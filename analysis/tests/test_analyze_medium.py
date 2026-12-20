"""The analysis from the settings to the registration (docs/design.md 4.6)."""

# The words are counted by Sudachi with its own dictionary. The owner's dictionary is
# built by test_word_counting_medium.py, which keeps the time of this file short.

import logging
from datetime import UTC, datetime, tzinfo
from types import SimpleNamespace

import pytest

from tech_blog_wordcloud.analyze import analyze
from tests.fake_site import (
    ENVIRON,
    PERMISSION,
    WORKER,
    Site,
    answer_with,
    articles_of,
    raise_error,
    settings,
    units_of,
)
from tests.fast_forward_clock import run_fast_forward

RUN_ID = 12
SUCCESS = 0
FAILURE = 1
TITLE = "空の庭"
BODY = "<p>猫が眺める。</p>"
NOW = datetime(2026, 12, 19, 21, 30, 5, tzinfo=UTC)


def _run(site: Site) -> int:
    return run_fast_forward(analyze(RUN_ID, WORKER, environ=ENVIRON, transport=site))


def _now(zone: tzinfo) -> datetime:
    return NOW.astimezone(zone)


def _messages(caplog: pytest.LogCaptureFixture) -> list[str]:
    return [record.getMessage() for record in caplog.records]


def _words_of_all(site: Site) -> object:
    (body,) = site.registered
    (found,) = [unit for unit in units_of(body) if unit["type"] == "all"]
    return found["words"]


# --- what is asked for, and what is registered


def test_the_articles_of_both_media_are_registered_with_the_run_and_the_time(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The run is the one given, the time is that of the registration."""
    site = Site(qiita={TITLE: BODY}, zenn={"朝の庭": "<p>庭を走る。</p>"})
    monkeypatch.setattr(
        "tech_blog_wordcloud.analyze.datetime", SimpleNamespace(now=_now)
    )

    assert _run(site) == SUCCESS

    (body,) = site.registered
    assert body["analyzedAt"] == "2026-12-19T21:30:05Z"
    assert body["runId"] == RUN_ID
    assert body["failedSources"] == []
    assert [article["title"] for article in articles_of(body)] == [TITLE, "朝の庭"]
    assert site.names() == [
        "issuer",
        "config",
        "qiita",
        "zenn-list",
        "zenn-article",
        "issuer",
        "results",
    ]


def test_the_settings_decide_which_words_are_counted() -> None:
    """The parts of speech and the excluded words are the ones of the settings."""
    site = Site(
        config=settings(included_pos=("名詞",), excluded_words=("庭",)),
        qiita={TITLE: "<p>猫が走った。</p>"},
        zenn={},
    )

    assert _run(site) == SUCCESS

    assert _words_of_all(site) == [["猫", 1], ["空", 1]]


# --- the accounts


def test_without_any_account_nothing_is_fetched_or_registered_and_it_succeeds(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """The last results stay, and the run counts as a success."""
    caplog.set_level(logging.INFO)
    site = Site(config=settings(qiita="", zenn=""), qiita={TITLE: BODY})

    assert _run(site) == SUCCESS

    assert _messages(caplog) == ["no account is set, so there is nothing to analyze"]

    assert site.names() == ["issuer", "config"]
    assert site.registered == []


def test_a_medium_without_an_account_is_not_a_failed_one() -> None:
    """Only the other medium is asked, and nothing is listed as failed."""
    site = Site(config=settings(zenn=""), qiita={TITLE: BODY}, zenn={"朝の庭": BODY})

    assert _run(site) == SUCCESS

    (body,) = site.registered
    assert body["failedSources"] == []
    assert "zenn-list" not in site.names()


def test_a_medium_that_failed_is_listed_and_the_other_one_is_registered() -> None:
    """The units are made of the articles that could be fetched."""
    site = Site(
        qiita={TITLE: BODY},
        zenn={"朝の庭": BODY},
        replies={"zenn-list": answer_with(503)},
    )

    assert _run(site) == SUCCESS

    (body,) = site.registered
    assert body["failedSources"] == ["zenn"]
    assert [article["source"] for article in articles_of(body)] == ["qiita"]


def test_a_failed_medium_beside_one_without_articles_registers_no_unit() -> None:
    """The units are made of what could be fetched, which here is nothing."""
    site = Site(zenn={"朝の庭": BODY}, replies={"zenn-list": answer_with(503)})

    assert _run(site) == SUCCESS

    (body,) = site.registered
    assert body["failedSources"] == ["zenn"]
    assert (body["articles"], body["units"]) == ([], [])


@pytest.mark.parametrize(
    ("settings_answer", "asked"),
    [
        pytest.param(settings(), "qiita, zenn", id="both"),
        pytest.param(settings(zenn=""), "qiita", id="only-qiita"),
        pytest.param(settings(qiita=""), "zenn", id="only-zenn"),
    ],
)
def test_when_every_medium_that_was_asked_fails_nothing_is_registered(
    settings_answer: dict[str, object], asked: str, caplog: pytest.LogCaptureFixture
) -> None:
    """The analysis fails, so that the last results stay."""
    site = Site(
        config=settings_answer,
        qiita={TITLE: BODY},
        replies={"qiita": answer_with(503), "zenn-list": answer_with(503)},
    )

    assert _run(site) == FAILURE

    assert site.registered == []
    assert "results" not in site.names()
    assert _messages(caplog)[-1] == f"every medium failed: {asked}"


def test_a_medium_with_no_article_is_not_a_failure() -> None:
    """The results are registered, empty, to replace the last ones."""
    site = Site(config=settings(zenn=""))

    assert _run(site) == SUCCESS

    (body,) = site.registered
    assert (body["articles"], body["units"]) == ([], [])


# --- the failures that the design expects


def test_settings_that_cannot_be_had_fail_the_analysis_after_one_request(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """The reason and the address are written down, and the body is not."""
    site = Site(qiita={TITLE: BODY}, replies={"config": answer_with(500)})

    assert _run(site) == FAILURE

    assert site.names() == ["issuer", "config"]
    failure = f"GET {WORKER}/api/internal/analysis-config: unexpected status 500"
    assert _messages(caplog) == [f"the analysis failed: {failure}"]


def test_results_that_are_not_accepted_fail_the_analysis_after_one_attempt(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Nothing is retried."""
    site = Site(qiita={TITLE: BODY}, replies={"results": answer_with(409)})

    assert _run(site) == FAILURE

    assert site.names().count("results") == 1
    assert _messages(caplog) == [
        f"the analysis failed: PUT {WORKER}/api/internal/results: unexpected status 409"
    ]


def test_a_user_dictionary_that_cannot_be_built_fails_the_analysis(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """The owner's words are data, so refusing them is not a bug of the program."""
    broken = {"surface": "", "reading": "ヨミ", "normalizedForm": "語", "pos": "proper"}
    site = Site(config=settings(user_dictionary=(broken,)), qiita={TITLE: BODY})

    assert _run(site) == FAILURE

    assert site.registered == []
    assert _messages(caplog) == [
        "the analysis failed: the user dictionary could not be built (exit code 1)"
    ]


def test_every_failure_that_the_design_expects_is_logged_as_a_warning(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """The log of the job is where a failed analysis is looked for."""
    site = Site(replies={"config": answer_with(500)})

    _run(site)

    assert [record.levelno for record in caplog.records] == [logging.WARNING]


# --- the failures that it does not expect


def test_an_error_of_the_program_is_not_turned_into_a_failure_of_the_analysis() -> None:
    """A bug has to be seen, not counted as one more failed run."""
    site = Site(replies={"config": raise_error(ValueError("a bug"))})

    with pytest.raises(ValueError, match="a bug"):
        _run(site)


def test_an_error_of_the_program_while_fetching_reaches_the_caller() -> None:
    """The media are fetched side by side, so it comes in a group."""
    site = Site(qiita={TITLE: BODY}, replies={"qiita": raise_error(KeyError("bug"))})

    with pytest.raises(ExceptionGroup) as raised:
        _run(site)

    assert raised.group_contains(KeyError)


# --- what is written


def test_only_counts_and_reasons_are_logged_never_a_word_or_a_token(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """The articles are public, but their text is not for the log of a job."""
    caplog.set_level(logging.INFO)
    site = Site(qiita={TITLE: BODY})

    assert _run(site) == SUCCESS

    assert _messages(caplog) == ["registered 1 articles in 4 units"]
    for secret in (TITLE, "猫", "眺める", PERMISSION, "identity-1", "identity-2"):
        assert secret not in caplog.text


def test_the_log_of_the_http_client_is_silent_because_it_writes_every_address(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """The address of the issuer may hold a secret of the job."""
    caplog.set_level(logging.INFO)
    for name in ("httpx", "httpcore"):
        logging.getLogger(name).setLevel(logging.NOTSET)
    site = Site(config=settings(qiita="", zenn=""))

    assert _run(site) == SUCCESS

    assert [r.name for r in caplog.records if r.name.startswith("http")] == []
    assert logging.getLogger("httpx").level == logging.WARNING
    assert logging.getLogger("httpcore").level == logging.WARNING
