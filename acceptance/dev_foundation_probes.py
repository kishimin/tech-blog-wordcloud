"""Source files a pull request adds to make one check pass or fail."""

# Every "fails" scenario of the acceptance test is paired with a passing
# control that differs from it only in the property under test. The control
# passing shows that the probe satisfies every other check (formatting, lint,
# types, tests, coverage), so the failure of the variant can only come from
# the check the criterion names. The probes therefore follow the strictest
# configuration the design asks for: ruff `select = ["ALL"]`, pyright strict,
# typescript-eslint strictTypeChecked and stylisticTypeChecked, and coverage
# of everything they add.
#
# Where probes live
# -----------------
# - Python sources go into the package `analysis/src/tech_blog_wordcloud`
#   (docs/design.md 1.1). Python tests go next to an existing small test,
#   named `test_<subject>_small.py` (ADR-0004: the size is in the file name).
# - TypeScript sources go into `web/<package>/src` (docs/design.md 1.1). Tests
#   go next to an existing small test of the same package, named
#   `<subject>.small.test.ts(x)`, and import the source by a relative,
#   extensionless specifier. The React probes go into the package that depends
#   on `react`.
# - TypeScript probes are formatted by the repository's own Biome before they
#   are committed, so they follow its configured style, whatever it is.
#
# Suppression comments are assembled from pieces so that this file itself
# never contains a suppression marker that a line-based check would report.

# pyright: strict

from __future__ import annotations

import hashlib
import os
from pathlib import Path

PYTHON_PACKAGE = "tech_blog_wordcloud"
NOQA = "# no" + "qa"
PYRIGHT_IGNORE = "# pyright" + ": ignore"
ESLINT_DISABLE = "eslint" + "-disable"
ESLINT_ENABLE = "eslint" + "-enable"
TS_EXPECT_ERROR = "@ts" + "-expect-error"
REASON = " -- the probe needs it"
UNNECESSARY_ASSERTION = "@typescript-eslint/no-unnecessary-type-assertion"


def lines(*parts: str) -> str:
    """Join source lines into a file that ends with one newline."""
    return "\n".join(parts) + "\n"


# --- locating the places the design defines


def _require(condition: object, message: str) -> None:
    """Fail the scenario with a message when a place the design defines is missing."""
    if not condition:
        raise AssertionError(message)


def python_package(work: Path) -> Path:
    """Return the Python package directory of analysis/.

    Only the directory is required: how the package is laid out (a regular
    package with `__init__.py` or a namespace package) is not part of the
    design, and `tech_blog_wordcloud.<probe>` imports either way.
    """
    package = work / "analysis" / "src" / PYTHON_PACKAGE
    _require(
        package.is_dir(),
        f"analysis/src/{PYTHON_PACKAGE}/ does not exist (design 1.1)",
    )
    return package


def python_tests_dir(work: Path) -> Path:
    """Return the directory of the first small Python test under analysis/tests."""
    tests = work / "analysis" / "tests"
    found = sorted(tests.rglob("test_*_small.py")) if tests.is_dir() else []
    _require(found, "analysis/tests has no small test named test_<subject>_small.py")
    return found[0].parent


def web_packages(work: Path) -> list[Path]:
    """Return the web workspace packages that have a src directory."""
    web = work / "web"
    if not web.is_dir():
        return []
    return sorted(
        directory
        for directory in web.iterdir()
        if (directory / "package.json").is_file() and (directory / "src").is_dir()
    )


def first_web_package(work: Path) -> Path:
    """Return the first web package (by name) that has a src directory."""
    packages = web_packages(work)
    _require(packages, "web/ has no package with package.json and src/ (design 1.1)")
    return packages[0]


def react_package(work: Path) -> Path:
    """Return the web package that depends on react."""
    for package in web_packages(work):
        manifest = (package / "package.json").read_text(encoding="utf-8")
        if '"react"' in manifest:
            return package
    message = (
        "no web package depends on react (ESLint react-hooks and jsx-a11y need one)"
    )
    raise AssertionError(message)


