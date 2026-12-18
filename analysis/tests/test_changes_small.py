"""Turn the files a pull request changed into the scope of a mutation run."""

from tech_blog_wordcloud.ci.changes import mutmut_patterns, stryker_targets


def test_a_module_becomes_a_mutmut_pattern_of_its_mutants() -> None:
    """The mutants of a module are named after the module."""
    paths = ["analysis/src/tech_blog_wordcloud/ci/suppression.py"]

    assert mutmut_patterns(paths) == ["tech_blog_wordcloud.ci.suppression.*"]


def test_a_package_init_becomes_a_pattern_of_the_package() -> None:
    """`__init__.py` is the package itself."""
    paths = ["analysis/src/tech_blog_wordcloud/ci/__init__.py"]

    assert mutmut_patterns(paths) == ["tech_blog_wordcloud.ci.*"]


def test_the_source_root_init_names_no_module() -> None:
    """An `__init__.py` directly in `src` is not a module of any package."""
    assert mutmut_patterns(["analysis/src/__init__.py"]) == []


def test_files_outside_the_package_source_are_not_mutated() -> None:
    """Tests, other languages and other directories are out of the scope."""
    paths = [
        "analysis/tests/test_suppression_small.py",
        "analysis/pyproject.toml",
        "analysis/src/tech_blog_wordcloud/notes.md",
        "web/app/src/word-color.ts",
        "README.md",
    ]

    assert mutmut_patterns(paths) == []


def test_mutmut_patterns_keep_the_order_of_the_paths() -> None:
    """Patterns come out in the order the files were given."""
    paths = [
        "analysis/src/tech_blog_wordcloud/b.py",
        "analysis/src/tech_blog_wordcloud/a.py",
    ]

    assert mutmut_patterns(paths) == [
        "tech_blog_wordcloud.b.*",
        "tech_blog_wordcloud.a.*",
    ]


def test_web_sources_become_globs_relative_to_the_web_directory() -> None:
    """Stryker runs inside web/, so the paths lose their `web/` prefix."""
    paths = ["web/app/src/word-color.ts", "web/app/src/word-swatch.tsx"]

    assert stryker_targets(paths) == [
        "app/src/word-color.ts",
        "app/src/word-swatch.tsx",
    ]


def test_web_files_that_are_not_package_sources_are_not_mutated() -> None:
    """Tests, configuration and other languages are out of the scope."""
    paths = [
        "web/app/tests/word-color.small.test.ts",
        "web/app/src/styles.css",
        "web/vitest.config.ts",
        "web/package.json",
        "analysis/src/tech_blog_wordcloud/a.py",
    ]

    assert stryker_targets(paths) == []


def test_nested_web_sources_are_in_the_scope() -> None:
    """Any depth below `src` counts."""
    paths = ["web/worker/src/api/handlers/words.ts"]

    assert stryker_targets(paths) == ["worker/src/api/handlers/words.ts"]
