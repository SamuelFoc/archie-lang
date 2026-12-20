# Archie progress

Resume point for future sessions. Update at the end of every milestone.

## Current status

**Layer 12 — vocabulary of real apps (v0.1.1): implemented, not
committed.** Layers 10–11 are committed (`0c5c969`, not pushed). Next:
[implementation-plan-2.md](implementation-plan-2.md), Layer 13. Open
proposals (not built): tests of unreachable components (e.g. EuroFormatter
in the testing build of v0.1.0-expense-report is skipped); default values /
omittable parameters; `T?`; factories returning `List[Self]`; one-line
`instance x: Iface = C(...)`; per-dependency bindings; interface contract
tests; stateful call sequences in tests; narrower cache keys; Duration with
months/years; non-UTC DateTime. Do not start until the user asks.

## Layer 12 — done

Decisions (agreed with the user): Date/DateTime/Duration are ISO strings
typed by context; Decimal is a JSON string, a literal number read exactly
from the source; enum literals `OrderStatus.paid`; undeclared errors are
enforced at run time by method wrappers (`UndeclaredError`, an internal
error) and statically for `raise`; constraint violations raise the built-in
`InvalidValue`, declared everywhere; Duration is limited to D/H/M/S.

Verification (2026-12-20): backend 358 pytest tests pass (Docker: declared
failure envelope, expected-error tests, undeclared error → internal error,
`__post_init__` bounds, order example reference implementation); ruff
clean; frontend tsc and 72 Vitest tests pass. Example
`v0.1.1-order-calculator` (LLM; also in `workspace/`). **Not verified: the
example with the real OpenAI provider** (opt-in `ARCHIE_LLM_SMOKE_TEST`).

## Layer 11 — done

Decisions (user approved the defaults): a second build of a project is
rejected with 409 (the IDE follows the running one); builds store their
source; Compose included with a Docker-socket warning.

Reliability:
- `JobManager` holds one build slot per project (`BuildInProgressError` →
  409 `{detail, job_id}`; sync builds use `jobs.exclusive`).
- `BuildStore.create(files, source=…)` writes `source.json`;
  `GET /builds/{id}/source`; `BuildStore.verify(build)` (changed, missing or
  added files → `BuildCorruptedError` → 409) before `run` and `run_tests`.
- OpenAI errors: timeouts, truncation, content filter, permission, bad
  request; `redact()` removes the key (and `sk-…`/Bearer tokens) from
  provider errors. Tests search job events, responses and every stored file
  for an injected key.
- Docker tests for memory, process and output limits.
- `docs/architecture.md`: pipeline, trust boundaries, sandbox, concurrency,
  limitations.

IDE:
- Problems: clickable diagnostics (open the item, scroll to the method),
  Problems tab in the bottom panel (opens on failed validation/build; the
  sidebar shows a count link), ✕/! markers in the tree.
- Quick open (⌘P / Ctrl+P, toolbar Search): fuzzy search over items and
  methods (`references.ts`: `search`, `matchScore`).
- "Used by" under every editor (`usedBy`: dependents, implementers,
  bindings, instances, type uses incl. nested types).
- Unsaved markers per item (`changedItems` vs the saved source; aria
  "Modified" — not "Unsaved…", which would match "Save" in tests).
- Build history entries show date, provider, statistics and composition;
  "N items changed since this build" from the build's stored source.
- Build console: failed methods open their component; copy buttons.
- Methods: move up/down, duplicate (hover toolbar); deleting a method with
  tests asks first. Entry method follows moves.
- Offline banner with Retry; "Loading project…".

Developer experience: `./dev.sh` (both servers, ports via
`ARCHIE_BACKEND_PORT`/`ARCHIE_FRONTEND_PORT`, bash 3.2 compatible),
`compose.yaml` + `docker/backend.Dockerfile` (repo mounted at the same
path, since sandbox mounts are resolved by the host daemon), README quick
start, test table and troubleshooting; `.env.example` gains `ARCHIE_CACHE`
and ports.

