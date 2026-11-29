# Archie — Incremental Implementation Plan

## 1. Vision

Archie is an architecture-first programming language with synthesized implementations.

Developers define components, their responsibilities, dependencies, typed method signatures and natural-language behavioral specifications.

An Archie application consists of a root component and its dependency hierarchy. Each component may call its own methods and the public methods of its explicitly declared dependencies.

Developers do not author method implementations, operators, loops, conditions or execution diagrams.

Architecture is the source code. Generated implementations are build artifacts.

## 2. Development methodology

Develop Archie incrementally using vertical slices.

Do not implement the complete language and compiler before starting the IDE.

Each milestone must extend the relevant layers together:

- Language core.
- Project persistence.
- Compiler.
- Runtime.
- Backend API.
- React IDE.
- Automated tests.

Every milestone must end with a working, demonstrable application.

The developer must be able to open the IDE and experiment with the capabilities implemented so far.

Prefer completing a small end-to-end feature over implementing an entire subsystem that cannot yet be used.

Maintain backward compatibility with earlier example programs wherever practical.

## 3. Technology stack

- Python 3.13+
- Pydantic v2
- FastAPI
- Uvicorn
- React with TypeScript (strict; API types generated from the OpenAPI schema)
- Vite
- Simple CSS or Tailwind CSS
- uv
- npm
- pytest
- Ruff
- Vitest
- Playwright (browser end-to-end tests)
- JSON filesystem storage
- Content-addressed compilation cache
- Provider-independent implementation generation
- OpenAI as the first real LLM provider
- Docker for isolated generated-program execution

Python is the first compilation target.

Do not introduce databases, authentication, microservices or distributed infrastructure.

TypeScript replaced plain JavaScript at the developer's request (see `docs/progress.md`).

## 4. Existing repository

The repository already contains an initialized Python backend, a language specification and core Pydantic models.

Project storage and the Hello World example may also exist.

Inspect the repository before implementing anything.

Preserve working code.

The existing `docs/language-spec.md` is authoritative. Document any necessary changes to it.

Use the existing Python package named `archie`.

## 5. Target repository structure

```text
archie/
├── README.md
├── .gitignore
├── .env.example
├── docs/
│   ├── language-spec.md
│   ├── implementation-plan.md
│   └── progress.md
├── backend/
│   ├── pyproject.toml
│   ├── src/archie/
│   │   ├── core/
│   │   ├── compiler/
│   │   ├── llm/
│   │   ├── runtime/
│   │   ├── services/
│   │   └── api/
│   └── tests/
├── frontend/
│   ├── package.json
│   └── src/
├── examples/
└── workspace/
```

Create directories and modules only when required by the current milestone.

Do not create speculative abstractions or empty scaffolding for later milestones.

---

# Layer 1 — The first usable IDE

Version: v0.0.1

## Objective

Open Archie in a browser, create a project, define a component and save it.

There is no compilation or execution yet.

## Language core

Use the existing models:

- ProjectManifest
- Project
- Component
- Dependency
- Method
- Parameter
- ArchieType

Initially support:

- String
- Integer
- Float
- Boolean
- Void

Review existing structural validation.

Do not implement advanced types or language features.

## Persistence

Implement or complete ProjectStorage.

Support loading and saving:

```text
workspace/
└── my-project/
    ├── archie.json
    └── components/
        └── application.json
```

Requirements:

- JSON serialization.
- Separate project manifest and component files.
- Stable component IDs.
- Predictable file format.
- Safe workspace paths.
- Round-trip persistence.
- Ability to save incomplete programs.

## Backend

Install FastAPI and Uvicorn.

Implement the initial API:

- GET /projects
- POST /projects
- GET /projects/{id}
- PUT /projects/{id}

Creating a project initializes a root Application component.

The backend is responsible for project persistence.

Restrict filesystem access to the configured workspace.

## Frontend

Initialize Vite with React and TypeScript.

Create a simple IDE layout:

- Project selector.
- Component sidebar.
- Main component editor.
- Top toolbar.
- Save action.

Support editing:

