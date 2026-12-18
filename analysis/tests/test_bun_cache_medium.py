"""Bun's cache can serve an install whose registry is the closed loopback port."""

from pathlib import Path

import pytest

from tech_blog_wordcloud.ci import bun_cache


@pytest.fixture
def cache(tmp_path: Path) -> Path:
    """Create a Bun cache holding one plain and one scoped package."""
    probe = tmp_path / "probe-target"
    probe.mkdir()
    try:
        (tmp_path / "probe-link").symlink_to(probe, target_is_directory=True)
    except OSError:
        pytest.skip("this machine does not allow symbolic links")
    directory = tmp_path / "cache"
    for name in ("vitest@5.1.2@@@1", "@scope/pkg@1.0.0@@@1"):
        package = directory / name
        package.mkdir(parents=True)
        (package / "package.json").write_text("{}", encoding="utf-8")
    (directory / "abcdef.npm").write_text("manifest", encoding="utf-8")
    return directory


def test_a_package_gets_an_alias_under_the_closed_registry(cache: Path) -> None:
    """The alias is the folder name Bun looks up for the loopback registry."""
    bun_cache.alias_closed_registry(cache)

    alias = cache / "vitest@5.1.2@@127.0.0.1@@@1"
    assert (alias / "package.json").read_text(encoding="utf-8") == "{}"


def test_a_scoped_package_gets_an_alias_in_its_scope_folder(cache: Path) -> None:
    """Scoped packages live in a folder named after the scope."""
    bun_cache.alias_closed_registry(cache)

    alias = cache / "@scope" / "pkg@1.0.0@@127.0.0.1@@@1"
    assert (alias / "package.json").is_file()


def test_the_number_of_new_aliases_is_returned(cache: Path) -> None:
    """Every package folder gets exactly one alias."""
    assert bun_cache.alias_closed_registry(cache) == 2


def test_aliasing_twice_creates_nothing_the_second_time(cache: Path) -> None:
    """Running the command again changes nothing."""
    bun_cache.alias_closed_registry(cache)

    assert bun_cache.alias_closed_registry(cache) == 0


def test_manifest_files_and_aliases_are_not_aliased(cache: Path) -> None:
    """Only package folders of the default registry are aliased."""
    bun_cache.alias_closed_registry(cache)

    names = {path.name for path in cache.iterdir()}
    assert "abcdef.npm" in names
    assert not any("@@127.0.0.1@@127.0.0.1" in name for name in names)
    assert "abcdef@@127.0.0.1@@@1" not in names


def test_a_missing_cache_is_an_error_naming_it(tmp_path: Path) -> None:
    """Without a cache there is nothing to alias, and the caller is told so."""
    with pytest.raises(FileNotFoundError, match="no-such-cache"):
        bun_cache.alias_closed_registry(tmp_path / "no-such-cache")


def test_a_cache_without_package_folders_is_an_error(tmp_path: Path) -> None:
    """A changed folder naming scheme would otherwise alias nothing and pass."""
    (tmp_path / "abcdef.npm").write_text("manifest", encoding="utf-8")

    with pytest.raises(FileNotFoundError, match="no package"):
        bun_cache.alias_closed_registry(tmp_path)


def test_main_aliases_the_cache_named_by_the_option(
    cache: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The command reports how many aliases it made."""
    code = bun_cache.main(["--cache", str(cache)], environ={})

    assert code == 0
    assert capsys.readouterr().out == f"Aliased 2 packages in {cache}\n"


def test_main_reads_the_cache_location_from_the_environment(cache: Path) -> None:
    """BUN_INSTALL_CACHE_DIR names the cache when no option is given."""
    code = bun_cache.main([], environ={"BUN_INSTALL_CACHE_DIR": str(cache)})

    assert code == 0
    assert (cache / "vitest@5.1.2@@127.0.0.1@@@1").exists()


def test_main_defaults_to_the_cache_in_the_home_directory(
    tmp_path: Path, cache: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Without option and variable the cache is `~/.bun/install/cache`."""
    home = tmp_path / "home"
    (home / ".bun" / "install").mkdir(parents=True)
    cache.replace(home / ".bun" / "install" / "cache")
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))

    code = bun_cache.main([], environ={})

    assert code == 0
    assert (
        home / ".bun" / "install" / "cache" / "vitest@5.1.2@@127.0.0.1@@@1"
    ).exists()