def typescript_tests_dir(package: Path) -> Path:
    """Return the directory of the first small test of a web package."""
    found = sorted(
        path
        for pattern in ("*.small.test.ts", "*.small.test.tsx")
        for path in package.rglob(pattern)
        if "node_modules" not in path.parts
    )
    _require(found, f"{package.name} has no test named <subject>.small.test.ts(x)")
    return found[0].parent


def import_specifier(test_dir: Path, source: Path) -> str:
    """Return the relative, extensionless import specifier of a source file."""
    relative = Path(os.path.relpath(source.with_suffix(""), test_dir)).as_posix()
    return relative if relative.startswith(".") else f"./{relative}"


# --- Python probes

PY_DOCSTRING = '"""Probe module written by the acceptance test."""'
PY_TEST_DOCSTRING = '"""Exercise a probe module written by the acceptance test."""'


def py_checks(
    *,
    indent: int = 4,
    annotate_return: bool = True,
    element_type: str = "list[int]",
    return_text: bool = False,
    extra: tuple[str, ...] = (),
) -> str:
    """Return the probe module for the format, lint and type checks."""
    item = " " * indent
    signature = f"def total(values: {element_type})"
    signature += " -> int:" if annotate_return else ":"
    body = "    return str(sum(values))" if return_text else "    return sum(values)"
    return lines(
        PY_DOCSTRING,
        "",
        "VALUES = [",
        f"{item}1,",
        f"{item}2,",
        "]",
        *extra,
        "",
        "",
        signature,
        '    """Return the sum of the values."""',
        body,
    )


def py_checks_test(*, fail: bool = False) -> str:
    """Return the test of the checks probe, optionally failing."""
    failure = (
        (
            '    message = "the probe fails on purpose"',
            "    raise AssertionError(message)",
        )
        if fail
        else ()
    )
    return lines(
        PY_TEST_DOCSTRING,
        "",
        f"from {PYTHON_PACKAGE}.acceptance_probe_checks import VALUES, total",
        "",
        "",
        "def test_probe_checks() -> None:",
        '    """Sum the probe values."""',
        "    total(VALUES)",
        *failure,
    )


LONG_LINE = 'LONG_TEXT = "' + "a" * 200 + '"'
NOQA_REASONED = f"{LONG_LINE}  {NOQA}: E501{REASON}"
NOQA_UNREASONED = {
    "missing": f"{LONG_LINE}  {NOQA}: E501",
    "empty": f"{LONG_LINE}  {NOQA}: E501 --",
}
PYRIGHT_LINE = 'NUMBER: int = "1"  ' + PYRIGHT_IGNORE + "[reportAssignmentType]"
PYRIGHT_REASONED = f"{PYRIGHT_LINE}{REASON}"
PYRIGHT_UNREASONED = {
    "missing": PYRIGHT_LINE,
    "empty": f"{PYRIGHT_LINE} --",
}

# Coverage probe: BRANCH_FUNCTIONS functions with one `if` each (two branches),
# and DEAD_FUNCTIONS functions of straight-line code without branches. With
# both run, everything is covered. Leaving out `run_branches(flag=False)`
# leaves half of the branches untaken while every line still runs (the
# untaken path has no line of its own); leaving out `run_dead()` leaves lines
# unrun while every branch is still taken. The sizes keep the other figure,
# and the combined figure coverage.py prints by default, at or above 80%, so
# only the figure under test is below 80%.
BRANCH_FUNCTIONS = 600
DEAD_FUNCTIONS = 30
DEAD_STATEMENTS = 28


# pyright infers a tuple of more than 256 entries as `tuple[Unknown, ...]`,
# which strict mode rejects, so the calls are summed in parts of 200.
CALLS_PER_PART = 200