- Component name.
- Component responsibility.
- Method name.
- Parameters.
- Parameter types.
- Return type.
- Natural-language method description.

Allow adding and deleting methods.

No dependency navigation, compilation console or advanced editor behavior is required yet.

## Demonstration

Create a project named Hello World.

Define:

Component: Application

Method: run() → String

Description:

Return the string "Hello World".

Save the project.

Refresh the browser and reopen the project.

The component and method definitions must remain intact.

## Acceptance criteria

- Backend starts locally.
- Frontend starts locally.
- Project creation works.
- Component editing works.
- Method editing works.
- Saving works.
- Reopening works.
- Storage and API tests pass.

Stop and verify this complete workflow before proceeding.

---

# Layer 2 — Compile and run Hello World

Version: v0.0.2

## Objective

Compile and execute a single-component Archie application from the browser without requiring an LLM.

## Validation

Implement the minimum semantic validation required for a single-component program.

Validate:

- Root component exists.
- Entry method exists.
- Method names are unique.
- Parameter names are unique.
- Types are supported.
- Names can be mapped safely to Python identifiers.

Return structured validation diagnostics.

## Deterministic Python generation

Implement a minimal Python target.

Generate:

- Python class.
- Public method signatures.
- Type annotations.
- Method bodies supplied by an implementation provider.
- Application entry point.

The class structure and entry point are generated deterministically.

## Implementation provider

Introduce a small ImplementationProvider interface.

Its input represents the method specification and compilation context.

Its output contains the generated method body and any required imports.

Implement a DemoImplementationProvider.

The demonstration provider recognizes a finite set of predefined behavior descriptions and returns corresponding Python implementation fixtures.

Initially support:

- Return the string "Hello World".
- Return the supplied parameter.
- Return a greeting using the supplied name.

The demo provider must reject unsupported descriptions.

Do not add operators, expressions or implementation syntax to Archie.

Do not represent the demonstration provider as a general natural-language compiler.

Keep the provider replaceable.

## Runtime

Implement the minimum isolated Python runtime.

Execute generated programs in restricted Docker containers.

Requirements:

- No networking.
- Non-root execution.
- Read-only generated source.
- No host secrets.
- Resource limits.
- Execution timeout.

Do not execute untrusted generated code directly on the host.

Return structured results, stdout, stderr and execution errors.

## Backend

Add endpoints:

- POST /projects/{id}/validate
- POST /projects/{id}/build
- GET /builds/{id}
- POST /builds/{id}/run

Store a successful build's generated source separately from the project specification.

Execution must target a successful build.

## Frontend

Extend the existing IDE.

Add:

- Validate button.
- Build button.
- Run button.
- Build output panel.
- Runtime result panel.
- Read-only generated Python preview.
- Input fields derived from the entry method parameters.

Clearly display that the active implementation provider is Demo.

## Demonstration

Create the following program entirely in the browser:

Application.run() → String

Behavior:

Return the string "Hello World".

Click Build.

Click Run.

Expected result:

```text
Hello World
```

Then modify the application to accept a name.

Application.run(name: String) → String

Behavior:

Return a friendly greeting using the supplied name.

Run with name = Archie.

Expected result:

```text
Hello, Archie!
```

## Acceptance criteria

- The application can be authored entirely in the IDE.
- Actual Python source is generated.
- Generated code executes successfully in isolation.
- Runtime results appear in the IDE.
- Invalid programs produce diagnostics.
- Unsupported descriptions produce explicit compilation errors.
- No LLM credentials are necessary.

---

# Layer 3 — Component composition

Version: v0.0.3

## Objective

Create applications composed of multiple components and navigate their dependency hierarchy.

This milestone introduces Archie's defining architectural feature.

## Language core

Implement DependencyGraph.

Support:

- Direct dependencies.
- Reverse dependencies.
- Transitive dependencies.
- Root reachability.
- Deterministic dependency-first construction order.
- Missing-reference detection.
- Cycle detection.

Use stable component IDs for references.

Dependencies have local aliases.

Each reachable component has one instance per application execution.

Construction dependencies must be acyclic.

## Semantic validation

Extend validation to detect:

- Missing dependencies.
- Duplicate component IDs.
- Duplicate dependency aliases.
- Dependency and method naming collisions.
- Circular dependencies.

Allow unreachable components to exist in the project.

Only compile components reachable from the root.

## Compiler

Extend deterministic Python generation.

Generate:

- One module per reachable component.
- Constructor dependency parameters.
- Dependency attributes.
- Dependency imports.
- Application initialization.
- Shared component instances.

Extend DemoImplementationProvider with predefined delegation examples that call declared dependency methods.

Do not implement a general expression language.

## Backend

Add:

- GET /projects/{id}/graph

Expose component relationships, diagnostics and reverse dependencies.

## Frontend

Extend the existing component editor.

Support:

- Creating components.
- Renaming components.
- Deleting components.
- Adding dependencies.
- Removing dependencies.
- Editing dependency aliases.
- Navigating directly into dependency components.
- Breadcrumb navigation.
- Inspecting reverse dependencies.

The dependency hierarchy is derived automatically.

Do not introduce manual diagram editing.

## Demonstration

Create:

Component: Greeter

Dependencies: None

Method:

greet(name: String) → String

Behavior:

Return a friendly greeting using the supplied name.

Component: Application

Dependencies:

greeter: Greeter

Method:

run(name: String) → String

Behavior:

Call greeter.greet with the supplied name and return its result unchanged.

Compile and execute.

Expected result for name = Archie:

```text
Hello, Archie!
```

Navigate from Application to Greeter through the dependency list.

Then create a circular dependency and verify that the IDE reports it and blocks compilation.

## Acceptance criteria

- Multiple components can be created through the browser.
- Dependencies can be declared and navigated.
- Generated Python uses constructor injection.
- Shared dependencies are instantiated once.
- Circular dependencies are rejected.
- Missing references are reported.
- Multi-component execution works without an LLM.

---

# Layer 4 — Real LLM compilation

Version: v0.0.4

## Objective

Replace the finite demonstration behavior provider with a real implementation synthesis provider.

Archie can now compile previously unseen method descriptions.

## Provider integration

Keep the existing ImplementationProvider interface.

Implement an OpenAI provider.

Retain DemoImplementationProvider for offline demonstrations and automated testing.

Configure provider, model and credentials through backend environment variables.

Never expose API keys to generated programs or the frontend.

## Compilation context

Generate each method independently.

Provide the LLM with:

- Target language.
- Component identity.
- Component responsibility.
- Method signature.
- Method behavior specification.
- Available local method contracts.
- Direct dependency aliases.
- Public method contracts of direct dependencies.
- Relevant Archie types.
- Allowed imports.
- Implementation restrictions.

Do not provide unrelated component implementations.

## Structured generation

Require a structured response containing:

- Method body.
- Required imports.

The LLM must not generate the application architecture, class definitions, constructors or dependency injection.

Those remain deterministic compiler responsibilities.

## Validation and repair

Validate generated Python syntax and AST structure.

Reject obvious violations of implementation restrictions.

Prevent direct imports of undeclared application components.

Restrict imports to an approved standard-library subset.

Limit repair attempts when generation fails.

Do not silently modify component specifications.

Runtime isolation remains mandatory because static checks cannot prove generated Python is safe.

## Backend

Extend build reporting to expose:

- Method generation progress.
- Provider errors.
- Validation failures.
- Repair attempts.
- Successful compilation.

Support asynchronous build jobs and server-sent events.

## Frontend

Extend the build console.

Display:

- Active provider.
- Methods awaiting generation.
- Methods being generated.
- Completed methods.
- Failed methods.
- Repair attempts.

Allow the user to select Demo or LLM generation if both are configured.

Do not simulate LLM calls.

## Demonstration

Create an entirely new program not supported by the demonstration provider.

Component: WordCounter

Method:

count(text: String) → Integer

Behavior:

Count non-empty whitespace-separated words in the supplied text.

Component: Application

Dependencies:

wordCounter: WordCounter

Method:

run(text: String) → Integer

Behavior:

Use wordCounter to count words in the supplied text and return the result.

Compile with the real LLM provider.

Run with:

