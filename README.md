# Archie

An architecture-first programming language: you define components, their
responsibilities, dependencies and typed method contracts with natural-language
behavior; implementations are generated build artifacts.

- Language specification: [docs/language-spec.md](docs/language-spec.md)
- Roadmap: [docs/implementation-plan.md](docs/implementation-plan.md)
- Status: [docs/progress.md](docs/progress.md) — **v0.1.1** (after the v0.1.0 MVP): define
  components (with state, settings and interfaces), immutable dataclasses,
  enums, declared errors, Decimal/Date/DateTime/Duration values,
  compositions and declarative tests in the browser IDE; compile method
  implementations with an LLM (OpenAI) or the offline Demo provider,
  incrementally; run programs and tests in an isolated Docker sandbox.
- Architecture, trust boundaries and limitations: [docs/architecture.md](docs/architecture.md)
- Examples, one per version: [examples/README.md](examples/README.md)

## Requirements

- Python 3.13+ and [uv](https://docs.astral.sh/uv/)
- Node.js 20+ and npm
- Docker (Docker Desktop on macOS), running, to execute programs. The runtime
  image `python:3.13-slim` is pulled on first run.

## Quick start

```sh
cp .env.example .env    # optional: add an OpenAI key (see below)
./dev.sh                # installs dependencies, starts backend + frontend
```

Open http://localhost:5173 and create a project, or open an example: copy it
into the workspace first, e.g. `cp -R examples/v0.1.1-order-calculator workspace/`,
then pick it from the project menu. Ctrl+C stops
both servers. Ports: `ARCHIE_BACKEND_PORT` and `ARCHIE_FRONTEND_PORT`.

Without a key, the offline Demo provider is used: it implements only a few
fixed phrases (see below), enough for the simple examples.

### Manual start

Two terminals, from the repository root.

```sh
cd backend && uv sync
uv run uvicorn archie.api.app:create_app --factory --reload   # http://127.0.0.1:8000
```

```sh
cd frontend && npm install
npm run dev                                                   # http://localhost:5173
```

The dev server proxies `/api/*` to the backend. Projects are stored as JSON
in `workspace/` (override with `ARCHIE_WORKSPACE`; all settings are in
[.env.example](.env.example)). API docs: http://127.0.0.1:8000/docs.

> If your shell sets `UV_FROZEN=1`, that is fine: `backend/uv.lock` is committed.

### Docker Compose (optional)

```sh
docker compose up --build
```

The backend container starts sandbox containers through the host's Docker
socket (`/var/run/docker.sock`). **Access to that socket is equivalent to
root access on the host**: use Compose only on your own machine. Generated
programs run in the same restricted sandbox either way. `./dev.sh` is the
recommended way to start Archie.

### IDE shortcuts

| Shortcut | Action |
| --- | --- |
| ⌘S / Ctrl+S | Save |
| ⌘P / Ctrl+P | Quick open: components, dataclasses, interfaces, compositions, methods |
| ⌘/Ctrl+click a dependency | Open it |

## Tests and checks

| What | Command (from the directory) |
| --- | --- |
| Backend tests (Docker tests skip if Docker is not running) | `backend`: `uv run pytest` |
| Backend lint and format | `backend`: `uv run ruff check . && uv run ruff format --check .` |
| Frontend type check | `frontend`: `npm run typecheck` |
| Frontend component tests | `frontend`: `npm test` |
| Frontend production build | `frontend`: `npm run build` |
| Browser end-to-end tests (own backend, temp workspace, Demo provider) | `frontend`: `npx playwright install chromium` once, then `npm run test:e2e` |
| Generated API types up to date | `frontend`: `npm run check:api` |
| Real OpenAI smoke test (paid; optional) | `backend`: `ARCHIE_LLM_SMOKE_TEST=1 uv run --env-file ../.env pytest tests/test_llm.py tests/test_examples.py` |

Automated tests never call a paid API. The smoke test builds every LLM
example with your key, checks its `expected.json` runs and runs its tests.

## Troubleshooting

- **"Cannot reach the Archie backend"**: start it (`./dev.sh`), then Retry.
- **Run says "Runtime unavailable"**: start Docker (Docker Desktop on macOS).
- **Only the Demo provider is offered**: set `OPENAI_API_KEY` and
  `ARCHIE_OPENAI_MODEL` in `.env`, then restart the backend.
- **"Build … is damaged"**: a stored build changed on disk; build again.
- **"A build of … is already running"**: one build per project at a time;
  the IDE follows the running build.
- **Port in use**: `ARCHIE_BACKEND_PORT=8001 ARCHIE_FRONTEND_PORT=5174 ./dev.sh`.
- **Stale cache**: `workspace/.cache` can be deleted at any time.

## LLM provider (OpenAI)

Copy `.env.example` to `.env` in the repository root and set:

```sh
OPENAI_API_KEY=sk-...
ARCHIE_OPENAI_MODEL=<a model that supports structured outputs>
```

Restart the backend. The toolbar then offers a provider selector
(OpenAI / Demo) and, for OpenAI, a reasoning-effort selector (default from
`ARCHIE_OPENAI_REASONING_EFFORT`). All settings are listed with their
defaults in [.env.example](.env.example); the same `.env` is read by the
backend and the Vite dev server, and relative paths are relative to the
repository root. The key stays in the backend: it is never sent to the
browser or to generated programs, and it is removed from provider error
messages. Automated tests never call the API (see the smoke test above).

## Demo provider

The offline Demo provider needs no credentials. It generates real Python
only for these behavior descriptions, and reports a compilation error for
anything else:

- `Return the string "<text>".`
- `Return the supplied parameter.` (one parameter, same type as the return)
- `Return a friendly greeting using the supplied name.` (one String parameter)
- `Call <dependency>.<method> with the supplied <parameters> and return its result unchanged.`
  (delegates to a declared dependency, e.g. `Call greeter.greet with the supplied name and return its result unchanged.`)

## Frontend API types

Frontend types are generated from FastAPI's OpenAPI schema; never edit
`frontend/src/api/schema.ts` by hand. After changing backend models or
endpoints:

```sh
cd frontend
npm run generate:api   # writes openapi.json and src/api/schema.ts
```

`npm run check:api` regenerates and fails if the committed files are stale
(requires a git commit to diff against).

## Layout

```text
backend/src/archie/core/    models (Pydantic), ProjectStorage, Workspace
backend/src/archie/compiler/ provider interface, Demo provider, Python target, build store
backend/src/archie/runtime/ Docker runner
backend/src/archie/services/ validate / build / run orchestration
backend/src/archie/api/     FastAPI app, OpenAPI export
backend/tests/              pytest
frontend/src/               React + TypeScript IDE
frontend/src/api/           generated schema, typed client
frontend/e2e/               Playwright tests
examples/                   one example per version, e.g. v0.1.1-order-calculator (see examples/README.md)
dev.sh, compose.yaml        start Archie locally (compose: optional)
workspace/                  projects created in the IDE, builds in workspace/.builds (git-ignored)
```
