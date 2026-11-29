# Archie — Implementation Plan, Part 2: Real Applications

Follows `implementation-plan.md` (Layers 1–11, ending with the v0.1.0 MVP).
Start this plan only after Part 1 is complete.

## 1. Goal

Make Archie able to build real backend applications: long-lived services
with an HTTP API, a database and calls to other services, while keeping
Archie's principles:

- Architecture and side effects are declared, never hidden.
- The LLM writes only method behavior. It never writes infrastructure code,
  SQL drivers, connection handling or secrets.
- Generated code always runs isolated; access to the outside world is
  granted explicitly by the composition and enforced by the runtime.

## 2. Target example

The plan is complete when this application can be specified, built, tested
and run entirely in the IDE:

```text
dataclass Order
  field id: String
  field customer: String
  field items: List[LineItem]
  field total: Decimal
  field status: OrderStatus
  field createdAt: DateTime

enum OrderStatus  new | paid | shipped

error OrderNotFound
error InvalidOrder
  field reason: String

component OrderService
  requires orders: Table[Order]
  requires clock: Clock
  requires payments: PaymentGateway          ← an external HTTP service
  method create(customer: String, items: List[LineItem]) → Order   fails InvalidOrder
  method get(id: String) → Order                                    fails OrderNotFound
  method pay(id: String) → Order                                    fails OrderNotFound, PaymentFailed

api
  POST /orders           → OrderService.create    InvalidOrder → 400
  GET  /orders/{id}      → OrderService.get       OrderNotFound → 404
  POST /orders/{id}/pay  → OrderService.pay       OrderNotFound → 404, PaymentFailed → 402

composition production
  bind Table[Order] → PostgresTable(url=env("DATABASE_URL"))
  bind PaymentGateway → HttpPaymentGateway(baseUrl="https://payments.example.com")

composition testing
  bind Table[Order] → InMemoryTable
  bind PaymentGateway → FakePaymentGateway
```

## 3. Principles for this part

- **Capabilities, not libraries.** Side effects (time, randomness, storage,
  network, secrets) are reached only through platform-provided interfaces,
  implemented by trusted, hand-written adapters that ship with Archie.
- **Least privilege.** A build runs with exactly the capabilities its
  composition binds. The runtime grants network access, for example, only to
  the hosts those bindings need.
- **Testable by default.** Every capability has an in-memory or fake adapter
  for testing compositions.
- **Same vertical-slice method as Part 1.** Every layer ends with a working,
  demonstrable application and an example in `examples/` (also copied to the
  workspace).

---

# Layer 12 — The vocabulary of real applications

Version: v0.1.1

## Objective

Add the types and contracts that real APIs need before adding side effects.

## Language

- `Date`, `DateTime` (UTC, ISO 8601 at the JSON boundary), `Duration`.
- `Decimal` for exact money arithmetic.
- Enums: `enum OrderStatus  new | paid | shipped`.
- Declared errors: `error OrderNotFound` with optional fields; methods
  declare `fails ErrorA, ErrorB`. Errors are part of the public contract and
  of the compilation context.
- Field constraints on dataclasses where an example needs them (for
  example `quantity: Integer ≥ 1`), checked at the boundary.

## Compiler and runtime

- Python mappings (`datetime`, `decimal.Decimal`, `enum.Enum`, exception
  classes per error).
- Generated code may raise only declared errors; undeclared exceptions are
  reported as internal errors.
- JSON conversion of the new types; structured error results.

## IDE

- Type pickers, enum and error cards, `fails` on method signatures.
- Run panel shows declared errors distinctly from crashes.

## Demonstration

A pure `OrderCalculator` with `Decimal` totals, an `OrderStatus` enum and an
`InvalidOrder` error for empty orders.

## Acceptance criteria

- New types round-trip through JSON exactly.
- Declared errors are returned as structured results; undeclared failures
  are distinguishable.
- Existing projects remain valid.

---

# Layer 13 — Capabilities

Version: v0.1.2

## Objective

Let programs use side effects safely through declared capabilities.

## Language and platform

- Platform interfaces: `Clock` (now, today), `Random` (seeded in tests),
  `Secrets` (read by adapters only, never by generated code), `Log`.
- Settings may read the environment in the composition:
  `env("NAME", default=...)`.
- Trusted adapters ship with Archie (real and fake per capability). They are
  ordinary components from the program's point of view, but their code is
  hand-written and reviewed, not generated.

## Compiler and runtime

- Generated code may reach side effects only through required capabilities;
  the static checks reject direct use of `datetime.now`, `random`, `os` and
  similar.
- The runtime injects secrets only into adapters.
- Sandbox permissions derived from the composition (no network unless an
  adapter needs it).

## IDE

- Capabilities appear in the dependency picker and the composition card
  with their adapters.