```text
Hello from Archie
```

Expected result:

```text
3
```

## Acceptance criteria

- Previously unseen descriptions can be compiled.
- The LLM only generates method implementations.
- Generated architecture matches the declared components.
- Real generated Python executes successfully.
- Generation failures are visible in the IDE.
- Automated tests remain independent of paid LLM calls.

---

# Layer 5 — Dataclasses

Version: v0.0.5

## Objective

Define structured values in Archie and pass them between components.

Archie has two kinds of class:

- A **component** is a unit of behavior. There is exactly one instance per
  application execution, constructed and wired by the compiler. Components
  appear in the dependency graph.
- A **dataclass** is a value. Any number of instances are created while the
  program runs. Dataclasses are types, like String; they are not part of the
  dependency graph.

## Language core

Add dataclass definitions to the language specification and models.

A dataclass has:

- A name and a description.
- Typed fields.
- Factories: named functions that create a value from other data, for
  example `parse(text: String) → Money`. They take no instance and return
  only their own dataclass.
- Methods: behavior on an instance, for example `add(other: Money) → Money`.
- Public and private visibility, as for component methods.

Rules:

- Dataclasses are immutable. Methods return new values instead of changing
  the instance.
- The plain field constructor is generated by the compiler; it is not
  written by the developer.
- Dataclasses cannot declare dependencies on components.
- Dataclasses may use other dataclasses and primitive types as field,
  parameter and return types.

Introduce `List[T]` for primitive types and dataclasses, because realistic
dataclass examples need it.

Store each dataclass in its own JSON file next to component files.

## Validation

Validate:

- Unique type names across components, dataclasses and built-in types.
- Known field, parameter and return types.
- Unique field, factory and method names.
- No cyclic dataclass field definitions without indirection.
- Factories return their own dataclass.

## Compiler

Generate deterministically:

- A frozen Python dataclass per Archie dataclass.
- Factories as class methods.
- Methods with LLM-generated bodies.
- JSON serialization and deserialization at the entry-point boundary.

Extend the compilation context with the definitions of the dataclasses a
method uses.

Extend the static checks: dataclass methods must not mutate fields.

## Backend

Extend project persistence and the API with dataclass definitions.

## Frontend

Add dataclasses to the sidebar.

Edit dataclasses in the same class-like card as components:
`dataclass Money`, `field`, `factory` and `method` lines with their
specifications.

Offer dataclasses and `List[...]` in type pickers.

Generate entry-method inputs for dataclass and list parameters.

## Demonstration

Dataclass Money with fields `cents: Integer` and `currency: String`, a
factory `parse(text: String) → Money` and methods `add(other: Money) → Money`
and `format() → String`.

Component Application with `run(amounts: List[String]) → String`: parse each
amount, add them and return the formatted total.

Expected result for `["19.99 EUR", "0.01 EUR"]`:

```text
20.00 EUR
```

## Acceptance criteria

- Dataclasses can be created and edited in the browser.
- Values are created through factories and returned by methods.
- Dataclass instances are immutable in generated code.
- Structured values cross the runtime boundary as JSON.
- Existing primitive programs keep working.

---

# Layer 6 — Component state

Version: v0.0.6

## Objective

Let components remember information between method calls, designed from
the start for long-lived programs (servers, interactive tools) that a later
layer will introduce: components created once, called many times,
possibly by overlapping requests.

## Language core

Components get optional state fields:

```text
component CartService
  state carts: Map[String, Cart] = {}
  method add(owner: String, item: String, price: Float) → Void   uses *carts
  method total(owner: String) → Float                            uses carts
```

Rules:

- A state field has a name, a type, a Python-style initial value and a
  description.
- Initial values are literals only: numbers, strings, `True`/`False`,
  lists `[...]`, maps `{"key": ...}` and dataclass values built from
  literals, `Cart(items=[], total=0.0)`. No calls or other expressions.
- State values are immutable. A method changes state by replacing a field
  with a new value (for example the result of a dataclass method); it never
  edits a value in place.
