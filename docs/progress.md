# Archie progress

Resume point for future sessions. Update at the end of every milestone.

## Current status

**Layer 3 — Component composition (v0.0.3): implemented, awaiting user
testing.** Layers 1 and 2 are committed (`7f7d495`, `b6650e3`).
Next: Layer 4 (real LLM compilation). Do not start it until the user has
tested Layer 3.

## Layer 3 — done

Backend:
- `core/graph.py` — `DependencyGraph(project)`: `direct`, `reverse`,
  `transitive`, `reachable_from_root`, `missing` (edges to unknown IDs),
  `cycles()` (one path per cycle, deterministic), `construction_order()`
  (dependency-first, root closure only, ties by project order).
- `core/validation.py` — adds duplicate component IDs, missing dependencies,
  circular/self dependencies. The Layer 2 "dependencies unsupported" rule is
  gone. Duplicate aliases and alias/method collisions stay structural
  (Pydantic, rejected on save with 422).
- `compiler/provider.py` — `ImplementationRequest.dependencies:
  list[DependencyContract{alias, component_name, methods}]` (direct
  dependencies' public contracts only).
- `compiler/demo_provider.py` — new pattern `Call <alias>.<method> with the
  supplied <p1>[, <p2> and <pn>] and return its result [unchanged].`
  (case-insensitive keywords, case-sensitive identifiers; checks the alias,
  method, argument count/types and return type).
- `compiler/python_target.py` — emits `components/__init__.py`,
  `components/<module>.py` per reachable component and `archie_main.py`.
  Modules import dependencies as `from components import <m> as _c_<m>`;
  constructor injection `__init__(self, <alias>: _c_<m>.<Class>)` →
  `self.<alias>`. `construct()` instantiates in construction order, one
  shared instance per component. Extra Python checks: component names that
  are builtins, IDs mapping to the same module, keyword aliases, `_c_`
  parameter names.
- `BuildStore` supports nested file names (path-checked).
- API: `GET /projects/{id}/graph` → `{root_component, components: [{id, name,
  reachable, dependencies: [{alias, component_id, missing}], dependents:
  [{component_id, alias}]}], cycles, construction_order | null, diagnostics}`
  (saved project).
- `examples/hello-world/` Greeter description changed to the Demo-supported
  wording; the example now validates and compiles (spec §14).

Frontend:
- Sidebar: add component (name → suggested stable ID), "unused" badge for
  components unreachable from the root (from the graph).
- Component editor: delete component (not root; warns about users),
  Dependencies section (alias, target component, Open →, remove; missing
  targets flagged), "Used by" section from the backend graph ("as of last
  save" while there are unsaved edits).
- Breadcrumb trail of opened dependencies; sidebar click resets it.
- Graph is refetched on every load/save.

Verification (2026-11-29): backend 102 pytest tests pass (incl. Docker:
composed greeting, diamond dependency shares one instance); ruff clean;
frontend typecheck, 12 Vitest tests, build and 5 Playwright e2e tests pass
(Layer 3 demo: build/run `Hello, Archie!`, navigate, cycle blocks build).

## Layer 2 — done

Backend:
- `core/diagnostics.py` — `Diagnostic {severity, code, message, component_id,
  method}`.
- `core/validation.py` — semantic checks: duplicate component names, blank
  responsibilities/behaviors, missing root, missing entry method, root
  dependencies (unsupported until Layer 3).
- `compiler/provider.py` — `ImplementationProvider` protocol:
  `implement(ImplementationRequest{target, component, method}) ->
  Implementation{body, imports}`; raises `UnsupportedBehaviorError`.
- `compiler/demo_provider.py` — `DemoImplementationProvider` (`name="demo"`).
  Recognizes exactly: `Return the string "<text>".`, `Return the supplied
  parameter.`, `Return a (friendly) greeting using the supplied name.`
  (case/whitespace/trailing period/curly quotes normalized). Checks the
  signature fits; rejects everything else.
- `compiler/python_target.py` — Python keyword/reserved-name checks;
  deterministic generation of `<component_id>.py` (class, typed signatures,
  descriptions as comments, provider bodies) and `archie_main.py` (reads JSON
  args from stdin, calls the entry method, checks the return type, prints a
  `__ARCHIE_RESULT__{json}` envelope after program output).
- `compiler/builds.py` — `BuildStore`: `<workspace>/.builds/<uuid hex>/`
  `manifest.json` + `src/`. Only successful builds are stored; builds are
  never overwritten (override root with `ARCHIE_BUILDS`).
- `runtime/docker.py` — `DockerRunner`: `docker run --rm --network none
  --user 65534:65534 --read-only --cap-drop ALL --security-opt
  no-new-privileges --memory 128m --cpus 1 --pids-limit 64 --tmpfs /tmp`,
  source bind-mounted read-only, no host env. Timeout (default 10 s,
  `ARCHIE_RUN_TIMEOUT`) kills the container. Image `python:3.13-slim`
  (`ARCHIE_RUNTIME_IMAGE`), pulled on first use. Output capped at 64 KB.
  `RunResult {status: success|error|timeout|unavailable, value, error, stdout,
  stderr, exit_code, duration_ms}`.
- `services/builds.py` — validate (language + Python target checks), build,
  argument type checks, run.
- API: `GET /provider`, `POST /projects/{id}/validate`,
  `POST /projects/{id}/build` (→ `{success, diagnostics, build}`; HTTP 200 even
  when the build fails), `GET /builds/{id}`, `POST /builds/{id}/run`
  (`{arguments}`; bad arguments → 422).

Frontend:
- Toolbar: Validate, Build, "Provider: Demo" badge. Validate/Build save
  unsaved edits first (they operate on saved source).
- `src/BuildPanel.tsx` (right panel): build/validation status and
  diagnostics; Run section with inputs derived from the build's entry
  parameters (text, number, checkbox); run result, stdout, stderr, duration;
  read-only generated Python with file tabs.

Verification (2026-11-29, Docker 29.9.3): backend 79 pytest tests pass,
including real Docker tests (hello world, greeting, no network, read-only
filesystem, uid 65534, no host env, return-type enforcement, timeout); ruff
clean; frontend typecheck, 8 Vitest tests, build, and 4 Playwright e2e tests
(the Layer 2 demo runs in Docker) pass. Docker tests skip if Docker is absent.

## Layer 1 — done

Backend (`backend/src/archie`):
- `core/models.py` — existing Pydantic models, unchanged except: component and
  method `description` may be blank (default `""`) so drafts can be saved; and
  `json_schema_serialization_defaults_required` so response schemas mark
  defaulted fields as always present.
- `core/storage.py` — `ProjectStorage`: `archie.json` + `components/<id>.json`,
  2-space indented JSON, atomic writes (temp file + `os.replace`), removes files
  of deleted components, rejects duplicate component IDs.
- `core/workspace.py` — `Workspace`: one directory per project; project ID =
  directory name (slug of the project name, `-2`, `-3`… on collision). IDs must
  match `^[a-z0-9]+(-[a-z0-9]+)*$` (≤64 chars) and resolve directly inside the
  workspace root. New projects contain a root `application` component with no
  methods, `entry_method = "run"`.
- `api/app.py` — `create_app(workspace_root)` factory. Endpoints:
  `GET /projects` → `[{id, name}]`; `POST /projects {name}` → 201 `{id, project}`;
  `GET /projects/{id}` → `{id, project}`; `PUT /projects/{id}` (body = Project)
  → `{id, project}`. Unknown/unsafe IDs → 404; invalid projects → 422 (Pydantic
  errors) and nothing is written. Workspace: `ARCHIE_WORKSPACE`, default
  `<repo>/workspace`.
- `api/export_openapi.py` — prints the OpenAPI schema (for frontend codegen).

Frontend (`frontend/`, Vite + React 19 + strict TypeScript):
- `src/api/schema.ts` — generated by `openapi-typescript` from `openapi.json`
  (`npm run generate:api`). `src/api/types.ts` only aliases generated types.
- `src/api/client.ts` — fetch client, base `/api` (Vite proxy strips it),
  formats FastAPI 422 details as `path: message`.
- `src/App.tsx` — toolbar (project selector, new project, save, saved/unsaved
  status), notices, component sidebar, editor. Open project is kept in the URL
  hash so a refresh reopens it; warns before discarding unsaved changes.
- `src/ComponentEditor.tsx` — component name/responsibility; methods (add,
  delete, name, return type, behavior); parameters (add, delete, name, type).
- Tests: `src/App.test.tsx` (Vitest + Testing Library, fake fetch),
  `e2e/layer1.spec.ts` (Playwright, real backend + temp workspace).

Verification (2026-11-29): backend 33 pytest tests pass, ruff clean; frontend
typecheck, 4 Vitest tests, production build and 2 Playwright e2e tests pass.
The e2e test performs the Layer 1 demonstration (Hello World, `run() → String`,
save, reload, verify).

## Decisions and deviations

- **TypeScript instead of plain JavaScript.** The plan says plain JS / no TS;
  the user explicitly requested React + TypeScript, strict config, and types
  generated from OpenAPI. User instruction wins.
- **TypeScript pinned to 5.x** because `openapi-typescript` 7 requires the TS 5
  compiler API (TS 7 is incompatible).
- **Playwright** added for browser e2e tests (user request).
- **Blank descriptions allowed in source** (spec §14). Layer 2 semantic
  validation must reject blank descriptions before building.
- **Backend is authoritative.** The frontend does no validation; it shows the
  backend's 422 errors. Only UX hint: parameter type selector omits Void.
- **Vite proxy instead of CORS.** Backend paths match the plan (`/projects`);
  the browser calls `/api/projects`.
- Tests moved from `backend/src/archie/core/tests/` to `backend/tests/`.
- `examples/hello-world/` (two components) is unchanged and still loads; it is
  not in the workspace. It becomes relevant in Layer 3.

## Known limitations

- "Used by" and the "unused" badge reflect the last saved project.
- Deleting a component leaves dangling references in other components;
  validation reports them as missing dependencies.
- The build panel shows the last build of this browser session; build
  history and staleness markers arrive in Layer 5.
- Runs are synchronous HTTP requests (first run may pull the Docker image,
  which can take a while).

- Last write wins; no concurrent-edit detection.
- No project rename-of-ID or deletion endpoints (not required yet).
- Pytest warns that Starlette's TestClient prefers `httpx2`; harmless.
