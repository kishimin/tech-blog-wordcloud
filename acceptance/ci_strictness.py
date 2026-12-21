"""Judge how strict the pull request CI of a repository tree is."""

# Every judgement takes the root of a tree, so the acceptance test can apply the
# same one to this repository (which must satisfy it) and to a weakened copy
# (which must not). They read what the CI really uses: starting from the `run:`
# scripts of `ci-pull-request.yml`, package scripts are followed to the command
# they start, and Vitest itself resolves its options, so a threshold counts
# wherever it is written, on the command line or in the configuration file.
#
# What this relies on
# -------------------
# - Shell scripts are read for the forms a workflow normally uses (lists, `cd`,
#   `if`, comments, redirects), not in full: a subshell does not restore the
#   directory, and variables in a path or a program name are not expanded. A tool
#   that is not found is reported as not run, so an unknown form fails loudly.
# - Bun runs the package scripts; other script runners are not followed.
# - Vitest prints "Coverage for <figure> (<n>%) does not meet", and exports
#   `parseCLI` and `resolveConfig` from `vitest/node`.
# - To weaken a setting, a test has to find it as text: a numeric threshold, the
#   `include: [...]` inside `coverage: {`, and `strictTypeChecked`. When the text
#   is not there, replace_in_files says so instead of passing.

# pyright: strict

from __future__ import annotations

import json
import re
import shlex
import shutil
from contextlib import contextmanager, suppress
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import TYPE_CHECKING, cast

from acceptance.local_actions import load_yaml, mapping, sequence

if TYPE_CHECKING:
    from collections.abc import Generator, Sequence

    from acceptance.sandbox_repository import Sandbox

CI_WORKFLOW = Path(".github") / "workflows" / "ci-pull-request.yml"
MINIMUM_PERCENT = 80
COVERAGE_METRICS = ("lines", "branches", "functions", "statements")
REQUIRED_TYPES = ("opened", "synchronize", "reopened", "labeled", "unlabeled")
# What GitHub uses when `pull_request` has no `types`.
DEFAULT_TYPES = ("opened", "synchronize", "reopened")


def copy_ci_files(source: Path, target: Path) -> Path:
    """Copy the workflows and README, so that a test can weaken them."""
    shutil.copytree(source / ".github", target / ".github")
    shutil.copy2(source / "README.md", target / "README.md")
    return target


# --- scripts of the workflow


@dataclass
class _Script:
    """A shell script and the directory it starts in."""

    directory: Path
    text: str


def _scripts(root: Path) -> dict[str, list[_Script]]:
    """Return the scripts of every job, following the repository's own actions."""
    workflow = load_yaml(root / CI_WORKFLOW)
    result: dict[str, list[_Script]] = {}
    for job_id, raw_job in mapping(workflow.get("jobs")).items():
        job = mapping(raw_job)
        directory = _default_directory(job) or _default_directory(workflow)
        scripts = _step_scripts(root, job, directory)
        for step in sequence(job.get("steps")):
            uses = str(mapping(step).get("uses", ""))
            for name in ("action.yml", "action.yaml") if uses.startswith("./") else ():
                if (root / uses / name).is_file():
                    action = mapping(load_yaml(root / uses / name).get("runs"))
                    # The workflow's defaults do not reach into an action.
                    scripts += _step_scripts(root, action, None)
        result[job_id] = scripts
    return result


def _default_directory(settings: dict[str, object]) -> object:
    run = mapping(mapping(settings.get("defaults")).get("run"))
    return run.get("working-directory")


def _step_scripts(
    root: Path, job: dict[str, object], default_directory: object
) -> list[_Script]:
    steps = [mapping(step) for step in sequence(job.get("steps"))]
    return [
        _Script(
            root / str(step.get("working-directory") or default_directory or "."),
            str(step["run"]).replace("\\\n", " "),
        )
        for step in steps
        if "run" in step
    ]


# --- shell commands

