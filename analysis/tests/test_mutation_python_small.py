"""The Python mutation run of a pull request covers only the changed modules."""

from collections.abc import Sequence

from tech_blog_wordcloud.ci.mutation_python import (
    NOTHING_MATCHES,
    Completed,
    gate_changed_modules,
)

PATTERNS = ["tech_blog_wordcloud.a.*", "tech_blog_wordcloud.b.*"]


class _Recorder:
    """A command runner that answers from a script and remembers the calls."""

    def __init__(self, *answers: Completed) -> None:
        self.calls: list[tuple[str, ...]] = []
        self._answers = list(answers)

    def __call__(self, args: Sequence[str]) -> Completed:
        self.calls.append(tuple(args))
        return self._answers.pop(0)


def _stats(**counts: int) -> dict[str, int]:
    return {"killed": 0, "timeout": 0, "survived": 0, "no_tests": 0, **counts}


def test_nothing_changed_means_nothing_is_run() -> None:
    """Without changed modules no command runs and the gate passes."""
    runner = _Recorder()
    messages: list[str] = []

    code = gate_changed_modules([], runner, _stats, messages.append)

    assert code == 0
    assert runner.calls == []
    assert messages == ["No analysis/src module changed; nothing to mutate."]


def test_mutmut_is_run_on_the_patterns_of_the_changed_modules() -> None:
    """The patterns are handed to `mutmut run` as they are."""
    runner = _Recorder(Completed(0, ""), Completed(0, ""))

    gate_changed_modules(PATTERNS, runner, lambda: _stats(killed=1), lambda _: None)

    assert runner.calls[0][-3:] == ("run", *PATTERNS)
    assert runner.calls[0][1:3] == ("-m", "mutmut")


def test_the_statistics_are_exported_after_the_run() -> None:
    """The score is read from the exported statistics."""
    runner = _Recorder(Completed(0, ""), Completed(0, ""))

    gate_changed_modules(PATTERNS, runner, lambda: _stats(killed=1), lambda _: None)

    assert runner.calls[1][1:] == ("-m", "mutmut", "export-cicd-stats")


def test_a_score_of_80_percent_passes() -> None:
    """The gate is at least 80%."""
    runner = _Recorder(Completed(0, ""), Completed(0, ""))
    messages: list[str] = []

    code = gate_changed_modules(
        PATTERNS, runner, lambda: _stats(killed=4, survived=1), messages.append
    )

    assert code == 0
    assert messages == [
        "Python mutation score of the changed modules: 80.0% (gate: 80%)"
    ]


def test_a_score_below_80_percent_fails() -> None:
    """Survivors beyond 20% fail the gate."""
    runner = _Recorder(Completed(0, ""), Completed(0, ""))

    code = gate_changed_modules(
        PATTERNS, runner, lambda: _stats(killed=3, survived=1), lambda _: None
    )

    assert code == 1


def test_modules_without_mutants_pass() -> None:
    """Mutmut refuses a filter that matches nothing; that is not a failure."""
    runner = _Recorder(Completed(1, f"AssertionError: {NOTHING_MATCHES}\n"))
    messages: list[str] = []

    code = gate_changed_modules(PATTERNS, runner, _stats, messages.append)

    assert code == 0
    assert len(runner.calls) == 1
    assert messages == ["The changed modules have no mutants."]


def test_a_failing_mutmut_run_fails_with_its_output() -> None:
    """Any other failure of mutmut is the job's failure, with mutmut's words."""
    runner = _Recorder(Completed(2, "boom\n"))
    messages: list[str] = []

    code = gate_changed_modules(PATTERNS, runner, _stats, messages.append)

    assert code == 2
    assert messages == ["boom\n"]


def test_a_failing_export_fails_the_gate() -> None:
    """Without statistics there is no score, so the gate cannot pass."""
    runner = _Recorder(Completed(0, ""), Completed(3, "no data\n"))
    messages: list[str] = []

    code = gate_changed_modules(PATTERNS, runner, _stats, messages.append)

    assert code == 3
    assert messages == ["no data\n"]