def _summing(
    name: str, parameters: str, argument: str, callees: list[str]
) -> list[str]:
    """Return a function `name` that sums the results of calling every callee."""

    def body(names: list[str]) -> list[str]:
        return [
            "    return sum(",
            "        (",
            *(f"            {callee}({argument})," for callee in names),
            "        ),",
            "    )",
        ]

    parts = [
        callees[start : start + CALLS_PER_PART]
        for start in range(0, len(callees), CALLS_PER_PART)
    ]
    if len(parts) == 1:
        # A one-element tuple would be collapsed onto one line by ruff format.
        return [
            "",
            "",
            f"def {name}({parameters}) -> int:",
            '    """Sum the calls."""',
            *body(callees),
        ]
    part_names = [f"{name}_part_{index}" for index in range(len(parts))]
    result: list[str] = []
    for part_name, part in zip(part_names, parts, strict=True):
        result += [
            "",
            "",
            f"def {part_name}({parameters}) -> int:",
            '    """Sum one part of the calls."""',
            *body(part),
        ]
    return [
        *result,
        "",
        "",
        f"def {name}({parameters}) -> int:",
        '    """Sum every part of the calls."""',
        *body(part_names),
    ]


def py_coverage() -> str:
    """Return the probe module whose coverage the test controls."""
    parts = [PY_DOCSTRING]
    for index in range(BRANCH_FUNCTIONS):
        parts += [
            "",
            "",
            f"def branch_{index}(*, flag: bool) -> int:",
            '    """Return one when the flag is set."""',
            "    total = 0",
            "    if flag:",
            "        total = 1",
            "    return total",
        ]
    parts += _summing(
        "run_branches",
        "*, flag: bool",
        "flag=flag",
        [f"branch_{index}" for index in range(BRANCH_FUNCTIONS)],
    )
    for index in range(DEAD_FUNCTIONS):
        parts += [
            "",
            "",
            f"def dead_{index}() -> int:",
            '    """Count up."""',
            "    value = 0",
            *(["    value += 1"] * DEAD_STATEMENTS),
            "    return value",
        ]
    parts += _summing(
        "run_dead", "", "", [f"dead_{index}" for index in range(DEAD_FUNCTIONS)]
    )
    return lines(*parts)


def py_coverage_test(*, both_branches: bool = True, dead: bool = True) -> str:
    """Return the test of the coverage probe."""
    calls = ["    run_branches(flag=True)"]
    if both_branches:
        calls.append("    run_branches(flag=False)")
    if dead:
        calls.append("    run_dead()")
    return lines(
        PY_TEST_DOCSTRING,
        "",
        f"from {PYTHON_PACKAGE}.acceptance_probe_coverage import (",
        "    run_branches,",
        "    run_dead,",
        ")",
        "",
        "",
        "def test_probe_coverage() -> None:",
        '    """Run the probe functions."""',
        *calls,
    )


PY_MUTATION = lines(
    PY_DOCSTRING,
    "",
    "",
    "def double(value: int) -> int:",
    '    """Return twice the value."""',
    "    return value * 2",
)
PY_MUTATION_TEST = lines(
    PY_TEST_DOCSTRING,
    "",
    f"from {PYTHON_PACKAGE}.acceptance_probe_mutation import double",
    "",
    "EXPECTED = 6",
    "",
    "",
    "def test_double() -> None:",
    '    """Double three."""',
    "    if double(3) != EXPECTED:",
    '        message = "double(3) is not 6"',
    "        raise AssertionError(message)",
)
# Untested probes hold UNTESTED_FUNCTIONS functions, a thousand or so mutants
# that no test detects. That keeps the score below 80% even where the score
# covers all of analysis/src or web/**/src (the weekly run, and the whole-run
# fallback docs/design.md 7.2 allows mutmut), however much tested code the
# repository has gained by then.
UNTESTED_FUNCTIONS = 500
PY_UNTESTED = lines(
    PY_DOCSTRING,
    *(
        line
        for index in range(UNTESTED_FUNCTIONS)
        for line in (
            "",
            "",
            f"def scale_{index}(value: int) -> int:",
            '    """Return a multiple of the value."""',
            f"    return value * {index + 2}",
        )
    ),
)


# --- TypeScript probes

TS_CHECKS_BASE = (
    "export const values: readonly number[] = [1, 2];",
    "",
    "export const total = (numbers: readonly number[]): number =>",
    "  numbers.reduce((sum, value) => sum + value, 0);",
)