# Unquoted text that is not part of a word: comments and redirects. Quoted and
# escaped text is matched first, so that it is left alone.
_SHELL_SYNTAX = re.compile(
    r"""
      (?P<literal> \\. | '[^']*' | "(?:\\.|[^"\\])*" )
    | (?P<comment> (?<![^\s;&|()]) \#[^\n]* )
    | (?P<duplicate> (?:(?<!\S)\d+)? [<>]&[\d-]+ )
    | (?P<redirect> (?:(?<!\S)\d+)? (?: &?>>? | <{1,3} ) )
    """,
    re.VERBOSE | re.DOTALL,
)
_SEPARATORS = "&|;()\n"
# Words after which the shell still expects a command.
_SHELL_WORDS = frozenset(
    {"{", "!", "if", "then", "elif", "else", "do", "while", "until"}
)
_ASSIGNMENT = re.compile(r"[A-Za-z_]\w*=")


def _plain_shell(match: re.Match[str]) -> str:
    """Drop a comment, and reduce a redirect to a lone `>` before its target."""
    if match["literal"] is not None:
        return match["literal"]
    return " > " if match["redirect"] is not None else " "


def _tokens(script: str) -> list[str]:
    lexer = shlex.shlex(script, posix=True, punctuation_chars=_SEPARATORS)
    lexer.whitespace = " \t\r"
    lexer.whitespace_split = True
    lexer.commenters = ""
    return list(lexer)


def _simple_commands(script: str) -> list[list[str]]:
    """Split a shell script into its simple commands, without their redirects."""
    plain = _SHELL_SYNTAX.sub(_plain_shell, script)
    try:
        words = _tokens(plain)
    except ValueError:
        # Something in it cannot be read, such as an apostrophe in a here-document.
        # The lines that can be read still count; the others are treated as absent.
        words = list[str]()
        for line in plain.splitlines():
            with suppress(ValueError):
                words += [*_tokens(line), "\n"]
    commands: list[list[str]] = [[]]
    is_redirect_target = False
    for word in words:
        if word and set(word) <= set(_SEPARATORS):
            commands.append([])
        elif word == ">":
            is_redirect_target = True
            continue
        elif not is_redirect_target and (
            commands[-1]
            or not (word in _SHELL_WORDS or _ASSIGNMENT.match(word) is not None)
        ):
            commands[-1].append(word)
        is_redirect_target = False
    return [command for command in commands if command]


# Subcommands of Bun itself: `bun test` is not the package script `test`.
_BUN_COMMANDS = frozenset(
    {"add", "build", "ci", "create", "exec", "i", "init", "install", "pm", "test"}
)


@dataclass
class _Program:
    """What a simple command starts, seen through Bun's runner."""

    directory: Path
    words: list[str]
    may_be_script: bool = False
    is_bun_command: bool = False


def _program(directory: Path, words: list[str]) -> _Program:
    runner, *rest = words
    if runner not in {"bun", "bunx"}:
        return _Program(directory, words)
    subcommand = "x" if runner == "bunx" else ""
    index = 0
    while index < len(rest):
        word = rest[index]
        if word == "--cwd" and index + 1 < len(rest):
            directory /= rest[index + 1]
            index += 1
        elif word.startswith("--cwd="):
            directory /= word.removeprefix("--cwd=")
        elif word in {"run", "x"} and not subcommand:
            subcommand = word
        elif not word.startswith("-"):
            break
        index += 1
    program = rest[index:]
    is_bun_command = not subcommand and bool(program) and program[0] in _BUN_COMMANDS
    return _Program(
        directory,
        program,
        # `bunx` and `bun x` start a package's binary and never a script.
        may_be_script=subcommand != "x" and not is_bun_command,
        is_bun_command=is_bun_command,
    )


def _installs(words: list[str]) -> bool:
    program = _program(Path(), words)
    if program.is_bun_command:
        return program.words[0] in {"install", "i", "ci"}
    # `bun run playwright` could be any package script.
    return not program.may_be_script and program.words[:2] in (
        ["uv", "sync"],
        ["playwright", "install"],
    )


