<div id="top"></div>

# tech-blog-wordcloud

Fetch the owner's Qiita and Zenn articles, count their words with Sudachi, and show the result as a word cloud.

## Tech Stack

![Python](https://img.shields.io/badge/Python-3.13-3776AB?style=for-the-badge&logo=python&logoColor=white)
![uv](https://img.shields.io/badge/uv-locked-DE5FE9?style=for-the-badge&logo=uv&logoColor=white)
![TypeScript](https://img.shields.io/badge/TypeScript-6.0-3178C6?style=for-the-badge&logo=typescript&logoColor=white)
![Bun](https://img.shields.io/badge/Bun-workspaces-000000?style=for-the-badge&logo=bun&logoColor=white)
![React](https://img.shields.io/badge/React-19-61DAFB?style=for-the-badge&logo=react&logoColor=black)
![Vitest](https://img.shields.io/badge/Vitest-5-6E9F18?style=for-the-badge&logo=vitest&logoColor=white)
![GitHub Actions](https://img.shields.io/badge/GitHub_Actions-CI-2088FF?style=for-the-badge&logo=githubactions&logoColor=white)

## Table of Contents

1. [About the Project](#about-the-project)
2. [Environment](#environment)
3. [Directory Structure](#directory-structure)
4. [Getting Started](#getting-started)
5. [Usage](#usage)
6. [Available Commands](#available-commands)
7. [Troubleshooting](#troubleshooting)
8. [License](#license)

## About the Project

The repository holds the analysis (`analysis/`, Python) and the Worker and screens (`web/`, TypeScript).
The development foundation (the checks that every pull request has to pass), the Worker's D1 schema and APIs, and both screens exist so far:
`web/migrations/` creates the tables, and `web/worker/` serves the internal API (`/api/internal`, called by the analysis workflow with its GitHub OIDC token), the admin API (`/api/admin`, for the owner behind Cloudflare Access) and the public API (`/api/public`).
`.github/workflows/analyze.yml` asks the Worker for work every five minutes and runs the analysis when there is some.
`web/app/` holds the viewing page (`/`) and the admin site (`/admin/`).
`web/wrangler.jsonc` describes the Worker that Cloudflare Workers Builds deploys from `main`; no workflow here deploys, so no Cloudflare token is stored.
The requirements are in `docs/requirements.md` and the design is in `docs/design.md` (section 7 describes the checks).

Every pull request runs `.github/workflows/ci-pull-request.yml`, whose jobs are the required checks of `main`.

| Job | What it checks |
| --- | --- |
| `python` | ruff format and lint (`select = ["ALL"]`), pyright `strict`, pytest, line and branch coverage of at least 80%, a reason on every suppression comment, and the acceptance test |
| `typescript` | Biome format, ESLint (typescript-eslint strict and stylistic, react-hooks, jsx-a11y), `tsc --noEmit`, Vitest, coverage of at least 80%, and the Playwright browser tests (with axe) |
| `markdown` | markdownlint-cli2 |
| `workflows` | actionlint, zizmor, and every external action pinned by a full commit SHA |
| `secrets` | gitleaks over every commit of the branch, ignoring `gitleaks:allow` comments |
| `acceptance-lock` | the approved tests of the merge base stay unchanged |
| `mutation-python` | mutmut on the changed `analysis/src` modules, score of at least 80% |
| `mutation-typescript` | Stryker on the changed `web/**/src` files, score of at least 80% |

`.github/workflows/mutation-weekly.yml` mutates all of both source trees every Monday and opens an Issue when a score is below 80%.

<p align="right">(<a href="#top">back to top</a>)</p>

## Environment

| Tool | Version | Used for |
| --- | --- | --- |
| Python | 3.13 (`analysis/.python-version`) | `analysis/` |
| uv | 0.13.4 | installing the locked Python dependencies (the version CI installs) |
| Bun | 1.3.13 | installing the locked web dependencies and running its scripts (the version CI installs) |
| Node.js | 22.19 or later, except 23 and 25 | runs Vitest, ESLint, Stryker and wrangler (the range they declare in `engines`) |
| Git | current | the checks compare the branch with `origin/main` |
| gitleaks | 8.30.1 | the `secrets` job |
| actionlint | 1.7.12 | the `workflows` job |

The Python tools (ruff, pyright, pytest, mutmut, zizmor) are locked in `analysis/uv.lock`.
The web tools (Biome, ESLint, Vite, Vitest, Playwright, Stryker, wrangler, markdownlint-cli2) are locked in `web/bun.lock`.
No token or secret is needed to run any check.

<p align="right">(<a href="#top">back to top</a>)</p>

## Directory Structure

```text
analysis/            Python (uv). src/tech_blog_wordcloud, tests (small and medium)
  src/tech_blog_wordcloud/ci/   the checks that no off-the-shelf tool provides
web/                 TypeScript (Bun workspace)
  app/               React. src and tests
  worker/            Hono Worker. src (app, OIDC check, runs, results, public API) and tests (small and medium, Miniflare D1)
  migrations/        D1 migrations (SQL), applied in file name order
  wrangler.jsonc     the deployed Worker: assets, D1, and the Access settings
  .dev.vars.example  the settings for a Worker on this machine
acceptance/          acceptance tests; approved ones are never edited
.github/workflows/   ci-pull-request.yml, analyze.yml and mutation-weekly.yml
.github/scripts/     shell sourced by analyze.yml (the requests to the Worker)
```

<p align="right">(<a href="#top">back to top</a>)</p>

## Getting Started

1. Install Git, uv, Bun and Node.js.
2. Install gitleaks and actionlint, which are single binaries and not locked by uv or Bun.

   gitleaks, installed with winget, Homebrew or Go:

   ```bash
   winget install Gitleaks.Gitleaks
   brew install gitleaks
   go install github.com/gitleaks/gitleaks/v8@latest
   ```

   actionlint, installed with winget, Homebrew or Go:

   ```bash
   winget install rhysd.actionlint
   brew install actionlint
   go install github.com/rhysd/actionlint/cmd/actionlint@latest
   ```

   You can also download a binary from the releases page of each project.
3. Install the locked dependencies:

   ```bash
   uv sync --locked --project analysis
   bun install --frozen-lockfile --cwd web
   ```

4. Make sure `origin/main` exists (`git fetch origin main`). The pull request checks compare your branch with it.

mutmut does not run on Windows. Run the mutation checks of Python on Linux or in WSL.

<p align="right">(<a href="#top">back to top</a>)</p>

## Usage

Run the commands of the job you want to reproduce from the repository root; the next section lists them.
Each command works on its own, so you can run any one of them alone.
The analysis itself is the command `python -m tech_blog_wordcloud analyze --run-id <runId> --worker-url <Worker URL>`.
It is started by the analysis workflow, because it needs the OIDC variables (`ACTIONS_ID_TOKEN_REQUEST_URL` and `ACTIONS_ID_TOKEN_REQUEST_TOKEN`) that Actions gives to a job, so it is not listed under Available Commands.
It exits with 0 on success, with 1 when the settings cannot be had, the user dictionary cannot be built, every medium fails or the results are not accepted, and with 2 on a bug of the program, which is reported by its type and place only.
`.github/workflows/analyze.yml` starts every five minutes and by hand (`workflow_dispatch`), and first asks the Worker whether there is a request (`claim`).
Without one it ends within seconds and installs nothing; with one it runs `uv sync --locked`, the analysis, and then reports `success` or `failure` (`finish`), and the job fails when the analysis, the claim or the report fails.
It reads no secret: each request to the Worker carries a new GitHub OIDC token.
The Worker is not published until Workers Builds is connected (issue #10), so every claim fails until then.
Keep the workflow off meanwhile with `gh workflow disable analyze.yml`, and start it after the Worker is published with `gh workflow enable analyze.yml`.
A pull request that changes `acceptance/` is judged by the `acceptance-lock` job: adding files is fine, and editing a file needs the `atdd-unlock-approved` label.

To run the built site on this machine, with a D1 database of its own:

```bash
cp web/.dev.vars.example web/.dev.vars
bun run --cwd web build
cd web
bunx wrangler d1 migrations apply DB --local
bunx wrangler dev
```

The admin site answers 403 there, because no real Access team issues a token for the made-up settings.

Workers Builds deploys every push to `main` (`docs/design.md` section 8). Never add `--remote` or run `wrangler deploy` by hand: both change production.

<p align="right">(<a href="#top">back to top</a>)</p>

## Available Commands

Run them from the repository root. Each exits with code 0 on a tree without changes.

`python` job:

```bash
uv sync --locked --project analysis
bun install --frozen-lockfile --cwd web
uv run --project analysis ruff format --check --config analysis/pyproject.toml analysis acceptance
uv run --project analysis ruff check --config analysis/pyproject.toml analysis acceptance
uv run --project analysis pyright --project analysis
uv run --project analysis pytest analysis/tests --cov=analysis/src --cov-branch --cov-config=analysis/pyproject.toml --cov-report=json:analysis/coverage.json && uv run --project analysis python -m tech_blog_wordcloud.ci.coverage_gate analysis/coverage.json
uv run --project analysis python -m tech_blog_wordcloud.ci.suppression
uv run --project analysis python -m tech_blog_wordcloud.ci.bun_cache
bun run --cwd web e2e:install
uv run --project analysis pytest acceptance -p no:cacheprovider || { [ "$?" -eq 5 ] && [ "${TECH_BLOG_WORDCLOUD_ACCEPTANCE_SANDBOX:-}" = 1 ]; }
```

Exit code 5 means that nothing was collected. The acceptance test skips itself when it runs inside its own sandbox, which sets `TECH_BLOG_WORDCLOUD_ACCEPTANCE_SANDBOX=1`, and only there does the command accept that; anywhere else an empty run fails.

The acceptance test reproduces the other jobs with every package registry closed, so that nothing is downloaded.
Bun names its cache folders after the registry host; the `bun_cache` command aliases the folders of the warm cache so that the closed registry finds them.
Run it after `bun install`, and again after the web dependencies change.
It creates symbolic links, which Windows allows only in Developer Mode.

`typescript` job:

```bash
bun run --cwd web format:check
bun run --cwd web lint
bun run --cwd web typecheck
bun run --cwd web test:coverage
bun run --cwd web e2e:install
bun run --cwd web e2e
```

`e2e:install` downloads the Chromium build that the locked Playwright needs, and does nothing when it is already there.
`e2e` builds the screens and the Worker, serves the screens on `127.0.0.1:47317` and answers the public API itself, so it needs no Worker and no network.

`markdown` job:

```bash
bun run --cwd web markdown
```

`workflows` job:

```bash
actionlint
uv run --project analysis zizmor --offline .github
status=0; grep -rnE 'zizmor:[[:blank:]]*ignore' .github || status=$?; [ "$status" -eq 1 ]
```

The last command forbids an inline ignore comment for zizmor, which would switch off the check that every external action is pinned. It succeeds only when grep finds none (exit code 1).

`secrets` job:

```bash
gitleaks git --log-opts="--diff-merges=first-parent origin/main..HEAD" --ignore-gitleaks-allow --redact --no-banner .
```

`acceptance-lock` job:

```bash
uv run --project analysis python -m tech_blog_wordcloud.ci.acceptance_lock
```

`mutation-python` job (it mutates only the `analysis/src` modules your branch changed):

```bash
uv run --project analysis python -m tech_blog_wordcloud.ci.mutation_python
```

`mutation-typescript` job (the command lists the `web/**/src` files your branch changed in `changed-web-sources.txt`):

```bash
uv run --project analysis python -m tech_blog_wordcloud.ci.changes stryker > changed-web-sources.txt
[ ! -s changed-web-sources.txt ] || bun run --cwd web mutation --mutate "$(cat changed-web-sources.txt)"
```

When the file is empty, nothing is mutated and the second command succeeds; otherwise Stryker runs on exactly the files listed.

<p align="right">(<a href="#top">back to top</a>)</p>

## Troubleshooting

| Symptom | Cause and fix |
| --- | --- |
| `mutmut` fails on Windows | mutmut does not run on Windows. Use Linux or WSL. |
| `git merge-base origin/main HEAD` fails | `origin/main` is missing. Run `git fetch origin main`. |
| `uv sync --locked` reports that the lockfile needs an update | Run `uv lock --project analysis` and commit `analysis/uv.lock`. |
| `bun install --frozen-lockfile` reports that the lockfile changed | Run `bun install --cwd web` and commit `web/bun.lock`. |

<p align="right">(<a href="#top">back to top</a>)</p>

## License

See [LICENSE](LICENSE).

<p align="right">(<a href="#top">back to top</a>)</p>
