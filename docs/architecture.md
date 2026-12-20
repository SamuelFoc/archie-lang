# Archie architecture, trust boundaries and limitations (v0.1.1)

This document describes how Archie turns a project into a running program,
what each part trusts, and what Archie does **not** enforce. Read it before
relying on Archie for anything sensitive.

## Declared errors (v0.1.1)

Failure is part of a method's contract (`fails`). Enforcement is layered:
the static check rejects a body that raises an Archie error its method does
not declare; at run time every generated method is wrapped (when the
project declares errors) so that a declared error or `InvalidValue`
passes through, and any other Archie error becomes `UndeclaredError` — an
internal error, never a declared failure. Dataclass bounds are checked in
`__post_init__`. The entry point and the test runner report a declared
failure as `{"error", "fields"}`; everything else stays an error with a
traceback. Plain Python exceptions are always internal errors.

## Pipeline

```text
browser IDE ──HTTP──▶ FastAPI backend
                       ├─ workspace/<project>/…json        project source (atomic writes)
                       ├─ validate        (core/validation)  semantic checks, all compositions
                       ├─ compile         (compiler/)        deterministic Python skeleton +
                       │                                     one LLM call per method body
                       │    └─ cache      workspace/.cache   content-addressed, checked bodies
                       ├─ build store     workspace/.builds/<id>/
                       │                    src/*.py          generated program
                       │                    source.json       the exact source it was built from
                       │                    manifest.json     hashes, keys, statistics (written last)
                       └─ run / test      (runtime/docker)   one sandbox container per run
```

The architecture (classes, constructors, wiring, signatures, state
handling, the JSON boundary) is generated deterministically by the compiler.
The LLM only writes method bodies, one at a time, from a compilation context
that contains the method's contract, its component and the contracts of its
direct dependencies.

## Trust boundaries

| Component | Trusted? | Why |
| --- | --- | --- |
| Project source (workspace JSON) | Trusted input of the user | Validated structurally (Pydantic) and semantically before every build. Project IDs are checked so paths stay inside the workspace. |
| LLM output | **Untrusted** | Checked statically, then executed only inside the sandbox. |
| Generated program | **Untrusted** | Never imported or executed by the backend; runs only in Docker. |
| Implementation cache | Trusted after checks | Only bodies that passed the static checks are stored; entries are re-checked before reuse, corrupt entries are regenerated. Anyone who can write to `workspace/.cache` can change future builds' bodies (they are still sandboxed). |
| Build store | Integrity-checked | File hashes are recorded in the manifest and verified before every run or test; a changed, missing or added file refuses to run ("build is damaged"). |
| Docker daemon | Trusted | The sandbox boundary. |
| OpenAI API key | Secret | Read from the environment; never sent to the browser, never stored in builds or the cache, never given to generated programs; removed from provider error messages (job events, diagnostics). |

## The sandbox

Every run and test run is a fresh container:

- no network (`--network none`);
- read-only root filesystem and read-only program mount;
- unprivileged user (`65534`), all capabilities dropped, `no-new-privileges`;
- no host environment variables;
- limits: 128 MB memory (no swap), 1 CPU, 64 processes, 10 s wall time
  (`ARCHIE_RUN_TIMEOUT`), 64 KB of captured output per stream;
- the runtime image is a plain `python:3.13-slim`.

These are verified by Docker tests (`backend/tests/test_runtime.py`):
network, writes, user, environment, memory, process count, timeout and
output size.

## Concurrency and immutability

- One build per project at a time: a second request gets HTTP 409 with the
  running job's ID (the IDE follows that build). Different projects build in
  parallel; methods of one build are generated in parallel
  (`ARCHIE_GENERATION_WORKERS`).
- A build compiles a snapshot of the saved source taken when it starts;
  edits during a build do not affect it. The snapshot is stored with the
  build (`source.json`), so the IDE can show what changed since.
- Builds are immutable and remain runnable. Writes of project files and
  cache entries are atomic (temporary file + rename); a build without a
  manifest is incomplete and ignored.
- Build jobs live in memory: restarting the backend loses running jobs
  (not finished builds).

## What Archie does not enforce (limitations)

- **Architectural rules inside a method body are checked statically, not
  enforced.** The checks (`compiler/checks.py`) reject imports outside an
  allowlist, I/O and introspection builtins, dunder access, undeclared state
  access, in-place state mutation and calls to undeclared dependencies. They
  work on the syntax tree and can be evaded by sufficiently indirect Python.
  The sandbox, not the checker, is the security boundary: an evasion can
  break the architecture *inside* a run, but cannot reach the network, the
  host filesystem or secrets.
- **Behavior is not verified.** The LLM may misread a description. Tests
  (examples on methods) and runs are the checks; tests are also given to the
  LLM, so they guide generation but cannot prove correctness.
- **Return types are checked at the boundary only**: entry results and test
  results are checked against the declared types; values passed between
  components inside a run are not checked at run time.
- **Determinism**: the same source can produce different bodies with an LLM;
  the cache makes rebuilds reproducible, and `source.json` plus the manifest
  record what was used. The Demo provider is deterministic.
- **Unreachable components are not compiled**, so their tests are skipped
  ("not part of this build") until a composition that uses them is built.
- **No authentication.** The backend is meant for `localhost`; anyone who
  can reach it can read and change projects and use the configured API key.
- **Docker Compose** gives the backend container the host's Docker socket,
  which is equivalent to root on the host.
- **Resource limits are per run.** Many concurrent runs can still load the
  machine; there is no global quota.