# Additions to the checks probe, each breaking exactly one check. The value is
# (source lines, test imports, test expectations).
TS_VIOLATIONS: dict[str, tuple[tuple[str, ...], tuple[str, ...], tuple[str, ...]]] = {
    "strictTypeChecked": (
        ("export const echo = (text: string): string => text as string;",),
        ("echo",),
        ('expect(echo("a")).toBe("a");',),
    ),
    "stylisticTypeChecked": (
        (
            (
                "export const orDefault = (text: string | undefined): string =>"
                ' text || "none";'
            ),
        ),
        ("orDefault",),
        ('expect(orDefault(undefined)).toBe("none");',),
    ),
    "type error": (
        ("export const mismatch: number = Number.isNaN(1);",),
        (),
        (),
    ),
    # The test constructs the class: its implicit constructor is a function
    # that coverage would otherwise count as uncovered.
    "strict": (
        ("export class ProbeHolder {", "  value: number;", "}"),
        ("ProbeHolder",),
        ("expect(new ProbeHolder()).toBeInstanceOf(ProbeHolder);",),
    ),
    "noUncheckedIndexedAccess": (
        ("export const first = (numbers: readonly number[]): number => numbers[0];",),
        ("first",),
        ("expect(first([1])).toBe(1);",),
    ),
    "exactOptionalPropertyTypes": (
        (
            "interface ProbeOptions {",
            "  readonly label?: string;",
            "}",
            "",
            "export const options: ProbeOptions = { label: undefined };",
        ),
        (),
        (),
    ),
}


def ts_checks(extra: tuple[str, ...] = ()) -> str:
    """Return the TypeScript checks probe with optional additions."""
    return lines(*TS_CHECKS_BASE, *(("", *extra) if extra else ()))


def ts_checks_test(
    specifier: str,
    imports: tuple[str, ...] = (),
    expectations: tuple[str, ...] = (),
    *,
    fail: bool = False,
) -> str:
    """Return the test of the TypeScript checks probe."""
    names = ", ".join(sorted({"total", "values", *imports}))
    expected = "4" if fail else "3"
    return lines(
        'import { describe, expect, test } from "vitest";',
        f'import {{ {names} }} from "{specifier}";',
        "",
        'describe("acceptance probe", () => {',
        '  test("sums the values", () => {',
        f"    expect(total(values)).toBe({expected});",
        *(f"    {line}" for line in expectations),
        "  });",
        "});",
    )


def ts_eslint_disable(form: str, *, reasoned: bool) -> tuple[str, ...]:
    """Return an unnecessary type assertion silenced by one directive form."""
    reason = REASON if reasoned else ""
    rule = UNNECESSARY_ASSERTION
    code = "export const echo = (text: string): string => text as string;"
    forms = {
        "next-line": (f"// {ESLINT_DISABLE}-next-line {rule}{reason}", code),
        "line": (f"{code} // {ESLINT_DISABLE}-line {rule}{reason}",),
        "block": (
            f"/* {ESLINT_DISABLE} {rule}{reason} */",
            code,
            f"/* {ESLINT_ENABLE} {rule}{REASON} */",
        ),
    }
    return forms[form]


def ts_expect_error(*, reasoned: bool) -> tuple[str, ...]:
    """Return a type error silenced by @ts-expect-error."""
    reason = REASON if reasoned else ""
    return (
        f"// {TS_EXPECT_ERROR}{reason}",
        "export const mismatch: number = Number.isNaN(1);",
    )


def ts_component(*, conditional_hook: bool = False, image_alt: bool = True) -> str:
    """Return the React probe for the react-hooks and jsx-a11y rules."""
    image = '<img src="probe.png" alt="" />' if image_alt else '<img src="probe.png" />'
    if conditional_hook:
        counter = (
            "  if (!show) {",
            "    return <p>{-1}</p>;",
            "  }",
            "  const [count] = useState(0);",
            "  return <p>{count}</p>;",
        )
    else:
        counter = (
            "  const [count] = useState(0);",
            "  return <p>{show ? count : -1}</p>;",
        )
    return lines(
        'import { type JSX, useState } from "react";',
        "",
        "export const ProbeCounter = ({",
        "  show,",
        "}: {",
        "  readonly show: boolean;",
        "}): JSX.Element => {",
        *counter,
        "};",
        "",
        f"export const ProbeImage = (): JSX.Element => {image};",
    )