def is_install(line: str) -> bool:
    """Whether a line only installs dependencies, with nothing that checks."""
    commands = _simple_commands(line)
    return commands != [] and all(_installs(command) for command in commands)


# --- README


def _normalized(line: str) -> str:
    return " ".join(line.split())


def check_commands(root: Path) -> dict[str, list[str]]:
    """Return, for each job, its command lines other than dependency installs."""
    return {
        job_id: [
            _normalized(line)
            for script in scripts
            for line in script.text.splitlines()
            if line.strip()
            and not line.lstrip().startswith("#")
            and not is_install(line)
        ]
        for job_id, scripts in _scripts(root).items()
    }


@dataclass
class _ReadmeLine:
    text: str
    is_available_command: bool


def _readme_lines(root: Path) -> list[_ReadmeLine]:
    """Return README's lines, marking the commands of Available Commands."""
    text = (root / "README.md").read_text(encoding="utf-8").replace("\\\n", " ")
    result: list[_ReadmeLine] = []
    level = 0
    in_fence = False
    for line in text.splitlines():
        fence = line.lstrip().startswith(("```", "~~~"))
        if fence:
            in_fence = not in_fence
        heading = None if in_fence else re.match(r"(#+)\s+(.*)", line)
        if heading is not None:
            depth = len(heading.group(1))
            if "available commands" in heading.group(2).lower():
                level = depth
            elif depth <= level:
                level = 0
        stripped = line.strip()
        result.append(
            _ReadmeLine(
                line,
                is_available_command=level > 0
                and in_fence
                and not fence
                and stripped != ""
                and not stripped.startswith("#"),
            )
        )
    return result


def _readme_command(line: _ReadmeLine) -> str:
    return _normalized(line.text.strip().removeprefix("$ "))


def unlisted_commands(root: Path) -> list[str]:
    """Return the check commands that README's Available Commands does not list."""
    listed = {
        _readme_command(line)
        for line in _readme_lines(root)
        if line.is_available_command
    }
    return [
        command
        for commands in check_commands(root).values()
        for command in commands
        if command not in listed
    ]


def remove_from_readme(root: Path, command: str) -> None:
    """Delete one command from README's Available Commands."""
    kept = [
        line.text
        for line in _readme_lines(root)
        if not (line.is_available_command and _readme_command(line) == command)
    ]
    (root / "README.md").write_text("\n".join(kept) + "\n", encoding="utf-8")


# --- triggers


def trigger_violations(root: Path) -> list[str]:
    """Return why the workflow would not run on some pull request event."""
    triggers = load_yaml(root / CI_WORKFLOW).get("on")
    names = {str(item) for item in sequence(triggers)} | set(mapping(triggers))
    if isinstance(triggers, str):
        names.add(triggers)
    if "pull_request" not in names:
        return ["pull_request is not a trigger"]
    settings = mapping(mapping(triggers).get("pull_request"))
    declared = settings.get("types")
    if declared is None:
        types = set(DEFAULT_TYPES)
    elif isinstance(declared, str):
        types = {declared}
    else:
        types = {str(item) for item in sequence(declared)}
    return [
        *(f"types lacks {name}" for name in REQUIRED_TYPES if name not in types),
        *(
            f"{key} filters pull requests"
            for key in ("branches", "branches-ignore")
            if key in settings
        ),
    ]


# --- tools that a job starts, directly or through package scripts


@dataclass
class ToolCall:
    """A tool started by a job: where, and with which command line."""

    directory: Path
    arguments: list[str]


def _package_script(directory: Path, name: str) -> str | None:
    """Return the text of a package script, or None when there is none."""
    manifest = directory / "package.json"
    if not manifest.is_file():
        return None
    package: object = json.loads(manifest.read_text(encoding="utf-8"))
    script = mapping(mapping(package).get("scripts")).get(name)
    return None if script is None else str(script)


