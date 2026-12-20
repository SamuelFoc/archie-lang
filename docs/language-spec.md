# Archie language specification

Version: 0.1 (draft)

## 1. Purpose

Archie is an architecture-first software specification language. The programmer defines components, their responsibilities, dependencies and method contracts. A compiler synthesizes implementations in a selected target language. Generated code is a build artifact, not the source of truth.

Archie has no user-authored method bodies, operators, control-flow statements or execution diagrams. Dependency views are derived from declarations, never separately maintained.

## 2. Scope

Version 0.1 targets local, synchronous, single-process programs with Python as the first compilation target. The language model is target-independent. The initial core does not invoke an LLM or execute code.

Every executable unit is a Component. A Project is a container for component definitions and an entry-point reference. Types, methods and dependencies describe contracts; they are not executable units themselves.

## 3. Source representation

A project directory contains `archie.json`, a `components/` directory and, optionally, a `dataclasses/` directory. Each component and each dataclass is stored in its own JSON file. UTF-8 JSON is the canonical interchange format; whitespace, object-key order and component filenames have no semantic meaning. Files in `components/` must contain one component definition each. The loader combines the manifest and component files into a Project model. The same combined model can be exchanged with a future HTTP API.

Manifest fields:

| Field | Type | Meaning |
| --- | --- | --- |
| schema_version | integer | Required; currently 1 |
| name | string | Human-readable project name |
| root_component | identifier | Stable ID of the root component |
| entry_method | identifier | Name of a public method on the root |

Example `archie.json`:

```json
{
  "schema_version": 1,
  "name": "Hello World",
  "root_component": "application",
  "entry_method": "run"
}
```

## 4. Component

A component is a reusable unit of responsibility analogous to a class. A component definition is not an instance.

| Field | Type | Meaning |
| --- | --- | --- |
| id | component ID | Stable identity within the project |
| name | identifier | Human-facing, target-neutral symbolic name |
| description | string | Responsibility and behavioral context; may be blank in drafts |
| dependencies | array of Dependency | Named references to other components; defaults to empty |
| implements | array of interface ID | Interfaces the component implements (§5a), shown as `component X: Iface` |
| settings | array of SettingField | Read-only settings (§5b); defaults to empty |
| state | array of StateField | Remembered values (§4a); defaults to empty |
| methods | array of Method | Public callable contracts; defaults to empty |

Component IDs must not change when a component is renamed. Multiple consumers may refer to the same component ID. Component names must be unique within a project in v0.1. A component may have no methods while being authored; the selected entry method must exist for a valid build.

## 4a. Component state

A state field has `name`, `type` (not Void), `initial` and `description`. `initial` is a Python-style literal checked against the type: numbers, strings, `True`/`False`, `None` (only for Optional types), lists `[...]`, maps `{"key": ...}` with string keys, and dataclass values built from literals with keyword arguments, `Cart(items=[], total=0.0)`. Calls, names and operators are not allowed. State names are unique among the component's state, dependencies and methods.

State values are immutable: a method changes state by replacing a field with a new value, never by changing a value in place. Every method declares its access in `uses` (`{"name": "carts", "writes": true}`, shown as `uses *carts`; `writes: false` reads only). A method without `uses` cannot access state. Calling one of the component's own methods requires declaring at least that method's access.

Calls to a component are serialized (one call at a time; actor semantics) and transactional: if a method fails, state it replaced is restored. There is one instance of each component per program, so all consumers share its state (separately configured named instances: Layer 7). Dataclasses have no state. These rules are designed for long-lived programs, in which components are created once and called many times.

## 5. Dependency

A dependency declares a component instance available to the consumer.

| Field | Type | Meaning |
| --- | --- | --- |
| name | identifier | Local alias through which methods access the dependency |
| target | ID or `Map[String, <interface>]` | What is required: a component (its default instance), a named instance, an interface (bound in the composition, §5c), or a map of interface implementations. Files before v0.0.7 used `component_id`, which is still read |

Every method of a component may call its own public methods and public methods of its direct dependencies. It cannot directly access transitive or unrelated components. Dependencies do not prescribe call order, frequency or conditions. These are implementation decisions governed by behavioral specifications.

A component may declare several distinct aliases for the same component ID; in v0.1 those aliases resolve to the same instance. A dependency alias must not collide with a method name in its owning component.