def ts_component_test(specifier: str) -> str:
    """Return the test that renders the React probe on both paths."""
    return lines(
        'import { renderToStaticMarkup } from "react-dom/server";',
        'import { describe, expect, test } from "vitest";',
        f'import {{ ProbeCounter, ProbeImage }} from "{specifier}";',
        "",
        'describe("acceptance probe component", () => {',
        '  test("renders both paths", () => {',
        '    expect(renderToStaticMarkup(<ProbeCounter show />)).toBe("<p>0</p>");',
        "    expect(renderToStaticMarkup(<ProbeCounter show={false} />))"
        '.toBe("<p>-1</p>");',
        '    expect(renderToStaticMarkup(<ProbeImage />)).toContain("img");',
        "  });",
        "});",
    )


# Coverage probe, in functions of at most STATEMENTS_PER_FUNCTION statements
# (tsc gives up control-flow analysis of a much larger function, TS2563):
# - `runCovered` runs COVERED_FUNCTIONS straight-line functions;
# - `runBranches(flag)` runs BRANCH_FUNCTIONS_TS functions of
#   BLOCKS_PER_BRANCH_FUNCTION if/else blocks whose else holds one statement
#   (several blocks per function, because V8 also counts every function as a
#   branch, which would otherwise lift the figure);
# - `runExtras` calls EXTRA_FUNCTIONS one-line functions;
# - `runUncovered` runs UNCOVERED_FUNCTIONS straight-line functions.
# Each variant leaves out one call so that one or two figures fall below 80%
# while the others stay above it:
# - without runUncovered: lines and statements fall (about 74%), functions
#   (about 90%) and branches (100%) stay;
# - without runBranches(false): branches fall (about 46%), lines stay (93%);
# - without runExtras: functions fall (about 40%), the rest stay.
# (Figures measured with Vitest's V8 provider on the probe alone.)
STATEMENTS_PER_FUNCTION = 100
COVERED_FUNCTIONS = 10
BRANCH_FUNCTIONS_TS = 40
BLOCKS_PER_BRANCH_FUNCTION = 5
BRANCH_BLOCK_STATEMENTS = 10
EXTRA_FUNCTIONS = 100
UNCOVERED_FUNCTIONS = 15
COVERED_TOTAL = COVERED_FUNCTIONS * STATEMENTS_PER_FUNCTION
UNCOVERED_TOTAL = UNCOVERED_FUNCTIONS * STATEMENTS_PER_FUNCTION
BRANCH_BLOCKS = BRANCH_FUNCTIONS_TS * BLOCKS_PER_BRANCH_FUNCTION
BRANCH_TOTAL = BRANCH_BLOCKS * BRANCH_BLOCK_STATEMENTS


def _counting_functions(prefix: str, count: int) -> list[str]:
    """Return `count` straight-line functions and a runner that sums them."""
    parts: list[str] = []
    for index in range(count):
        parts += [
            f"export const {prefix}{index} = (): number => {{",
            "  let total = 0;",
            *(["  total += 1;"] * STATEMENTS_PER_FUNCTION),
            "  return total;",
            "};",
            "",
        ]
    runner = f"run{prefix[0].upper()}{prefix[1:]}"
    return [
        *parts,
        f"const {prefix}Functions = [",
        *(f"  {prefix}{index}," for index in range(count)),
        "];",
        "",
        f"export const {runner} = (): number =>",
        f"  {prefix}Functions.reduce((sum, run) => sum + run(), 0);",
        "",
    ]


