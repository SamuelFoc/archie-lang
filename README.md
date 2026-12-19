# Archie

An architecture-first programming language: you define components, their
responsibilities, dependencies and typed method contracts with natural-language
behavior; implementations are generated build artifacts.

- Language specification: [docs/language-spec.md](docs/language-spec.md)
- Roadmap: [docs/implementation-plan.md](docs/implementation-plan.md)
- Status: [docs/progress.md](docs/progress.md) — currently **v0.0.9 (Layer 9)**, with declarative tests and incremental compilation:
  compose programs from components (with state, settings and interfaces),
  immutable dataclasses and a composition that wires implementations, in the
  browser IDE, compile method implementations with an LLM (OpenAI) or the offline
  Demo provider, and run them in an isolated Docker container.

## Requirements

- Python 3.13+ and [uv](https://docs.astral.sh/uv/)
- Node.js 20+ and npm
- Docker (Docker Desktop on macOS), running, to execute programs. The runtime
  image `python:3.13-slim` is pulled on first run.

## Start Archie locally

Two terminals, from the repository root.

Backend (FastAPI on http://127.0.0.1:8000):

```sh
cd backend
uv sync
uv run uvicorn archie.api.app:create_app --factory --reload
```

Frontend (Vite on http://localhost:5173):

```sh
cd frontend
npm install
npm run dev
```

Open http://localhost:5173. The dev server proxies `/api/*` to the backend.
Projects are stored as JSON in `workspace/` (override with `ARCHIE_WORKSPACE`;
see [.env.example](.env.example)). API docs: http://127.0.0.1:8000/docs.

> If your shell sets `UV_FROZEN=1`, that is fine: `backend/uv.lock` is committed.

## Tests and checks

```sh
# Backend: storage, API, compiler and runtime tests, lint, format
# (Docker tests are skipped when Docker is not running)
cd backend
uv run pytest
uv run ruff check . && uv run ruff format --check .

# Frontend: type check, component tests, production build
cd frontend
npm run typecheck
npm test
npm run build

# Browser end-to-end tests (starts its own backend + frontend, temp workspace)
npx playwright install chromium   # first time only
npm run test:e2e
```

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
browser or to generated programs. Automated tests never call the API; an
opt-in smoke test exists:

```sh
cd backend
ARCHIE_LLM_SMOKE_TEST=1 uv run --env-file ../.env pytest tests/test_llm.py
```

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
examples/                   one example per version, e.g. v0.0.5-money (see examples/README.md)
workspace/                  projects created in the IDE, builds in workspace/.builds (git-ignored)
```
