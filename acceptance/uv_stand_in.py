"""What the job finds as `uv`, and as the Python of the environment uv makes."""

# This file is run as a program and imports the standard library only.
#
# Nothing is installed: the environment is the one the test itself runs in. Every call
# is first reported to the server of the test, which answers with an exit code to end
# with, or tells it to go on. It does not answer at all to a program that is to hang.
#
# As with uv, `uv run` inside a project installs the dependencies unless told not to,
# and outside of one, or with `--no-project`, it installs nothing. The environment is
# a directory `.venv` in the project whose Python is this file again, so the job may
# also call `.venv/bin/python` or activate it.

# pyright: strict

from __future__ import annotations

import json
import os
import shutil
import socket
import subprocess
import sys
from pathlib import Path
from urllib.parse import urlsplit

AS_PYTHON = "--as-python"
REPORT_PATH = "/stand-in"
INSTALLS = "installs"
RUNS = "runs"
OTHER = "other"
# Set by the test: its server, the Python without packages and the one with those of
# the project, and the import path that makes the program under test talk to that
# server.
ORIGIN = "ACCEPTANCE_ORIGIN"
SYSTEM_PYTHON = "ACCEPTANCE_SYSTEM_PYTHON"
PROJECT_PYTHON = "ACCEPTANCE_PROJECT_PYTHON"
IMPORT_PATH = "ACCEPTANCE_IMPORT_PATH"

NOT_ANSWERED = 1
PYTHONS = {"python", "python3", "python.exe"}
# The options of `uv` and `uv run` that take the next word as their value.
VALUED = {
    "--allow-insecure-host",
    "--cache-dir",
    "--color",
    "--config-file",
    "--directory",
    "--env-file",
    "--extra",
    "--group",
    "--index",
    "--index-url",
    "--link-mode",
    "--no-extra",
    "--no-group",
    "--only-group",
    "--package",
    "--project",
    "--python",
    "--python-preference",
    "--with",
    "--with-editable",
    "--with-requirements",
    "-p",
}


def _report(kind: str, arguments: list[str]) -> int | None:
    """Tell the test about a call; return the exit code to end with, if any."""
    # A socket of its own: http.client alone takes most of a second to import on
    # Windows, and this runs for every call.
    address = urlsplit(os.environ[ORIGIN])
    body = json.dumps({"kind": kind, "arguments": arguments}).encode()
    head = f"POST {REPORT_PATH} HTTP/1.0\r\nContent-Length: {len(body)}\r\n\r\n"
    try:
        with socket.create_connection((address.hostname, address.port)) as server:
            server.sendall(head.encode() + body)
            answer = b"".join(iter(lambda: server.recv(65536), b""))
        code: int | None = json.loads(answer.partition(b"\r\n\r\n")[2])["exit"]
    except (OSError, ValueError, KeyError):
        return NOT_ANSWERED
    return code


def _take_options(words: list[str]) -> tuple[dict[str, str], list[str]]:
    """Split the options at the start of the words from the rest."""
    options: dict[str, str] = {}
    rest = list(words)
    while rest and rest[0].startswith("-") and rest[0] not in {"-m", "--module"}:
        name, equals, value = rest.pop(0).partition("=")
        if name == "--":
            break
        if name in VALUED and not equals:
            value = rest.pop(0)
        options[name] = value
    return options, rest


def _project(options: dict[str, str]) -> Path | None:
    """Find the project the way uv does, from the directory upwards."""
    start = Path(options.get("--project") or os.environ.get("UV_PROJECT") or ".")
    start = start.resolve()
    for directory in (start, *start.parents):
        if (directory / "pyproject.toml").is_file():
            return directory
    return None


def _enter(options: dict[str, str]) -> None:
    if "--directory" in options:
        os.chdir(options["--directory"])


def _make_environment(project: Path) -> None:
    programs = project / ".venv" / "bin"
    programs.mkdir(parents=True, exist_ok=True)
    this = f'"{Path(sys.executable).as_posix()}" -I -S "{Path(__file__).as_posix()}"'
    for name in ("python", "python3"):
        program = programs / name
        program.write_text(
            f'#!/bin/sh\nexec {this} {AS_PYTHON} "$@"\n', encoding="utf-8", newline="\n"
        )
        program.chmod(0o755)
    (programs / "activate").write_text(
        'PATH="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd):$PATH"\nexport PATH\n',
        encoding="utf-8",
        newline="\n",
    )


def _run(command: list[str], *, installed: bool) -> int:
    """Run a program, inside the environment if it has been made."""
    code = _report(RUNS, command)
    if code is not None:
        return code
    env = dict(os.environ)
    program, *arguments = command
    if program in PYTHONS:
        program = os.environ[PROJECT_PYTHON if installed else SYSTEM_PYTHON]
        if installed:
            env["PYTHONPATH"] = os.environ[IMPORT_PATH]
    else:
        program = shutil.which(program) or program
    return subprocess.run([program, *arguments], env=env, check=False).returncode  # noqa: S603 -- the workflow's own command


def _uv_run(options: dict[str, str], words: list[str]) -> int:
    more, command = _take_options(words)
    _enter(more)
    options = {**options, **more}
    project = None if "--no-project" in options else _project(options)
    installed = project is not None and (project / ".venv").is_dir()
    told_not_to = "--no-sync" in options or bool(os.environ.get("UV_NO_SYNC"))
    adds_packages = any(name.startswith("--with") for name in options)
    if adds_packages or (project is not None and not installed and not told_not_to):
        code = _report(INSTALLS, ["run", *words])
        if code is not None and code != 0:
            return code
        if project is not None:
            _make_environment(project)
        installed = True
    if command and command[0] in {"-m", "--module"}:
        command = ["python", "-m", *command[1:]]
    elif command and command[0].endswith(".py"):
        command = ["python", *command]
    return _run(command, installed=installed)


def main(words: list[str]) -> int:
    """Behave as uv would for these arguments, and return the exit code."""
    if words[:1] == [AS_PYTHON]:
        return _run(["python", *words[1:]], installed=True)
    options, rest = _take_options(words)
    _enter(options)
    command, *arguments = rest or [""]
    if command == "run":
        return _uv_run(options, arguments)
    if command == "sync":
        more, _ = _take_options(arguments)
        _enter(more)
        project = _project({**options, **more})
        code = _report(INSTALLS, [command, *arguments])
        if not code and project is not None:
            _make_environment(project)
        return code or 0
    kind = INSTALLS if command in {"pip", "tool", "add"} else OTHER
    return _report(kind, words) or 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
