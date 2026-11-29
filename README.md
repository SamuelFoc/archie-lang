# Archie

An architecture-first programming language: you define components, their
responsibilities, dependencies and typed method contracts with natural-language
behavior; implementations are generated build artifacts.

- Language specification: [docs/language-spec.md](docs/language-spec.md)
- Roadmap: [docs/implementation-plan.md](docs/implementation-plan.md)
- Status: [docs/progress.md](docs/progress.md) — currently **v0.0.1 (Layer 1)**:
  create, edit, save and reopen projects in a browser IDE. No compilation yet.

## Requirements

- Python 3.13+ and [uv](https://docs.astral.sh/uv/)
- Node.js 20+ and npm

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
# Backend: storage, workspace and API tests, lint, format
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
backend/src/archie/api/     FastAPI app, OpenAPI export
backend/tests/              pytest
frontend/src/               React + TypeScript IDE
frontend/src/api/           generated schema, typed client
frontend/e2e/               Playwright tests
examples/hello-world/       example project (two components)
workspace/                  projects created in the IDE (git-ignored)
```