- Every method declares the state it uses: `uses cart` reads it, `uses *cart`
  may replace it. A method without a declaration cannot access state.
  Calling one of the component's own methods requires declaring at least
  that method's state access.
- Updates are transactional: if a method fails, its state changes are
  discarded.
- One call at a time per component (actor semantics): calls to a component
  are serialized; different components may run concurrently in the future.
- One instance per component per program. Separate instances of the same
  component (named instances) arrive with configuration in Layer 7.
- There is no user-written constructor; state starts from its initial
  values.

Add `Map[String, V]` (string keys) to the type system, needed for keyed
state such as carts by owner.

Dataclasses do not have state; their fields are already immutable values.

## Validation

Validate:

- Known state types and well-typed initial values.
- Unique names across state, dependencies and methods of a component.
- `uses` refers to declared state; dataclass methods declare no state use.
- No blank initial values before building.

## Compiler

Generate:

- State initialization in the component constructor.
- A per-component reentrant lock and, for methods that use state, a
  wrapper that serializes calls and restores replaced state if the method
  fails.
- Map types and their JSON conversion at the entry point.

Provide the component's state, its initial values and the method's declared
access to the compilation context.

Extend the static checks: state accessed only as declared; no in-place
mutation of state values (list/map mutators, item assignment); calls to
own methods covered by the caller's declared access.

## Frontend

Add `state name: Type = initial` lines with the empty-row pattern.

Add a `uses` list to component method signatures: pick declared state,
click to toggle `*` (replace).

Offer `Map[String, ...]` in type pickers.

## Demonstration

Example `v0.0.6-cart`: dataclasses Purchase and Cart; component CartService
with `state carts: Map[String, Cart] = {}`; Application adds a list of
purchases and returns the total per owner.

Also verify that a failing method leaves state unchanged.

## Acceptance criteria

- State and state access can be declared and edited in the browser.
- Methods change state only as declared, by replacing values.
- Failed calls leave state unchanged.
- Undeclared or in-place state changes are rejected by the compiler.
- Components without state are unaffected.

---

# Layer 7 — Interfaces and configuration

Version: v0.0.7

## Objective

Depend on contracts instead of concrete components, and configure
components declaratively.

## Language core

Interfaces:

- Named sets of public method contracts.
- Components declare the interfaces they implement: `component X: Iface`.
- Dependencies may target an interface instead of a component.

Settings (the configuration of a component):

- `setting name: Type = default` lines on components: read-only typed values
  with literal defaults and descriptions.

Bindings (the composition root):

- The project chooses which component implements each interface and sets
  configuration values.
- One binding per interface in this layer.
- Named instances: several separately configured instances of the same
  component (for example a user cache and a product cache), each with its
  own state. Dependencies may refer to a named instance.

Inheritance remains out of scope. Composition and interfaces replace it.

## Validation

Validate:

- Implementing components provide every interface method with matching
  signatures.
- Every interface dependency reachable from the root is bound.
- Configuration values match their declared types.
- The dependency graph, resolved through bindings, is acyclic.

## Compiler

Generate:

- A Python Protocol per interface.
- Constructors with configuration parameters.
- Construction using bindings and configured values.

Consumers' compilation context contains only the interface contract, never
the bound implementation.

## Frontend

Add interfaces to the sidebar, `implements` to component cards, `config`
sections, and a bindings editor at project level.

Show bindings in the dependency graph.

## Demonstration

Interface DiscountPolicy with `discount(subtotal: Money) → Money`;
components NoDiscount and SeasonalDiscount (`config percent: Integer = 10`);
a Checkout component that requires DiscountPolicy.

Switch the binding from NoDiscount to SeasonalDiscount with percent 15 and
verify the new result without changing Checkout.

## Acceptance criteria

- Interfaces, implementations, configuration and bindings are editable in
  the browser.
- Changing a binding changes behavior without editing consumers.
- Unbound or mismatched interfaces are reported.
- Concrete-component dependencies keep working.

---

# Layer 8 — Incremental compilation

Version: v0.0.8

## Objective

Modify an Archie program and regenerate only affected method implementations.

## Compiler cache

Compute a SHA-256 hash of each method's normalized compilation context.

Include:

- Method signature.
- Method behavior.
- Component responsibility.
- Available local method contracts.
- Dependency aliases.
- Direct dependency contracts.
- Relevant types, including dataclass definitions.
- Declared state, interface contracts and configuration visible to the method.
- Compilation target.
- Implementation provider.
- Model configuration.
- Compiler version.
- Prompt version.

Exclude irrelevant editor metadata and filesystem locations.

Store validated generated implementations by content hash.

Do not cache failed generation results as successful implementations.

Validate cache entries before reuse.

## Build artifacts

Produce immutable successful build manifests.

Record:

- Build ID.
- Source content hash.
- Generated source hashes.
- Method cache keys.
- Compilation configuration.
- Generation statistics.

Previously successful builds remain executable.

Failed builds do not overwrite successful artifacts.

## Backend

Expose cache statistics through build events and build results.

Support explicit regeneration.

## Frontend

Extend the build console to display:

- Generated methods.
- Cached methods.
- Cache hits.
- LLM calls.
- Failed methods.
- Build duration.

Mark builds as stale when source specifications change.

Allow users to explicitly rebuild or execute a previous successful build.

## Demonstration

Build a multi-component application.

Build it again without modifications.

Expected result:

- All method implementations reused.
- Zero additional provider generation calls.

Modify one component's behavioral specification.

Rebuild.

Verify that changed compilation contexts are regenerated while unaffected contexts remain cached.

Changes to public dependency contracts may also invalidate consuming methods.

## Acceptance criteria

- Identical builds require zero additional generation calls.
- Changed method contexts regenerate correctly.
- Unaffected contexts remain cached.
- Previous successful builds remain executable.
- Cache statistics are accurate.
- All existing applications continue working.

---

# Layer 9 — Declarative method testing

Version: v0.0.9

## Objective

Define expected method behavior directly in the IDE and verify generated implementations.

## Language extension

Add optional input/output test cases to method definitions.

Update the language specification.

Example:

```json
{
    "name": "count_three_words",
    "arguments": {
        "text": "Hello from Archie"
    },
    "expected": 3
}
```

The user does not write test implementation code.

## Compiler and runtime

Generate test invocations deterministically.

Execute tests in the isolated runtime.

Instantiate the relevant dependency hierarchy.

Validate inputs and expected output types.

Report actual and expected results.

## Backend

Add:

- POST /builds/{id}/test

Support testing individual methods and the complete application.

## Frontend

Add a Tests section to the method editor.

Support:

- Creating tests.
- Editing arguments.
- Editing expected results.
- Deleting tests.
- Executing tests.
- Inspecting failures.

Display the results of test execution.

## Demonstration

Define tests for WordCounter.count:

- "Hello world" returns 2.
- An empty string returns 0.
- "  One   two  " returns 2.

Compile and run the tests.

Then introduce an intentionally incompatible expected result and verify that the IDE reports a failure.

## Acceptance criteria

- Tests are persisted with source specifications.
- Users can define tests without writing code.
- Correct implementations pass.
- Incorrect implementations fail.
- Expected results are never silently modified.
- Testing cached implementations does not require LLM calls.

---

# Layer 10 — Richer programming capabilities

Version: v0.0.10

## Objective

Support programs more useful than primitive demonstrations.

Extend the language only where a concrete example requires it.

## Type system

Introduce:

- Optional types.
- Lists of dataclasses and nested collections where an example needs them.

Dataclasses (Layer 5) replace the custom record types of the original plan.

Define their semantics in the language specification before implementation.

Extend:

- Pydantic models.
- Type validation.
- Python target mapping.
- LLM compilation context.
- Runtime serialization.
- IDE type selectors.
- Type definition editor.
- Test input and output editors.

Implement each type feature as its own small vertical slice.

## Demonstration application

Create a TextAnalyzer application.

Components:

Application

Dependencies:

- TextAnalyzer
- ReportFormatter

TextAnalyzer

Dependencies:

- WordCounter

WordCounter

Dependencies:

None

ReportFormatter

Dependencies:

None

Dataclass:

TextReport

Fields:

- words: Integer
- characters: Integer
- sentences: Integer