def _calls_in(
    script: _Script, tool: str, running: frozenset[tuple[Path, str]] = frozenset()
) -> list[ToolCall]:
    """Return the starts of a tool; `running` holds the scripts being followed."""
    calls: list[ToolCall] = []
    directory = script.directory
    for command in _simple_commands(script.text):
        if command[0] == "cd":
            directory /= "".join(command[1:2])
            continue
        program = _program(directory, command)
        if not program.words or program.is_bun_command:
            continue
        name, *rest = program.words
        text = (
            _package_script(program.directory, name) if program.may_be_script else None
        )
        if text is not None:
            key = (program.directory.resolve(), name)
            if key not in running:
                # Bun passes the remaining words on to the script's last command.
                followed = _Script(program.directory, f"{text} {shlex.join(rest)}")
                calls += _calls_in(followed, tool, running | {key})
        elif PurePosixPath(name).name == tool:
            calls.append(ToolCall(program.directory, [tool, *rest]))
    return calls


def tool_calls(root: Path, job_id: str, tool: str) -> list[ToolCall]:
    """Return every start of a tool by a job, directly or through a script."""
    return [
        call
        for script in _scripts(root).get(job_id, [])
        for call in _calls_in(script, tool)
    ]


def _run_node(sandbox: Sandbox, program: str, request: object, cwd: Path) -> object:
    """Run a Node.js program that prints its answer as the last line, in JSON."""
    # Everything after `--` is the program's, not Node's.
    result = sandbox.run(
        ["node", "--input-type=module", "-e", program, "--", json.dumps(request)], cwd
    )
    if result.returncode != 0:
        message = f"node failed:\n{result.output}"
        raise RuntimeError(message)
    return json.loads(result.output.strip().splitlines()[-1])


def _is_strict(value: object) -> bool:
    """Whether a percentage is a number of at least 80 (a negative one is a count)."""
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and value >= MINIMUM_PERCENT
    )


# --- coverage thresholds

# `parseCLI` and `resolveConfig` are Vitest's public API for "what would this
# command line do". A command line that Vitest rejects is reported, not hidden.
_READ_COVERAGE = """
import { parseCLI, resolveConfig } from "vitest/node";
let answer;
try {
  const { options } = parseCLI(JSON.parse(process.argv.at(-1)));
  const resolved = await resolveConfig(options);
  // Vitest 5 returns Vite's config; earlier versions wrap Vitest's own.
  const { coverage } = resolved.test ?? resolved.vitestConfig;
  const { enabled, thresholds } = coverage;
  answer = { enabled, thresholds: thresholds ?? {} };
} catch (error) {
  answer = { error: String(error) };
}
console.log(JSON.stringify(answer));
process.exit(0);
"""


def threshold_violations(thresholds: dict[str, object]) -> list[str]:
    """Return the figures that Vitest's `coverage.thresholds` lets below 80%."""
    if thresholds.get("100") is True:
        # Vitest's shorthand: it holds all four figures at 100%.
        return []
    return [
        f"{metric} threshold is {thresholds.get(metric)}"
        for metric in COVERAGE_METRICS
        if not _is_strict(thresholds.get(metric))
    ]


def coverage_threshold_violations(sandbox: Sandbox, root: Path) -> list[str]:
    """Return the coverage figures that the typescript job lets below 80%.

    Vitest has to be installed where the job starts it.
    """
    violations: list[str] = []
    for call in tool_calls(root, "typescript", "vitest"):
        answer = mapping(
            _run_node(sandbox, _READ_COVERAGE, call.arguments, call.directory)
        )
        if "error" in answer:
            found = [f"Vitest cannot read its options: {answer['error']}"]
        elif answer.get("enabled") is not True:
            found = ["coverage is not measured"]
        else:
            found = threshold_violations(mapping(answer.get("thresholds")))
        if not found:
            # One command that holds every figure is enough for the job to fail.
            return []
        violations += found
    return violations or ["the typescript job does not run Vitest"]


# --- mutation score