- A composition shows the permissions it grants.

## Demonstration

A report that stamps its creation time with `Clock`; the testing
composition binds `FixedClock` and the test checks the exact timestamp.

## Acceptance criteria

- Programs without capabilities behave exactly as before.
- Undeclared side effects are rejected at compile time.
- Secrets never appear in generated code, prompts or logs.

---

# Layer 14 — Storage

Version: v0.1.3

## Objective

Store and query dataclasses in a database.

## Language and platform

- `Table[T]` capability for dataclasses with an `id` field: `get`, `put`,
  `delete`, `list`, and `find` with simple declared filters and ordering.
- Methods that change tables declare it (`uses *orders`), like state.
- Transactions: a method's declared table changes are applied together or
  not at all (extending Layer 6's transactional state).

## Compiler and runtime

- Adapters: `InMemoryTable` (tests) and `SqliteTable` first, `PostgresTable`
  second.
- Schema generated from dataclass definitions; migrations generated when
  fields change (add, remove, rename with explicit confirmation).
- Database access only through adapters; generated code never writes SQL.

## IDE

- Tables in the composition with their adapters and connection settings.
- Schema and pending migrations shown before a build.
- A simple read-only data browser for development databases.

## Demonstration

An `OrderService` that creates, reads and lists orders in SQLite; adding a
field produces a migration; the testing composition runs the same tests
against `InMemoryTable`.

## Acceptance criteria

- Data survives restarts (SQLite/Postgres).
- Failed methods leave the database unchanged.
- Migrations never drop data without explicit confirmation.

---

# Layer 15 — Long-lived programs

Version: v0.1.4

## Objective

Run programs as services: created once, called many times.

## Language

- Several named entry points (`entry` grows into `entry name`), each a
  public component method.
- Several named compositions (`production`, `testing`, …); choose one per
  build or run.

## Runtime

- A long-running container per started program; components constructed once.
- Calls serialized per component (actor semantics), concurrent across
  components; enforced by the generated locks.
- Graceful start, stop and restart; state of stateful components either
  kept in memory or persisted through `Table[T]`.
- Deploying a new build replaces the running one (blue/green); previous
  builds stay startable.

## IDE

- Start, stop and restart a service; see its status and logs.
- Call any entry point of a running service from the Run panel.

## Demonstration

A counter service whose state survives many calls, then a restart when
backed by a table.

## Acceptance criteria

- Many calls reuse one set of component instances.
- Concurrent calls never interleave inside one component.
- A failed call never corrupts state.

---

# Layer 16 — HTTP APIs

Version: v0.1.5

## Objective

Expose entry points as an HTTP API.

## Language

An `api` section maps routes to public methods:

```text
api
  POST /orders        → OrderService.create    InvalidOrder → 400
  GET  /orders/{id}   → OrderService.get       OrderNotFound → 404
```

Path and query parameters and JSON bodies map to method parameters by name;
results and declared errors map to responses.

## Compiler and runtime

- Generated HTTP layer (deterministic, not LLM-written), validating
  requests against parameter types and constraints.
- OpenAPI document generated from the api section.
- Network access for the service's port only, plus what capabilities need.

## IDE

- An API card listing routes, with a request runner (method, path, body)
  and the generated OpenAPI document.

## Demonstration

The order API of section 2 without payments, backed by SQLite, called from
the IDE and from `curl`.

## Acceptance criteria

- Every route validates input and returns declared errors with their status
  codes.
- The OpenAPI document matches the api section.
- The same program runs in the testing composition without a database.

---

# Layer 17 — Calling other services

Version: v0.1.6

## Objective

Integrate external HTTP services safely.

## Platform

- `HttpClient` capability for adapters, and a way to declare an external
  service as an interface with an HTTP adapter (base URL, authentication from
  `Secrets`, timeouts, retries).
- Network permissions limited to the declared hosts.

## Demonstration

The `PaymentGateway` of section 2 with a real HTTP adapter and a fake for
tests.

## Acceptance criteria

- Calls go only to declared hosts.
- Timeouts and failures surface as declared errors.
- Credentials never reach generated code.

---

# Layer 18 — Production readiness

Version: v0.2.0

## Objective

Run Archie services outside the IDE.

## Scope

- Build a standalone container image of a build plus its runtime.
- Environment-specific compositions and secrets management.
- Structured logs, basic metrics and health checks.
- Documentation for deploying an Archie service.

## Definition of done

The order API of section 2 is specified, tested, built and deployed from
Archie, and runs against a real Postgres database and an external payment
service, without any hand-written application code.

---

## Deferred beyond Part 2

- Authentication and authorization for generated APIs (beyond static
  tokens).
- Message queues, scheduled jobs and background workers.
- Multiple target languages.
- Multi-user collaborative editing of Archie projects.