Application.run(text: String) → String

The complete program must be created, compiled, executed and tested through the IDE.

## Acceptance criteria

- The TextReport dataclass is defined and used entirely through the browser.
- Structured data passes between components.
- Generated Python type definitions are deterministic.
- Structured values serialize correctly.
- Incremental compilation accounts for changed dataclass definitions.
- Primitive applications remain compatible.

---

# Layer 11 — MVP stabilization

Version: v0.1.0

## Objective

Make Archie a reliable local development environment.

## IDE improvements

Improve the existing IDE based on experience using previous versions.

Focus on:

- Clear dependency navigation.
- Component search.
- Reverse dependency inspection.
- Validation diagnostics.
- Build history.
- Readable build output.
- Method editing usability.
- Unsaved change indicators.
- Loading and error states.

Do not redesign the entire frontend unnecessarily.

## Reliability

Review:

- Workspace path safety.
- Atomic persistence.
- Concurrent build handling.
- Immutable source snapshots.
- Cache corruption handling.
- Runtime restrictions.
- Resource limits.
- Provider error handling.
- Secret handling.
- Build artifact integrity.

Document architectural enforcement limitations.

## Developer experience

Provide:

- README.
- Environment configuration example.
- Startup instructions.
- Example projects.
- Documented test commands.
- Optional Compose configuration.

The frontend and backend must be easy to start locally.

## End-to-end verification

Automate the workflow:

1. Create a project.
2. Define multiple components.
3. Declare dependencies.
4. Define methods.
5. Save and reopen.
6. Validate.
7. Compile.
8. Execute.
9. Define and execute tests.
10. Modify a specification.
11. Verify incremental compilation.
12. Execute the modified application.

Use the deterministic provider for normal automated tests.

Perform an optional real-provider smoke test when credentials are available.

## Definition of done

Archie v0.1.0 is a usable local IDE where a developer can define software architecture and behavior, compile implementations using an LLM, execute applications and iteratively improve them without writing implementation code.

---

## Next: Part 2

After Layer 11 (v0.1.0), continue with
[implementation-plan-2.md](implementation-plan-2.md): real applications
(new types and declared errors, capabilities, storage, long-lived services,
HTTP APIs, external services, production readiness).

## 6. Deferred features

Do not implement during this roadmap:

- Manual diagram editing.
- Execution flow diagrams.
- Programming operators.
- Visual loops and conditions.
- Handwritten application implementation.
- Inheritance.
- Advanced interfaces and polymorphism.
- Complex component lifecycles.
- Dynamic factories.
- Distributed execution.
- Arbitrary external package installation.
- Multiple compilation targets.
- Authentication.
- Multi-user collaboration.
- AI-generated architecture.
- Importing existing codebases.

These may be considered after the MVP is complete.

## 7. Instructions for the implementation agent

Work through milestones in order.

Do not build the complete backend before starting the frontend.

Implement only what the current milestone requires.

For every new language capability, implement the necessary changes across:

- Source models.
- Validation.
- Compiler.
- Runtime, if needed.
- API.
- IDE.
- Tests.

Every milestone must produce a working browser-based demonstration.

Before completing a milestone:

1. Run automated tests.
2. Run linting and formatting.
3. Verify the actual browser workflow where the environment permits.
4. Update the README and progress documentation.
5. Document architectural decisions.
6. Report limitations and blockers.

Keep previous examples working.

Add one example per version to `examples/`, named `v<version>-<name>`, that
exercises the features introduced by that version, with an `expected.json`
of entry arguments and results checked by the automated tests.

Never simulate successful compilation or execution.

The demonstration provider is permitted because it produces real Python implementations for a finite set of explicitly supported descriptions. It is not a substitute for real LLM compilation.

Do not execute untrusted generated programs directly on the host.

If infrastructure or credentials are unavailable, clearly identify the missing verification step.

Maintain `docs/progress.md` so future agent sessions can resume development.

## Guiding principle

Build Archie by using Archie.

The IDE should exist from the beginning. Every subsequent layer should make it possible to express, understand and execute increasingly sophisticated programs.