E2E: `e2e/workflow.spec.ts` automates the roadmap's 12 steps with the Demo
provider (incl. save/reload, quick open, used by, incremental "1 generated ·
1 cached"). The opt-in real-provider test now also runs each LLM example's
tests.

Example `v0.1.0-expense-report` (LLM; also in `workspace/`): `Expense.parse
→ Optional[Expense]`, `ExpenseSummary` with `Map[String, Integer]` and
`Optional[Expense]`, interface `MoneyFormatter` (Euro in default, Plain in
`testing`), 14 tests. `test_expense_example.py` checks it with a reference
implementation in Docker.

Verification (2026-12-20): backend 346 pytest tests pass; ruff check and
format check clean; frontend typecheck, 67 Vitest and 17 Playwright tests
pass; production build OK. `./dev.sh` verified (start, and stopping both
when one exits; Vite refuses a second dev server of the same checkout while
another runs). Compose verified on spare ports: backend, proxy and a
sandboxed run through the host socket. Not verified with real OpenAI.

## Layer 10 — done

Lists of dataclasses and nested collections already existed (Layers 5–7),
so the layer adds `Optional[T]` and the TextAnalyzer demonstration.
Decisions (user approved): `Optional[T]` syntax; Optional means "may be
None", not "may be omitted"; factories may return `Optional[Self]`.

- Types: `OptionalOf`; `breaks_containment` (List, Map, Optional) replaces
  `is_list` for dataclass cycles; `is_collection` for in-place mutation
  checks. Errors for `Optional[Void]` and nested Optional.
- Literals: `None` only for Optional types. Validation: factory return
  `X` or `Optional[X]`; tests check Optional expectations.
- Python target: `T | None`; generated `decode`/`conforms` handle
  `T | None` (`optional_item`); `python_literal` renders `None`. Run
  boundary (`check_arguments`) accepts `null` only for Optional. Prompt v8.
- IDE: Optional[...] in type pickers; new tests prefill `None`; Run panel
  "None" toggle for Optional scalars, `null` in JSON templates for Optional
  fields.
- Cache: changing any dataclass changes the keys of methods whose context
  includes it (all dataclasses are in every context: conservative).

Example `v0.0.10-text-analyzer` (LLM; also in `workspace/`): WordCounter,
TextAnalyzer → TextReport (`longestWord: Optional[String]`),
ReportFormatter, Application. A reference implementation in
`test_optional.py` passes its 8 tests and `expected.json` runs in Docker.

Verification (2026-12-19): backend 324 pytest tests pass (Docker: null in
and out, nested Optional dataclasses, None results for required types
rejected, tests expecting None); ruff check and format check clean;
frontend typecheck, 51 Vitest and 16 Playwright tests pass (Layer 10 e2e:
Optional field and parameter, tests with None, null run input and result);
production build OK. Not verified with real OpenAI.

## Layer 9 — done

Decisions (user approved the recommended defaults): tests on component
methods and dataclass factories/methods; Python-style literals; tests run
with `testing` if it exists (choosable); tests are LLM examples (part of the
cache key); Floats within 1e-9; fresh objects per test; private methods
testable; automatic binding when exactly one implementation exists.

Backend:
- Models: `MethodTest{name, arguments, expected, receiver}` on
  `Method.tests`; `Project.compositions` (named, `compositions/<name>.json`)
  next to `composition` (= "default"); `composition_named`,
  `composition_names`.
- `Resolver(project, composition)` with `automatic_binding`;
  `DependencyGraph(project, composition)`; `validate_project(project,
  composition)` checks every composition (messages prefixed "In the X
  composition:") and tests (`invalid_test`).
- Compiler: `plan_requests/compile_project/assemble(..., composition)`;
  `archie_test_main.py` (NODES table of constructors, `instantiate`, typed
  decode via `typing.get_type_hints`); `method_signatures`. Manifest:
  `composition`, `method_signatures`. Prompt v7 `_examples`.
- `services/testing.py`: `run_tests` (scope, out-of-date skips, one
  container, `values_equal`); API `POST /builds/{id}/test`; `BuildIn.composition`.
- `DockerRunner.run(..., entry=...)`.

Frontend: `Tests.tsx` (test rows, inline ✓/✗/skipped/error via
`TestResultsContext`), ✓+ on methods; Test button (build with the test
composition, then run tests); Run panel tabs Run/Tests with the report;
compositions in the tree (`⚙ Composition`, `⚙ Composition testing`, ⚙+),
`CompositionEditor name`, automatic bindings shown greyed; settings "Build
with" / "Test with". Run inputs survive switching builds.

Example `v0.0.9-word-counter` (LLM; also in `workspace/`) with the roadmap's
tests.

Verification (2026-12-19): backend 296 pytest tests pass (Docker: passing,
failing, error and out-of-date tests, dataclass tests, compositions); ruff
check clean; frontend typecheck, 50 Vitest and 15 Playwright tests pass
(Layer 9 e2e: add test, pass, fail with actual value, testing composition).
Not verified with real OpenAI. Note: the environment disallows running the
ruff formatter, so new code is hand-formatted.

## Layer 8 — done

Backend:
- `compiler/cache.py`: `cache_key(request, provider)` = SHA-256 of
  `build_input(request)` (the provider's full context) + instructions hash,
  target, allowed imports, factory flag, provider/model/effort,
  `COMPILER_VERSION` ("0.0.8"), `PROMPT_VERSION`. `ImplementationCache`
  stores validated bodies at `<cache>/implementations/<ab>/<key>.json`
  (atomic writes, corrupt entries ignored). Default `workspace/.cache`
  (`ARCHIE_CACHE`), shared by all projects.
- `generation.generate(..., cache, regenerate)`: cache hit → re-checked with
  `check_implementation` → `method_cached` event; misses generate and store
  only passing implementations; `generation_finished` event with totals.
- Manifests: `source_hash` (`core/storage.source_hash`, folders excluded),
  `file_hashes`, `method_keys`, `statistics{generated, cached,
  provider_calls, failed, duration_ms}`, `compiler_version`,
  `prompt_version`. `BuildStore.list(project_id)`.
- API: `BuildIn.regenerate`, `GET /projects/{id}/builds` (newest first),
  `ProjectOut.source_hash`.

Frontend: console shows cached methods and totals; settings checkbox
"Regenerate all methods"; Run panel: "out of date" badge (unsaved edits or
saved hash ≠ build's), build picker for previous builds, build statistics.

Example `v0.0.8-greetings` (Demo provider; also in `workspace/`): build twice
→ second build 0 generated / 4 cached.

Verification (2026-11-29): backend 263 pytest tests pass (13 incremental:
identical rebuilds, affected contexts, interfaces shield consumers,
metadata ignored, provider config in keys, regenerate, invalid/corrupt
entries, failures not cached, manifests, API); ruff clean; frontend 46
Vitest and 13 Playwright tests pass (Layer 8 e2e: 2→0 generated, stale
marker, 1 generated/1 cached after an edit, previous build runs).

## Layer 7 — done

Decided with the user (2026-11-29): `component X: Iface` (colon, like
`name: Type`; no inheritance), keyword `setting` (read-only, defaults
overridable per instance), composition in its own `composition.json` (one
now; several named compositions later), `bind Iface → target`,
`instance name = Component(setting=value)`, map bindings
`Map[String, Iface]` for per-call strategy selection. External databases/
APIs ("capabilities") come later with long-lived programs.

Backend:
- Models: `Interface`, `SettingField`, `Component.implements/settings`,
  `Dependency.target` (legacy `component_id` read), `Composition{instances,
  bindings}`, `Instance`, `Binding`; storage `interfaces/`, `composition.json`
  (written only when non-empty).
- `core/composition.py`: `Resolver` (targets → nodes: default instances and
  named instances; bindings; maps), `construction_order(root)`.
- `core/graph.py` resolves edges through the composition (cycles and
  reachability per component); `problems` explains missing edges.
- Validation: see spec §14 v0.0.7.
- Compiler: `DependencyContract.kind` (component|interface|map),
  `dependency_specs`, `render_interfaces`, settings as keyword-only
  parameters, `_construction` builds `construct()` per node. Prompt v6 lists
  settings and explains interface/map dependencies. Checks: settings are
  read-only; map dependencies allow dict methods.
- API graph endpoint reports resolved dependencies.

Frontend:
- Project tree: interfaces (I, purple), `I+` action, "⚙ Composition" entry.
- `InterfaceEditor.tsx`; component header `: Iface, …` (`Implements`);
  `setting` lines (`Settings`, shared with `State`); dependency picker offers
  components, interfaces, instances and maps; `CompositionEditor.tsx`
  (instances with per-setting overrides, bindings, map entries).

Example `v0.0.7-checkout` (LLM; also copied to `workspace/`): Order,
DiscountPolicy, NoDiscount, PercentDiscount(percent), Checkout(taxPercent),
`instance summerSale = PercentDiscount(percent=20)`, `bind DiscountPolicy →
summerSale`; `run(100)` → 96.8.

Verification (2026-11-29): backend 250 pytest tests pass (Docker: switching
a binding changes the result with the Demo provider; checkout example and a
map binding via scripted providers); ruff clean; frontend typecheck, 45
Vitest and 12 Playwright tests pass (Layer 7 e2e builds, runs, rebinds and
reruns). **Not verified with real OpenAI.**

UI follow-ups after Layer 6 (2026-11-29): Provider/Reasoning moved into a
settings popover (`SettingsMenu.tsx`, gear icon); the sidebar is one
project tree (`ProjectTree.tsx`, `folders.ts`) with folders containing both
components (C) and dataclasses (D): drag to move, ▸/▾ to fold, double-click
to rename, ✕ removes a folder (contents move up). Storage: `folder` on items,
`folders` in `archie.json`; organization only.

## Layer 6 — done

Backend:
- `core/types.py`: `Map[String, V]` (`MapOf`); keys String only.
- `core/literals.py`: `check_literal(text, type, dataclasses)` parses
  Python-style literals with `ast` (no calls except dataclass construction
  with keyword literals) and returns JSON data.
- Models: `Component.state: list[StateField{name, type, initial,
  description}]`, `Method.uses: list[StateUse{name, writes}]`; names unique
  across state/dependencies/methods.
- Validation: `invalid_initial_value`, `unknown_state`, `state_in_dataclass`.
- Compiler: state set in `__init__` (`python_literal`), `self._archie_lock =
  threading.RLock()`, wrapper per state-using method (lock; snapshot and
  restore of replaced fields on failure) around `_archie_<method>` holding
  the provider body; dict support in entry `decode`/`conforms`/`encode`;
  `_archie` prefix reserved. Prompt v5 lists state and the method's access.
  Checks: `_state_problems` in `compiler/checks.py`.
- Runtime argument checks handle maps.

Frontend:
- `State.tsx`: `state name : Type = initial` rows (empty-row pattern).
- `Methods.tsx` `Uses`: `uses carts, *items` on component methods (pick
  state, click to toggle `*`, ✕ to remove).
- Type pickers offer `Map[String, …]`; JSON inputs/templates handle maps.

Example `v0.0.6-cart` (LLM): Purchase/Cart dataclasses, CartService with
`state carts: Map[String, Cart] = {}`; expected `{"ann": 2.0, "bob": 2.0}`.

Verification (2026-11-29): backend 222 pytest tests pass (Docker: the cart
example via a scripted provider; a failing `addThenFail` leaves state
unchanged); ruff clean; frontend typecheck, 29 Vitest and 8 Playwright tests
pass. **Not verified with real OpenAI** (cart example; needs the user's key).

## Layer 5 — done

Backend:
- `core/types.py` — type references: `String|Integer|Float|Boolean|Void`,
  dataclass ID, `List[T]`; `parse`, `normalize`, `dataclass_ids`, `display`.
  `Parameter.type`, `Method.returns`, `DataclassField.type` are `TypeRef`
  strings (normalized); `ArchieType` remains the built-in enum.
- `core/models.py` — `Dataclass{id, name, description, fields,
  constructors, methods}`, `DataclassField{name, type, description}`;
  `Project.dataclasses` (default empty). Storage: `dataclasses/<id>.json`
  (directory only when needed).
- `core/validation.py` — IDs unique across components+dataclasses; names
  unique incl. built-ins; `unknown_type` (with hint when a component is used
  as a type); `constructor_return`; `recursive_dataclass` (direct fields);
  blank descriptions.
- Compiler: `plan_requests` adds dataclass constructors/methods
  (`ImplementationRequest.constructor`, `.dataclasses`); checks know
  `cls`, fields and immutability; `python_target` emits `archie_values.py`,
  `from archie_values import …` in components, entry point with
  `PARAMETERS`/`RETURNS` and generic `decode`/`conforms`/`encode`. Prompt
  version 3 includes all dataclass definitions.
- Builds: manifest `dataclasses: [DataclassShape{id, name, fields}]`; run
  arguments are checked recursively (`services/builds._convert`).
- API: `GET /language` (built-in types, return-only types) so the IDE
  needs no hard-coded language facts.

Frontend:
- Sidebar "Dataclasses" list + add; `DataclassEditor`: `dataclass Name`,
  description, `field name: Type` rows (empty-row pattern), `factory`
  rows (return fixed to the dataclass), `method` rows.
- Follow-up review (2026-11-29): `constructors` → `factories` everywhere
  (legacy key still accepted); factories return only their own dataclass
  (maybe `Optional`/`List` of it later); `requires` is a per-line keyword.
- Entry point (decided 2026-11-29): `entry` modifier on one public
  component method; ▶ (hover) makes a method the entry and its component the
  root (`App.makeEntry`); renames are followed and the first method added to
  a root without entry becomes it (`App.updateComponent`); the private toggle
  is disabled on the entry method. Storage unchanged (`root_component`,
  `entry_method`). One entry point per project; named entries deferred.
- `Methods` generalized (`kind`, `fixedReturn`, `dataclasses`);
  `typeOptions` (built-ins, dataclasses, `List[...]`; IDs stored, names
  shown); `displayType`.
- Build panel: dataclass/List arguments as JSON with a template from the
  manifest; structured results pretty-printed.

Verification (2026-11-29): backend 167 pytest tests pass (Docker: Money sum
"19.99 EUR" + "0.01 EUR" → "20.00 EUR" via a scripted provider; dataclass
JSON round trip via the Demo provider; dataclass return-type check); ruff
clean; frontend typecheck, 25 Vitest tests and 7 Playwright tests pass.
**Not verified: the Layer 5 Money demo with the real OpenAI provider** —
needs the user's key (Demo cannot implement dataclass behavior).

## Roadmap notes

Part 2 of the roadmap (after v0.1.0) is in `docs/implementation-plan-2.md`
(Layers 12–18: vocabulary of real apps, capabilities, storage, long-lived
programs, HTTP APIs, external services, production readiness).


Restructured with the user on 2026-11-29 (`implementation-plan.md` updated):

| Layer | Version | Content |
| --- | --- | --- |
| 1–4 | v0.0.1–v0.0.4 | Done |
| 5 | v0.0.5 | **Dataclasses** (+ `List[T]`) |
| 6 | v0.0.6 | **Component state** |
| 7 | v0.0.7 | **Interfaces and configuration** (bindings = composition root) |
| 8 | v0.0.8 | Incremental compilation (was Layer 5) |
| 9 | v0.0.9 | Declarative method testing (was Layer 6) |
| 10 | v0.0.10 | Richer capabilities: Optional types etc. (was Layer 7; records → dataclasses) |
| 11 | v0.1.0 | MVP stabilization (was Layer 8) |
| 12 | v0.1.1 | Decimal/Date/DateTime/Duration, enums, constraints, declared errors |

Decisions behind it:

- Two kinds of class. **Component** = unit of behavior, one instance per run,
  wired by the compiler, in the dependency graph. **Dataclass** = immutable
  value, created freely at run time, a type (not in the graph); has fields,
  `constructor`s (the "from_something" factories, returning the dataclass)
  and methods returning new values; cannot require components. The user
  chose the name "dataclass"; "component" is kept (not "service": implies
  networked/stateless, and renaming is costly).
- No class/static methods on components: every component method already
  behaves like one (no instance data) and construction belongs to the
  compiler. Value factories are dataclass constructors.
- Component state is explicit and declared; no user-written constructors.
- Interfaces + declared configuration + project-level bindings follow the
  Go/Rust/C# practice (interfaces, config as data, one composition root).
- Inheritance stays out of scope.
- Long-lived programs (servers, interactive tools; a future layer) must be
  supported well. Hence, decided 2026-11-29 for Layer 6: component state is
  immutable values replaced by methods (no in-place edits); methods declare
  `uses x` / `uses *x`; transactional updates; one call at a time per
  component (actor semantics); one instance per component, with named
  instances in Layer 7; the `entry` modifier will grow into several named
  entry points; state is JSON-serializable so it can be persisted later.
- Incremental compilation comes after these so its cache keys cover
  dataclass definitions, state, interface contracts and configuration.

Private methods (done, 2026-11-29): `Method.visibility` (`public` default /
`private`), validation `private_entry_method`, private methods excluded from
dependency contracts (LLM context and checks), marked "(private)" in the
component's own prompt (`PROMPT_VERSION` 2). IDE: click the `method` keyword
to toggle `private method`.

UI direction (in progress): the component editor reads like a class
definition in one card — inline title, responsibility as a comment,
`requires` / (`state`) / `methods` / `used by` sections.

## Layer 4 — done

Backend:
- `compiler/provider.py` — `ImplementationProvider` now has `name`, `label`,
  `model`. `ImplementationRequest` adds `allowed_imports`, `previous` and
  `problems` (repair context). New `ProviderError` (not retried) besides
  `UnsupportedBehaviorError` (spec must change; not retried).
- `compiler/checks.py` — AST checks on generated bodies (see spec §14 v0.0.4)
  and `ALLOWED_IMPORTS`. Applied to every provider, including Demo. Not a
  security boundary; Docker isolation remains mandatory.
- `compiler/generation.py` — per-method generation with check → repair loop
  (`ARCHIE_MAX_ATTEMPTS`, default 3), parallel workers
  (`ARCHIE_GENERATION_WORKERS`, default 4) and events: `generation_started`,
  `method_started`, `method_repair`, `method_completed`, `method_failed`.
- `compiler/python_target.py` split into `plan_requests` (one request per
  reachable method, only direct dependency contracts), `generate`,
  `assemble`/`render_component` (deterministic).
- `llm/prompt.py` — instructions and per-method context (`PROMPT_VERSION`).
- `llm/openai_provider.py` — `OpenAIImplementationProvider`: Responses API
  `responses.parse` with structured output `GeneratedMethod{body, imports,
  problem}`, `store=False`; OpenAI errors mapped to readable
  `ProviderError`s. A completion function can be injected (tests).
- `config.py` — loads repo-root `.env` (no override); providers: Demo always,
  OpenAI when `OPENAI_API_KEY` and `ARCHIE_OPENAI_MODEL` are set; default
  `ARCHIE_PROVIDER` or openai-if-configured. No default model on purpose.
- `services/jobs.py` — in-memory background build jobs with event logs.
- API: `GET /providers` (replaces `/provider`; never returns secrets),
  `POST /projects/{id}/builds {provider?}` → 202 job (source snapshot taken
  at start), `GET /jobs/{id}`, `GET /jobs/{id}/events` (SSE, supports
  `Last-Event-ID`, ends with an `end` event carrying the job). Synchronous
  `POST /projects/{id}/build` kept. Build manifests record `model` and
  `provider_calls`.

Frontend:
- Provider selector when several providers are configured (badge otherwise).
- Build uses a job + `EventSource`; `src/buildConsole.ts` folds events into
  per-method status (waiting / generating / done / failed), repair attempts
  with the rejected problems, provider errors, totals.

Configuration follow-up: `ARCHIE_OPENAI_REASONING_EFFORT` (none … max; empty =
model default) plus a per-build "Reasoning" selector (`BuildIn.reasoning_effort`,
recorded in the manifest and build console; rejected for providers without
support). Relative `ARCHIE_WORKSPACE`/`ARCHIE_BUILDS` resolve from the repo
root. The Vite dev server reads `ARCHIE_*` from the root `.env` (nothing is
exposed to browser code). `ARCHIE_LOAD_DOTENV=0` disables `.env` loading
(Playwright uses it). `.env.example` lists every setting with its default.

Tests never make paid calls: an autouse fixture ignores `.env` and strips
`OPENAI_*`/`ARCHIE_*`; Playwright forces `ARCHIE_PROVIDER=demo`. Opt-in real
smoke test: `ARCHIE_LLM_SMOKE_TEST=1` (WordCounter → 3, run in Docker).

Verification (2026-11-29): backend 132 pytest tests pass (1 skipped: real
LLM smoke test); ruff clean; frontend typecheck, 14 Vitest tests, build and
6 Playwright tests pass. **Not verified: real OpenAI compilation (no
credentials in this environment)** — the Layer 4 browser demo (WordCounter)
must be run by the user.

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
- `examples/v0.0.3-greeter/` (then `hello-world`) Greeter description changed to the Demo-supported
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
- Examples: one per version, `examples/v<version>-<name>/` with
  `expected.json` (`provider` demo|llm, `runs`). `tests/test_examples.py`
  validates all, runs Demo ones in Docker, LLM ones only with
  `ARCHIE_LLM_SMOKE_TEST=1`. The old `examples/hello-world` is now
  `v0.0.3-greeter`. **Add a new example with every version.**

## Known limitations

- "Used by" and the "unused" badge reflect the last saved project.
- Deleting a component leaves dangling references in other components;
  validation reports them as missing dependencies.
- The build panel shows the last build of this browser session; build
  history and staleness markers arrive in Layer 8 (incremental compilation).
- Build jobs live in memory; a backend restart forgets running jobs (stored
  builds are kept).
- The LLM sees only contracts, so behavior is only as precise as the
  descriptions. Static checks are heuristics; Docker is the boundary.
- Runs are synchronous HTTP requests (first run may pull the Docker image,
  which can take a while).

- Last write wins; no concurrent-edit detection.
- No project rename-of-ID or deletion endpoints (not required yet).
- Pytest warns that Starlette's TestClient prefers `httpx2`; harmless.
