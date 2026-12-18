"""Let Bun's warm cache serve an install whose registry is the closed loopback port.

The acceptance test reproduces the jobs with every package registry pointed at
`http://127.0.0.1:9`, so that nothing is downloaded. Bun names its cache folders
after the registry host (`vitest@5.1.2@@@1` for the default registry, and
`vitest@5.1.2@@127.0.0.1@@@1` for that one), so a cache warmed from the default
registry is not found and the install waits for a registry that never answers.
Aliasing each folder under the loopback name makes the same cache serve both.
"""

import argparse
import os
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path

from tech_blog_wordcloud.ci.command_line import arguments

DEFAULT_SUFFIX = "@@@1"
CLOSED_REGISTRY_SUFFIX = "@@127.0.0.1@@@1"


def alias_closed_registry(cache: Path) -> int:
    """Alias every package folder of `cache`; return how many aliases were made."""
    if not cache.is_dir():
        message = f"the Bun cache {cache} does not exist"
        raise FileNotFoundError(message)
    scopes = [cache, *cache.glob("@*")]
    packages = [
        package
        for scope in scopes
        for package in scope.glob(f"*{DEFAULT_SUFFIX}")
        if package.is_dir() and not package.name.endswith(CLOSED_REGISTRY_SUFFIX)
    ]
    if not packages:
        message = f"the Bun cache {cache} has no package folder to alias"
        raise FileNotFoundError(message)
    created = 0
    for package in packages:
        alias = package.with_name(
            package.name.removesuffix(DEFAULT_SUFFIX) + CLOSED_REGISTRY_SUFFIX
        )
        if not alias.exists():
            alias.symlink_to(package, target_is_directory=True)
            created += 1
    return created


def main(
    argv: Sequence[str] | None = None, *, environ: Mapping[str, str] | None = None
) -> int:
    """Alias the cache named by `--cache`, `BUN_INSTALL_CACHE_DIR` or the default."""
    environment = os.environ if environ is None else environ
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--cache",
        default=environment.get(
            "BUN_INSTALL_CACHE_DIR", str(Path.home() / ".bun" / "install" / "cache")
        ),
    )
    options = parser.parse_args(arguments(argv))
    cache = Path(options.cache)
    sys.stdout.write(f"Aliased {alias_closed_registry(cache)} packages in {cache}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