# The names Stryker looks for when none is given, in its order.
STRYKER_CONFIG_NAMES = tuple(
    f"{prefix}stryker{suffix}.{extension}"
    for prefix in ("", ".")
    for suffix in (".conf", ".config")
    for extension in ("json", "js", "mjs", "cjs")
)
_CONFIG_SUFFIXES = (".json", ".js", ".mjs", ".cjs")
_READ_MODULE = """
import { pathToFileURL } from "node:url";
const loaded = await import(pathToFileURL(JSON.parse(process.argv.at(-1))).href);
console.log(JSON.stringify(loaded.default));
"""


def stryker_config_files(call: ToolCall) -> list[Path]:
    """Return the files that may be the configuration of a `stryker run`.

    Which options take a value is Stryker's knowledge, so every existing file of a
    configuration's type named after `run` counts, and all have to be strict.
    """
    words = call.arguments
    after_run = words[words.index("run") + 1 :] if "run" in words else []
    named = [
        call.directory / word
        for word in after_run
        if word.endswith(_CONFIG_SUFFIXES) and (call.directory / word).is_file()
    ]
    defaults = [call.directory / name for name in STRYKER_CONFIG_NAMES]
    return named or [path for path in defaults if path.is_file()][:1]


def stryker_options(sandbox: Sandbox, config: Path) -> dict[str, object]:
    """Read a Stryker configuration file, JSON or JavaScript."""
    if config.suffix == ".json":
        loaded: object = json.loads(config.read_text(encoding="utf-8"))
    else:
        loaded = _run_node(sandbox, _READ_MODULE, config.as_posix(), config.parent)
    return mapping(loaded)


def mutation_break_violations(sandbox: Sandbox, root: Path) -> list[str]:
    """Return why a mutation score below 80% would not fail mutation-typescript."""
    calls = tool_calls(root, "mutation-typescript", "stryker")
    if not calls:
        return ["the mutation-typescript job does not run Stryker"]
    violations: list[str] = []
    for call in calls:
        # Without `break`, Stryker's default is to pass at any score.
        values = [
            mapping(stryker_options(sandbox, config).get("thresholds")).get("break")
            for config in stryker_config_files(call)
        ] or [None]
        violations += [
            f"Stryker's break is {value}" for value in values if not _is_strict(value)
        ]
    return violations


def set_stryker_break(sandbox: Sandbox, config: Path, value: float | None) -> None:
    """Rewrite `break` in a Stryker configuration file; None removes it."""
    options = stryker_options(sandbox, config)
    thresholds = mapping(options.get("thresholds"))
    thresholds.pop("break", None)
    if value is not None:
        thresholds["break"] = value
    text = json.dumps({**options, "thresholds": thresholds})
    prefixes = {".json": "", ".cjs": "module.exports = "}
    prefix = prefixes.get(config.suffix, "export default ")
    config.write_text(prefix + text + "\n", encoding="utf-8")


# --- weakening a setting, and reading the job's log


@contextmanager
def restored(paths: Sequence[Path]) -> Generator[None]:
    """Put the files back as they were when the block ends."""
    contents = {path: path.read_bytes() for path in paths}
    try:
        yield
    finally:
        for path, content in contents.items():
            path.write_bytes(content)


def replace_in_files(
    paths: Sequence[Path], pattern: str, replacement: str, *, required: bool = True
) -> None:
    """Weaken a setting wherever these files hold it; `required` that one does."""
    count = 0
    for path in paths:
        text, replaced = re.subn(
            pattern, replacement, path.read_text(encoding="utf-8"), flags=re.DOTALL
        )
        count += replaced
        path.write_text(text, encoding="utf-8", newline="\n")
    if required and count == 0:
        names = ", ".join(path.name for path in paths)
        message = f"nothing to weaken: {pattern} matches nothing in {names}"
        raise RuntimeError(message)


def failed_thresholds(log: str) -> dict[str, float]:
    """Return the figures that Vitest reports below their threshold."""
    # The log may colour the message.
    plain = re.sub(r"\x1b\[[0-9;]*m", "", log)
    found = cast(
        "list[tuple[str, str]]",
        re.findall(r"Coverage for (\w+) \(([\d.]+)%\) does not meet", plain),
    )
    return {metric: float(figure) for metric, figure in found}