## 5a. Interface

An interface is a named set of public method contracts (`interfaces/<id>.json`: `id`, `name`, `description`, `methods`). Interface methods are public and declare no state use. A component implements an interface by listing its ID in `implements` and providing, for each interface method, a public method with the same name, the same parameter names and types in the same order, and the same return type (parameter names matter because generated calls use keyword arguments). There is no inheritance: implementing an interface is a promise of methods, never shared code. Interfaces are not value types.

A component that requires an interface sees only the interface's contract, never the implementation chosen by the composition.

## 5b. Settings

A setting (`name`, `type`, `default`, `description`) is a read-only value of a component with a Python-style literal default (§4a literals). All methods may read settings; no method may change them. A named instance may override defaults (§5c). Changing a setting's value requires no regeneration of method implementations.

## 5c. Composition

`composition.json` (optional) declares how the program is assembled:

- `instances`: `{"id", "name", "component", "settings": {name: literal}}`, a separately configured instance of a component with its own state (`instance userCache = Cache(maxSize=100)`). Every component also has a default instance (its own ID) with default settings.
- `bindings`: `{"type": <interface ID>, "target": <component or instance ID>}` or `{"type": "Map[String, <interface ID>]", "targets": {key: <component or instance ID>}}`. Exactly one binding per type; every target must implement the interface.

Dependencies are resolved through the composition: a component ID means its default instance, an instance ID that instance, an interface its binding, a map its map binding. Validation rejects unbound interfaces, mismatched bindings, unknown instances or settings and ill-typed setting values, and detects cycles on the resolved graph. Only instances reachable from the root are constructed. The composition is the only place where implementations are chosen; per-call decisions (which policy for which user) are behavior described in specifications, using maps of implementations where useful.

## 6. Method

A method defines behavior, not an implementation.

| Field | Type | Meaning |
| --- | --- | --- |
| name | identifier | Public method name, unique within its component |
| parameters | array of Parameter | Ordered input signature; defaults to empty |
| returns | type | Required return type |
| description | string | Behavioral specification; may be blank in drafts |
| visibility | `public` or `private` | Optional, default `public`. Private methods are callable only by methods of the same component |
| fails | array of error ID | The declared errors (§7c) the method may fail with; default empty |

A Parameter has `name` and `type` fields. Names must be unique within the method. Overloads, optional/default arguments, variadic arguments and explicit receivers are not supported. The compiler supplies the receiver when required by the target.

Descriptions may be blank while a program is being drafted (see §9), but must be nonempty for a build. They should state outcomes, edge cases and guarantees. They are natural language, not formally executable predicates. If a method description contradicts its signature or other contracts, the compiler should report the conflict rather than silently change the contract. Successful code generation is not proof of behavioral correctness.

### Failure

A method either returns a value of its return type or **fails with one of its declared errors** (`fails`). Failing is part of the contract: consumers see a dependency's `fails` and either declare the same errors (letting them propagate) or handle them. Every method may also fail with the built-in `InvalidValue(message: String)` when a value violates a declared constraint (§7a). Any other failure — a Python exception, or an Archie error the method does not declare — is an internal error (a bug), never a declared failure: generated code rejects `raise` of an undeclared Archie error, and at run time a wrapper turns an undeclared Archie error escaping a method into `UndeclaredError`. An implementation of an interface method may declare only errors the interface method declares. A run that fails with a declared error reports status `failed` with `{"error": Name, "fields": {...}}`.

## 6a. Tests

A method may carry declarative tests: `{"name", "arguments": {param: literal}, "expected": literal, "receiver": literal}`, shown as `test "two words": count(text="Hello world") → 2`. Values are Python-style literals (§4a), checked against the method's types. Arguments must match the parameters exactly; `expected` is empty for Void methods (the call must succeed); `receiver` is the instance for dataclass methods and empty otherwise. `expected` may instead be a declared error value, `InvalidOrder(reason="empty")` (an error in the method's `fails`, or `InvalidValue`): the test passes when the call fails with that error and those field values. Test names are unique per method. Tests on interfaces are not supported yet.