def ts_coverage() -> str:
    """Return the TypeScript probe whose coverage the test controls."""
    parts = _counting_functions("covered", COVERED_FUNCTIONS)
    for index in range(BRANCH_FUNCTIONS_TS):
        block = [
            "  if (flag) {",
            *(["    total += 1;"] * BRANCH_BLOCK_STATEMENTS),
            "  } else {",
            "    total -= 1;",
            "  }",
        ]
        parts += [
            f"export const branch{index} = (flag: boolean): number => {{",
            "  let total = 0;",
            *(block * BLOCKS_PER_BRANCH_FUNCTION),
            "  return total;",
            "};",
            "",
        ]
    parts += [
        "const branchFunctions = [",
        *(f"  branch{index}," for index in range(BRANCH_FUNCTIONS_TS)),
        "];",
        "",
        "export const runBranches = (flag: boolean): number =>",
        "  branchFunctions.reduce((sum, run) => sum + run(flag), 0);",
        "",
    ]
    parts += [
        f"export const extra{index} = (): number => {index};"
        for index in range(EXTRA_FUNCTIONS)
    ]
    parts += [
        "",
        "const extras = [",
        *(f"  extra{index}," for index in range(EXTRA_FUNCTIONS)),
        "];",
        "",
        "export const runExtras = (): number =>",
        "  extras.reduce((sum, extra) => sum + extra(), 0);",
        "",
        *_counting_functions("uncovered", UNCOVERED_FUNCTIONS),
    ]
    return lines(*parts)


def ts_coverage_test(
    specifier: str,
    *,
    false_branch: bool = True,
    extras: bool = True,
    uncovered: bool = True,
) -> str:
    """Return the test of the TypeScript coverage probe."""
    extra_total = sum(range(EXTRA_FUNCTIONS))
    names = ["runBranches", "runCovered"]
    calls = [
        f"    expect(runCovered()).toBe({COVERED_TOTAL});",
        f"    expect(runBranches(true)).toBe({BRANCH_TOTAL});",
    ]
    if false_branch:
        calls.append(f"    expect(runBranches(false)).toBe(-{BRANCH_BLOCKS});")
    if extras:
        names.append("runExtras")
        calls.append(f"    expect(runExtras()).toBe({extra_total});")
    if uncovered:
        names.append("runUncovered")
        calls.append(f"    expect(runUncovered()).toBe({UNCOVERED_TOTAL});")
    # Only what is called is imported: an unused import would fail ESLint too.
    return lines(
        'import { describe, expect, test } from "vitest";',
        "import {",
        *(f"  {name}," for name in names),
        f'}} from "{specifier}";',
        "",
        'describe("acceptance probe coverage", () => {',
        '  test("runs the probe functions", () => {',
        *calls,
        "  });",
        "});",
    )


TS_MUTATION = lines("export const double = (value: number): number => value * 2;")
TS_UNTESTED = lines(
    *(
        f"export const scale{index} = (value: number): number => value * {index + 2};"
        for index in range(UNTESTED_FUNCTIONS)
    ),
)


def ts_mutation_test(specifier: str) -> str:
    """Return a test that kills every mutant of the TypeScript mutation probe."""
    return lines(
        'import { describe, expect, test } from "vitest";',
        f'import {{ double }} from "{specifier}";',
        "",
        'describe("acceptance probe mutation", () => {',
        '  test("doubles three", () => {',
        "    expect(double(3)).toBe(6);",
        "  });",
        "});",
    )


# --- other probes

MARKDOWN_CLEAN = lines(
    "# Acceptance probe", "", "This file is written by the acceptance test."
)
MARKDOWN_VIOLATION = lines(
    "# Acceptance probe",
    "",
    "### A heading that skips a level",
    "",
    "This file is written by the acceptance test.",
)

CHECKOUT_SHA = "11bd71901bbe5b1630ceea73d27597364c9af683"


def workflow_probe(
    *,
    ref: str = CHECKOUT_SHA,
    trigger: str = "workflow_dispatch",
    needs: str | None = None,
) -> str:
    """Return a workflow that passes actionlint and zizmor unless told otherwise."""
    return lines(
        "name: Acceptance probe",
        "",
        "on:",
        f"  {trigger}:",
        "",
        "permissions: {}",
        "",
        "jobs:",
        "  probe:",
        "    runs-on: ubuntu-latest",
        *((f"    needs: {needs}",) if needs else ()),
        "    steps:",
        f"      - uses: actions/checkout@{ref}",
        "        with:",
        "          persist-credentials: false",
        "      - run: echo probe",
    )


def secret_probe() -> str:
    """Return a file holding a GitHub token that gitleaks' default rules match."""
    # Assembled at run time so that this file is not itself a finding.
    body = hashlib.sha256(b"tech-blog-wordcloud acceptance probe").hexdigest()[:36]
    return lines(f"token = {'ghp' + '_'}{body}")