Tests run in the sandbox against a build, with freshly constructed objects per test (a component's default instance with its dependencies, resolved through the chosen composition). Results are compared in the sandbox with the declared type: Floats within 1e-9, Decimals by value (`12.5` equals `12.50`). A test whose method is missing from the build or whose signature changed since is skipped as out of date. Tests are part of their method's compilation context (examples the implementation must satisfy), so changing a test regenerates that method; Archie never changes expected values.

## 7. Types

A type reference is a string: a built-in type below, a dataclass **ID** (for example `money`), `List[T]`, `Map[String, V]` or `Optional[T]`. Dataclasses are referenced by stable ID, like components, so renaming a dataclass never breaks references; tools display names. Whitespace in type references is not significant.

| Archie type | Meaning | Python mapping |
| --- | --- | --- |
| String | Unicode text | str |
| Integer | Arbitrary-precision signed integer | int |
| Float | Finite binary64 floating-point value | float |
| Boolean | True or false | bool |
| Decimal | Exact decimal number (money); JSON string `"12.50"`, literal `12.50` (read exactly from the source text) | decimal.Decimal |
| Date | Calendar date; ISO string `"2026-12-20"` | datetime.date |
| DateTime | UTC instant; ISO string with `Z` (`"2026-12-20T14:30:00Z"`; `+00:00` is accepted and normalized, other offsets are rejected) | datetime.datetime (aware, UTC) |
| Duration | Length of time; ISO 8601 subset with days, hours, minutes and seconds (`"PT1H30M"`, `"P14D"`, `"-PT5M"`; no years, months or weeks) | datetime.timedelta |
| Void | No result | None |
| List[T] | Ordered list of T (T is not Void) | list[T] |
| Map[String, V] | Map from string keys to V (V is not Void) | dict[str, V] |
| Optional[T] | A T or no value, `None` (JSON `null`); T is not Void or Optional | T \| None |
| *dataclass ID* | A value of that dataclass (§7a) | frozen dataclass |
| *enum ID* | One value of that enum (§7b); JSON the value name, literal `OrderStatus.paid` | enum.Enum |

Void is allowed only as a return type. There are no implicit conversions specified by Archie. Boundary values must match the declared type (Boolean is not Integer). Integer-to-Float conversion is not automatic. NaN and infinity are outside the v0.1 value domain. String length semantics, rounding and similar behavior should be described when significant. `Optional[T]` means the value may be missing; it does not make a parameter omittable: every parameter is passed, an Optional one possibly as `None` (default values are deferred). `None` is a value only of Optional types, so a non-Optional parameter, field or result never receives or returns `None`. Optional nests inside collections (`List[Optional[Integer]]`) and the other way round (`Optional[List[Integer]]`). User-defined generics and unions are deferred.

## 7a. Dataclass

A dataclass is an immutable value type. Unlike components (one instance per run, wired by the compiler, part of the dependency graph), any number of dataclass values are created while a program runs; dataclasses are types and are not part of the dependency graph.

| Field | Type | Meaning |
| --- | --- | --- |
| id | ID | Stable identity; shares one namespace with component IDs |
| name | identifier | Type name; unique among components, dataclasses and built-in types |
| description | string | What the value represents; may be blank in drafts |
| fields | array of Field | `name`, `type` (not Void), optional `description` |
| factories | array of Method | Named ways to create a value from other data; must return the dataclass |
| methods | array of Method | Behavior on an instance |

Field, factory and method names are unique within a dataclass. Factories receive no instance; there may be several (e.g. `parse`, `fromCents`, `zero`). They are not *the* constructor: the plain field constructor is generated. Factories return their own dataclass or `Optional` of it (`None` when the input does not describe a value, e.g. `parse`); functions returning other types belong in components. Methods must not change the instance: they return new values. The plain field constructor is generated by the compiler. Dataclasses cannot depend on components. A dataclass may not contain itself through direct fields (that value could never be constructed); containing an `Optional`, `List` or `Map` of itself is allowed (`next: Optional[Node]`). Factories and methods may be private (§6).

### Constraints

A numeric field (Integer, Float, Decimal or Optional of one) of a dataclass may declare inclusive bounds `min` and `max` (literals of the field's type, `min ≤ max`). Constructing a value outside them fails with `InvalidValue` — in literals (a validation error), in Run arguments (rejected before the run) and in generated code (the dataclass checks its fields on construction). `None` passes.

## 7b. Enum

An enum is a closed set of named values: `{"id", "name", "description", "values": [{"name", "description"}]}`, stored in `enums/<id>.json`. Value names start with a lowercase letter and are unique; an enum has at least one value. Enums are types (usable wherever a type is), referenced by ID; values are written `OrderStatus.paid` in literals and are their name in JSON.

## 7c. Error

A declared error is a named failure carrying fields: `{"id", "name", "description", "fields"}`, stored in `errors/<id>.json`. Its description (required for a build) says when it happens. Errors are not value types: they appear only in methods' `fails` and as expected values of tests. They are raised in generated code as `raise InvalidOrder(reason="empty")`. `InvalidValue` is built in and reserved.

## 8. Project and dependency semantics

A Project combines the manifest fields and an array of Component definitions. The root component identifies the application. Its entry method defines the input and output contract for execution.

Construction dependencies form a directed acyclic graph (consumer to dependency). A compiler constructs dependencies before consumers, with one instance per reachable component ID per application invocation. Aliases refer to those instances. No explicit constructors, lifecycle policies or user-declared persistent state are exposed in v0.1. Generated implementations may use local variables and private helpers but must not introduce hidden persistent application state.

The root's reachable dependency closure determines which components are built and executed. Unreachable components may exist as drafts or reusable definitions; they are not compiled. All saved definitions must satisfy structural schemas. Before a build, semantic validation checks the entire project, including unreachable definitions, in this initial version.

## 9. Validation

Structural validation (Pydantic): required fields, strict JSON-compatible field types, known type names, nonblank project name, identifier syntax, local duplicate names, alias/method collisions, no Void inputs and rejection of unknown fields.

Project-level semantic validation (separate service, not part of the core models): nonblank component and method descriptions, unique component IDs and names, all dependency references resolved, valid root and entry method, no self-dependencies or construction cycles, and a dependency-first build order. The build planner filters that order to the root closure. Unknown references must be rejected before topological sorting.

Identifiers use ASCII letters or underscore followed by ASCII letters, digits or underscore. Double-leading underscores and the reserved receiver name `self` are forbidden. Component IDs use lowercase letters/digits with optional single hyphen or underscore separators and start with a letter. Target-specific reserved words and emitted-symbol collisions are checked by the target adapter; the source schema does not depend on Python's keyword list.

## 10. Compilation contract (future milestone)

The deterministic compiler owns class structures, signatures, imports, instance construction and dependency wiring. An LLM synthesizes method implementations using the component responsibility, method specification, local contracts and immediate dependency contracts. Generated code may use loops, operators and other target-language features internally.

The compiler must reject undeclared application dependencies rather than silently extending the architecture. Prompt instructions alone cannot enforce this. Static checks and isolated execution are required; neither constitutes a complete correctness proof. Initially allow only controlled standard-library imports and no external side effects. Run generated code without network access, secrets or unrestricted host filesystem access, under resource and time limits.

A later incremental compiler should hash all actual semantic generation inputs, including dependency contracts, target, prompt/compiler versions and model configuration. Cache successful implementations and retain build manifests with artifact hashes. A changed dependency implementation does not require regenerating a consumer if its generation inputs are unchanged, but affected behavior should be retested.

## 11. First example

(The example below is `examples/v0.0.3-greeter/`.)

`components/greeter.json`:

```json
{
  "id": "greeter",
  "name": "Greeter",
  "description": "Produce friendly greetings.",
  "dependencies": [],
  "methods": [
    {
      "name": "greet",
      "parameters": [{"name": "name", "type": "String"}],
      "returns": "String",
      "description": "Return a friendly greeting using the supplied name."
    }
  ]
}
```

`components/application.json`:

```json
{
  "id": "application",
  "name": "Application",
  "description": "Provide the greeting application entry point.",
  "dependencies": [{"name": "greeter", "component_id": "greeter"}],
  "methods": [
    {
      "name": "run",
      "parameters": [{"name": "name", "type": "String"}],
      "returns": "String",
      "description": "Call greeter.greet with the supplied name and return its result unchanged."
    }
  ]
}
```

Expected construction order: greeter, application. Expected result for entry input `{"name":"Alice"}`: `"Hello, Alice!"`.

## 12. Explicitly deferred

Interfaces and polymorphic bindings, custom types, state declarations, configuration, advanced lifecycles, asynchronous methods, external capabilities, structured tests, multiple target adapters, compiler implementation and the React/FastAPI IDE. No conventional programming syntax is planned as an escape hatch.

## 13. First milestone acceptance criteria

The core models can parse and serialize the example. A subsequent loader and semantic validator can resolve all references, find direct and reverse dependencies, reject duplicate identities and cycles, locate the entry method and return the dependency-first build order. No LLM, generated code or web service is necessary for this milestone.

## 14. Change log

- **v0.0.1 (Layer 1):** Component and method `description` fields may be blank
  (defaulting to `""`) so incomplete programs can be saved from the IDE. The
  nonblank requirement moved from structural validation to build-time semantic
  validation (Layer 2). Saved files always include every field.
- **v0.0.2 (Layer 2):** Compilation of single-component programs. Root
  components with dependencies are rejected (`dependencies_unsupported`) until
  Layer 3. The Python target additionally reserves `json`, `sys`, `math`,
  `traceback` and `main` (used by the generated entry point) besides Python
  keywords. At the run boundary a Float argument may be given as a whole JSON
  number (JSON cannot distinguish `3` from `3.0`); it is converted to Float.
  Booleans are never accepted as Integer or Float.
- **v0.0.3 (Layer 3):** Multi-component programs. Dependencies are supported;
  the root closure is compiled in dependency-first order with one shared
  instance per component. The §11 example's Greeter description now uses the
  wording the Demo provider recognizes (`Return a friendly greeting using the
  supplied name.`), producing `Hello, <name>!`. The Python target emits a
  `components` package and additionally rejects component names that shadow
  Python builtins, component IDs that map to the same module name, keyword
  dependency aliases, and parameter names starting with `_c_`.
- **v0.0.4 (Layer 4):** LLM compilation (§10 is now implemented for Python).
  Each method is generated independently from its component's identity and
  responsibility, its signature and behavior, the component's other method
  contracts and its direct dependencies' public contracts. Generated bodies
  must pass static checks: valid syntax; imports only from an approved
  standard-library list (`bisect collections datetime decimal fractions
  functools heapq itertools json math operator random re statistics string
  textwrap unicodedata`), declared separately from the body; no `eval`,
  `exec`, `open`, `getattr`/`setattr` and similar; no dunder attributes; no
  `global`/`nonlocal`, generators or async; no assignment to `self`
  attributes (no persistent state); `self.<x>` only for own methods and
  declared dependency aliases; dependency calls only to their public
  methods; a value must be returned for non-Void methods. Failing bodies
  are repaired a limited number of times. A provider may refuse a
  contradictory specification, which is reported as a compilation error;
  specifications are never modified.
- **Private methods:** a method may declare `"visibility": "private"`
  (default `"public"`; files without the field stay valid). Private methods
  can be called only through `self` by methods of the same component. They
  are not part of the component's contract: consumers' compilation context
  omits them and calls to them from other components are rejected. The
  entry method must be public (`private_entry_method`). Visibility is an
  explicit modifier, not a naming convention, so renaming never changes it.
- **v0.0.5 (Layer 5):** Dataclasses (§7a) and `List[T]` (§7). Type
  references became strings (built-in names remain valid, so earlier files
  are unchanged); dataclasses are referenced by ID. New validation:
  `unknown_type`, `constructor_return`, `recursive_dataclass`; names are
  unique across components, dataclasses and built-in types. The Python
  target generates `archie_values.py` (frozen dataclasses, constructors as
  class methods), imports dataclasses by name into component modules, and
  converts JSON arguments/results at the entry point. Dataclass names may
  not shadow Python builtins or allowed import modules. `dataclasses` was
  added to the allowed imports. Every generated method sees all dataclass
  definitions, because a method may use a dataclass that its signature does
  not mention. List fields of frozen dataclasses are Python lists, so
  immutability of their contents is by specification, not enforced.
- **Keywords (after v0.0.5 review):** dataclass `constructors` renamed to
  `factories` (keyword `factory`; validation `factory_return`). Files using
  the old `constructors` key are still read. In the IDE every declaration
  line carries its keyword: `requires`, `field`, `factory`, `method`.
- **Entry point:** tools present `root_component` + `entry_method` as an
  `entry` modifier on one public component method (`entry method run(...)`).
  Marking a method as entry also makes its component the root; renaming the
  entry method keeps it the entry point; in a project without a valid entry
  method, the first method added to the root becomes it. The file format is
  unchanged. Exactly one entry point per project.
- **v0.0.6 (Layer 6):** component state (§4a) with Python-style literal
  initial values, `uses` declarations on methods, transactional and
  serialized calls; `Map[String, V]` (§7). Validation: `invalid_initial_value`,
  `unknown_state`, `state_in_dataclass`. The Python target initializes state
  in the constructor, adds a reentrant lock per stateful component and wraps
  methods that use state (generated helper names start with `_archie`, which
  source names may not). Static checks reject undeclared access, read-only
  replacement, in-place mutation of lists/maps (mutator calls, item
  assignment) and calls to own methods not covered by the caller's `uses`.
  Aliasing a state value into a local variable and mutating it cannot be
  detected statically; the specification and runtime isolation still apply.
- **Folders:** components and dataclasses have an optional `folder`
  (`"billing/carts"`) and the manifest lists `folders` (including empty
  ones). Folders are editor organization only: they do not affect names,
  validation, compilation or file locations.
- **v0.0.7 (Layer 7):** interfaces (§5a, `component X: Iface`), read-only
  settings (§5b, keyword `setting`), the composition (§5c: `bind`,
  `instance`, map bindings) in `composition.json`. `Dependency.component_id`
  became `target`. The Python target emits `archie_interfaces.py`
  (`typing.Protocol` per interface), settings as keyword-only constructor
  parameters, and a `construct()` that builds one object per reachable
  instance through the bindings. Consumers' compilation context contains
  only interface contracts; map dependencies are plain dicts of
  implementations. New validation: `unknown_interface`,
  `interface_mismatch`, `invalid_interface_method`, `invalid_setting`,
  `unbound_interface`, `invalid_binding`, `duplicate_binding`,
  `binding_mismatch`, `unknown_component`, `unknown_setting`.
- **v0.0.8 (Layer 8):** incremental compilation; no language change. A
  method's implementation is reused when its compilation context is
  unchanged: the SHA-256 of the full provider context (signature,
  specification, component description, settings, state, other methods of
  the component, direct dependency contracts, dataclasses), instructions,
  target, allowed imports, provider, model, reasoning effort, compiler and
  prompt versions. Editor metadata (folders) is excluded. Consequence: a
  method's specification is part of its siblings' and consumers' contexts,
  so changing it regenerates them too; changing an implementation behind an
  interface does not affect consumers. Builds record a source hash, file
  hashes, method cache keys and statistics, and stay runnable.
- **v0.0.9 (Layer 9):** declarative method tests (§6a) and named
  compositions: `composition.json` is the `default` composition; others are
  `compositions/<name>.json` (e.g. `testing` with fakes). Builds and test
  runs choose a composition. Automatic binding: an interface without a
  binding resolves to its only implementing component; several
  implementations without a binding are an error listing the candidates.
  Builds include `archie_test_main.py` and record method signatures. New
  validation: `invalid_test`, `unknown_composition`. Prompt version 7 lists
  a method's tests as examples.
- **v0.0.10 (Layer 10):** `Optional[T]` (§7): `None` / JSON `null`,
  Python `T | None`; not `Optional[Void]` or nested Optional; Optional
  parameters are still passed. Factories may return `Optional` of their
  dataclass; `Optional` fields break containment cycles. Prompt version 8
  explains Optional values.
- **v0.1.0 (Layer 11, MVP):** no language changes. Builds store their
  source (`source.json`) and are verified against their file hashes before
  they run; one build per project at a time. See `docs/architecture.md` for
  trust boundaries and what is not enforced.
- **v0.1.1 (Layer 12):** Decimal, Date, DateTime (UTC) and Duration
  (§7); enums (§7b); declared errors and `fails` (§6, §7c), with
  `InvalidValue` and runtime enforcement (`UndeclaredError`); numeric
  constraints `min`/`max` on dataclass fields; tests may expect an error.
  Runs report status `failed` with a structured failure. Prompt version 9.
