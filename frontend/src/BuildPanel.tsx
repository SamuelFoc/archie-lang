import { useEffect, useRef, useState } from "react";

import type {
  Build,
  BuildManifest,
  DataclassShape,
  Diagnostic,
  Parameter,
  RunResult,
  TestReport,
} from "./api/types";
import { displayType } from "./typeOptions";
import type { ConsoleState, MethodProgress } from "./buildConsole";
import { emptyConsole } from "./buildConsole";

export type RunTab = "run" | "tests" | "problems";

export type BuildStatus =
  | { kind: "idle" }
  | { kind: "building" }
  | { kind: "validated"; valid: boolean; diagnostics: Diagnostic[] }
  | { kind: "built"; success: boolean; diagnostics: Diagnostic[] };

/** Form value of an argument; null is None (JSON null) for Optional types. */
type InputValue = string | boolean | null;

const SCALARS = ["String", "Integer", "Float", "Boolean", "Decimal", "Date", "DateTime", "Duration"];

/** Placeholders of the text-edited built-ins (JSON strings). */
const PLACEHOLDER: Record<string, string> = {
  Decimal: "12.50",
  Date: "2026-12-20",
  DateTime: "2026-12-20T14:30:00Z",
  Duration: "PT1H30M",
};

/** The enum shape of an enum (or Optional enum) parameter. */
const enumOf = (type: string, shapes: DataclassShape[]) =>
  shapes.find((s) => s.id === (optionalItem(type) ?? type) && s.values.length > 0);

/** T of Optional[T], or undefined. */
const optionalItem = (type: string) => /^Optional\[(.+)\]$/.exec(type)?.[1];

/** The type edited by the form: Optional[scalar] is edited as the scalar. */
const formType = (type: string) => {
  const item = optionalItem(type);
  return item && SCALARS.includes(item) ? item : type;
};

/** Dataclass, List, Map and Optional[structured] parameters are edited as JSON. */
const isStructured = (type: string, shapes: DataclassShape[] = []) =>
  !enumOf(type, shapes) && !SCALARS.includes(formType(type));

/** An example JSON value of a type, used to pre-fill structured inputs.
 * Optional values inside the template are null. */
function template(type: string, shapes: DataclassShape[], depth = 0): unknown {
  const optional = optionalItem(type);
  if (optional) return depth > 0 ? null : template(optional, shapes, depth);
  const list = /^List\[(.+)\]$/.exec(type);
  if (list?.[1]) return depth > 4 ? [] : [template(list[1], shapes, depth + 1)];
  if (type === "Integer") return 0;
  if (type === "Float") return 0.0;
  if (type === "Boolean") return false;
  if (type === "String") return "";
  if (type in PLACEHOLDER) return PLACEHOLDER[type];
  const shape = shapes.find((d) => d.id === type);
  if (shape?.values.length) return shape.values[0];
  if (!shape || depth > 4) return {};
  return Object.fromEntries(shape.fields.map((f) => [f.name, template(f.type, shapes, depth + 1)]));
}

function initialInputs(parameters: Parameter[], shapes: DataclassShape[]): Record<string, InputValue> {
  return Object.fromEntries(
    parameters.map((p) => [
      p.name,
      optionalItem(p.type) && !isStructured(p.type, shapes)
        ? null
        : p.type === "Boolean"
        ? false
        : enumOf(p.type, shapes)
        ? (enumOf(p.type, shapes)?.values[0] ?? "")
        : isStructured(p.type, shapes)
          ? JSON.stringify(template(p.type, shapes), null, 2)
          : "",
    ]),
  );
}

// Form text → JSON value. Values that do not parse (numbers, JSON) are sent
// as text so the backend, which owns type checking, reports the problem.
/** The form value of a parameter; "" before the inputs are initialized. */
const inputValue = (inputs: Record<string, InputValue>, name: string): InputValue => {
  const value = inputs[name];
  return value === undefined ? "" : value;
};

function toArgument(parameter: Parameter, value: InputValue, shapes: DataclassShape[]): unknown {
  if (value === null || typeof value === "boolean") return value;
  if (isStructured(parameter.type, shapes)) {
    try {
      return JSON.parse(value) as unknown;
    } catch {
      return value;
    }
  }
  const type = formType(parameter.type);
  if (type === "Integer" || type === "Float") {
    const trimmed = value.trim();
    const number = Number(trimmed);
    return trimmed !== "" && Number.isFinite(number) ? number : value;
  }
  return value;
}

/** Diagnostics; those about an item open it when clicked. */
export function DiagnosticList({
  diagnostics,
  onOpen,
}: {
  diagnostics: Diagnostic[];
  onOpen?: ((diagnostic: Diagnostic) => void) | undefined;
}) {
  if (diagnostics.length === 0) return null;
  return (
    <ul className="diagnostics">
      {diagnostics.map((d, i) => {
        const content = (
          <>
            <span className="severity">{d.severity}</span> {d.message}{" "}
            <code className="muted">{d.code}</code>
          </>
        );
        return (
          <li key={i} className={d.severity}>
            {onOpen && d.component_id ? (
              <button
                type="button"
                className="diagnostic-link"
                title="Open"
                onClick={() => onOpen(d)}
              >
                {content}
              </button>
            ) : (
              content
            )}
          </li>
        );
      })}
    </ul>
  );
}

function problemCount(diagnostics: Diagnostic[]): string {
  const errors = diagnostics.filter((d) => d.severity === "error").length;
  const warnings = diagnostics.length - errors;
  const plural = (n: number, word: string) => `${n} ${word}${n === 1 ? "" : "s"}`;
  return [errors && plural(errors, "error"), warnings && plural(warnings, "warning")]
    .filter(Boolean)
    .join(", ");
}

/** Copy text to the clipboard (no-op where the browser forbids it). */
function CopyButton({ text, label }: { text: string; label: string }) {
  const [copied, setCopied] = useState(false);
  return (
    <button
      type="button"
      className="link copy-button"
      aria-label={label}
      onClick={() => {
        void navigator.clipboard?.writeText(text).then(() => {
          setCopied(true);
          setTimeout(() => setCopied(false), 1500);
        });
      }}
    >
      {copied ? "copied" : "copy"}
    </button>
  );
}

function StatusSummary({
  status,
  onOpenDiagnostic,
  onShowProblems,
}: {
  status: BuildStatus;
  onOpenDiagnostic?: ((diagnostic: Diagnostic) => void) | undefined;
  /** If set, diagnostics are listed in the Problems tab, not here. */
  onShowProblems?: (() => void) | undefined;
}) {
  if (status.kind === "idle") {
    return <p className="muted">Validate or build the saved project.</p>;
  }
  if (status.kind === "building") {
    return <p role="status">Building…</p>;
  }
  const ok = status.kind === "validated" ? status.valid : status.success;
  const label =
    status.kind === "validated"
      ? ok
        ? "Validation passed."
        : "Validation failed."
      : ok
        ? "Build succeeded."
        : "Build failed.";
  return (
    <>
      <p className={ok ? "result-ok" : "result-error"} role="status">
        {label}
      </p>
      {onShowProblems ? (
        status.diagnostics.length > 0 && (
          <button type="button" className="link" onClick={onShowProblems}>
            {problemCount(status.diagnostics)} · show problems
          </button>
        )
      ) : (
        <DiagnosticList diagnostics={status.diagnostics} onOpen={onOpenDiagnostic} />
      )}
    </>
  );
}

const STATUS_LABEL: Record<MethodProgress["status"], string> = {
  pending: "waiting",
  generating: "generating…",
  completed: "done",
  cached: "cached",
  failed: "failed",
};

function BuildConsole({
  state,
  onOpenMethod,
}: {
  state: ConsoleState;
  onOpenMethod?: ((owner: string) => void) | undefined;
}) {
  if (!state.provider) return null;
  const count = (s: MethodProgress["status"]) =>
    state.methods.filter((m) => m.status === s).length;
  const repairs = state.methods.reduce((n, m) => n + m.repairs.length, 0);
  return (
    <div className="build-console" aria-label="Build console">
      <p className="muted">
        Provider: <strong>{state.provider}</strong>
        {state.model ? ` · model ${state.model}` : ""}
        {state.reasoningEffort ? ` · reasoning ${state.reasoningEffort}` : ""}
      </p>
      {state.totals ? (
        <p className="muted" aria-label="Build statistics">
          {state.totals.generated} generated · {state.totals.cached} cached ·{" "}
          {state.totals.providerCalls} provider call{state.totals.providerCalls === 1 ? "" : "s"} ·{" "}
          {state.totals.failed} failed
          {repairs > 0 ? ` · ${repairs} repair attempt${repairs === 1 ? "" : "s"}` : ""}
        </p>
      ) : (
        state.methods.length > 0 && (
          <p className="muted">
            {count("completed") + count("cached")} done · {count("generating")} generating ·{" "}
            {count("pending")} waiting · {count("failed")} failed
          </p>
        )
      )}
      <ul className="methods">
        {state.methods.map((m) => (
          <li key={`${m.component}.${m.method}`} className={m.status}>
            <div className="method-line">
              {onOpenMethod && m.status === "failed" ? (
                <button type="button" className="link" onClick={() => onOpenMethod(m.component)}>
                  <code>
                    {m.component}.{m.method}
                  </code>
                </button>
              ) : (
                <code>
                  {m.component}.{m.method}
                </code>
              )}
              <span className="method-status">
                {STATUS_LABEL[m.status]}
                {m.attempts > 1 ? ` (attempt ${m.attempts})` : ""}
              </span>
            </div>
            {m.repairs.map((problems, i) => (
              <div key={i} className="repair">
                Attempt {i + 1} rejected: {problems.join(" ")}
              </div>
            ))}
            {m.reason && (
              <div className="reason">
                {m.reason} <CopyButton text={m.reason} label={`Copy error of ${m.component}.${m.method}`} />
              </div>
            )}
          </li>
        ))}
      </ul>
      {state.messages.map((message, i) => (
        <p key={i} className="muted">
          {message}
        </p>
      ))}
    </div>
  );
}

/** Build progress, result and diagnostics (left sidebar; collapsible). */
export function BuildOutput({
  buildConsole = emptyConsole,
  status,
  open = true,
  onToggle,
  onOpenDiagnostic,
  onOpenMethod,
  onShowProblems,
}: {
  buildConsole?: ConsoleState;
  status: BuildStatus;
  open?: boolean;
  onToggle?: () => void;
  onOpenDiagnostic?: (diagnostic: Diagnostic) => void;
  /** Opens a component or dataclass by name (failed methods). */
  onOpenMethod?: (owner: string) => void;
  onShowProblems?: () => void;
}) {
  return (
    <section className="build-output" aria-label="Build output">
      <div className="tree-header">
        <button
          type="button"
          className="section-toggle"
          aria-expanded={open}
          aria-label={open ? "Hide output" : "Show output"}
          onClick={onToggle}
        >
          <span className="folder-toggle-icon">{open ? "▾" : "▸"}</span>
          <h3>Build output</h3>
        </button>
      </div>
      {open && (
        <>
          <BuildConsole state={buildConsole} onOpenMethod={onOpenMethod} />
          <StatusSummary
            status={status}
            onOpenDiagnostic={onOpenDiagnostic}
            onShowProblems={onShowProblems}
          />
        </>
      )}
    </section>
  );
}

interface BuildPanelProps {
  build: Build | null;
  /** Previous successful builds of the project, newest first. */
  history?: BuildManifest[];
  onSelectBuild?: (buildId: string) => void;
  /** The source changed since this build was made. */
  stale?: boolean;
  runResult: RunResult | null;
  running: boolean;
  onRun: (args: Record<string, unknown>) => void;
  onClose?: () => void;
  /** Layer 9: Run / Tests tabs and the last test report; Layer 11: Problems. */
  tab?: RunTab;
  onTab?: (tab: RunTab) => void;
  /** Diagnostics of the last validation or build. */
  problems?: Diagnostic[];
  onOpenDiagnostic?: (diagnostic: Diagnostic) => void;
  /** Items changed since this build (from its stored source), if known. */
  changedSinceBuild?: number | null;
  testReport?: TestReport | null;
  onOpenTest?: (ownerId: string) => void;
}

/** The Run panel at the bottom (like a terminal): inputs left, result right. */
export function BuildPanel({
  build,
  history = [],
  onSelectBuild,
  stale = false,
  runResult,
  running,
  onRun,
  onClose,
  tab = "run",
  onTab,
  testReport = null,
  onOpenTest,
  problems = [],
  onOpenDiagnostic,
  changedSinceBuild = null,
}: BuildPanelProps) {
  const manifest = build?.manifest ?? null;
  const show = (type: string) => displayType(type, manifest?.dataclasses ?? []);
  const parameters = manifest?.entry_parameters ?? [];
  const [inputs, setInputs] = useState<Record<string, InputValue>>({});

  // A new build resets the inputs, but keeps what was typed for parameters
  // whose name and type did not change (e.g. when switching builds).
  const previousParameters = useRef<Parameter[]>([]);
  useEffect(() => {
    const next = manifest?.entry_parameters ?? [];
    const fresh = initialInputs(next, manifest?.dataclasses ?? []);
    const kept = new Set(
      previousParameters.current
        .filter((p) => next.some((n) => n.name === p.name && n.type === p.type))
        .map((p) => p.name),
    );
    previousParameters.current = next;
    setInputs((current) =>
      Object.fromEntries(
        Object.entries(fresh).map(([name, value]) => [
          name,
          kept.has(name) && current[name] !== undefined ? current[name] : value,
        ]),
      ),
    );
  }, [manifest]);

  const run = () =>
    onRun(
      Object.fromEntries(
        parameters.map((p) => [p.name, toArgument(p, inputValue(inputs, p.name), manifest?.dataclasses ?? [])]),
      ),
    );

  return (
    <section className="run-panel" aria-label="Run panel">
      <header className="run-panel-header">
        {onTab ? (
          <div className="run-tabs" role="tablist">
            <button
              type="button"
              role="tab"
              aria-selected={tab === "run"}
              className={tab === "run" ? "active" : ""}
              onClick={() => onTab("run")}
            >
              Run
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={tab === "tests"}
              className={tab === "tests" ? "active" : ""}
              onClick={() => onTab("tests")}
            >
              Tests
              {testReport ? ` ${testReport.summary.passed}/${testReport.summary.total}` : ""}
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={tab === "problems"}
              className={tab === "problems" ? "active" : ""}
              onClick={() => onTab("problems")}
            >
              Problems
              {problems.length > 0 && " "}
              {problems.length > 0 && <span className="tab-count">{problems.length}</span>}
            </button>
          </div>
        ) : (
          <h3>Run</h3>
        )}
        {manifest && (
          <span className="muted run-signature">
            {manifest.entry_method}(
            {parameters.map((p) => `${p.name}: ${show(p.type)}`).join(", ")}) →{" "}
            {show(manifest.entry_returns)}
          </span>
        )}
        {manifest && history.length > 1 && onSelectBuild ? (
          <select
            aria-label="Build to run"
            className="build-select"
            value={manifest.id}
            onChange={(e) => onSelectBuild(e.target.value)}
          >
            {history.map((b, i) => (
              <option key={b.id} value={b.id}>
                {new Date(b.created_at).toLocaleString()} · {b.provider} · {b.statistics.generated}{" "}
                generated, {b.statistics.cached} cached · {b.id.slice(0, 8)}
                {b.composition !== "default" ? ` · ${b.composition}` : ""}
                {i === 0 ? " (latest)" : ""}
              </option>
            ))}
          </select>
        ) : (
          manifest && (
            <span className="muted">
              build <code>{manifest.id.slice(0, 8)}</code>
            </span>
          )
        )}
        {manifest && stale && (
          <span className="badge stale" title="The source changed since this build. Build again to include the changes.">
            {changedSinceBuild
              ? `${changedSinceBuild} item${changedSinceBuild === 1 ? "" : "s"} changed since this build`
              : "out of date"}
          </span>
        )}
        {manifest && (
          <span className="muted build-stats" title="Methods generated / reused from the cache">
            {manifest.statistics.generated} generated · {manifest.statistics.cached} cached ·{" "}
            {manifest.statistics.duration_ms} ms
          </span>
        )}
        <span className="spacer" />
        {onClose && (
          <button
            type="button"
            className="icon"
            aria-label="Close run panel"
            title="Close"
            onClick={onClose}
          >
            ✕
          </button>
        )}
      </header>
      {tab === "problems" ? (
        <div className="problems" aria-label="Problems">
          {problems.length === 0 ? (
            <p className="muted run-empty">No problems in the last validation or build.</p>
          ) : (
            <DiagnosticList diagnostics={problems} onOpen={onOpenDiagnostic} />
          )}
        </div>
      ) : tab === "tests" ? (
        <TestReportView report={testReport} onOpen={onOpenTest} />
      ) : !build || !manifest ? (
        <p className="muted run-empty">Build the project to run it.</p>
      ) : (
        <div className="run-body">
          <div className="run-inputs">
            {parameters.map((p) => (
              <label key={p.name} className="field">
                <span>
                  {p.name}: {show(p.type)}
                </span>
                {isStructured(p.type, manifest?.dataclasses ?? []) ? (
                  <textarea
                    aria-label={`Argument ${p.name}`}
                    className="json-input"
                    spellCheck={false}
                    rows={Math.min(12, String(inputs[p.name] ?? "").split("\n").length)}
                    value={String(inputs[p.name] ?? "")}
                    onChange={(e) => setInputs({ ...inputs, [p.name]: e.target.value })}
                  />
                ) : (
                  <span className="scalar-input">
                    {enumOf(p.type, manifest?.dataclasses ?? []) ? (
                      <select
                        aria-label={`Argument ${p.name}`}
                        value={typeof inputs[p.name] === "string" ? String(inputs[p.name]) : ""}
                        disabled={inputs[p.name] === null}
                        onChange={(e) => setInputs({ ...inputs, [p.name]: e.target.value })}
                      >
                        {enumOf(p.type, manifest?.dataclasses ?? [])?.values.map((v) => (
                          <option key={v} value={v}>
                            {v}
                          </option>
                        ))}
                      </select>
                    ) : formType(p.type) === "Boolean" ? (
                      <input
                        type="checkbox"
                        aria-label={`Argument ${p.name}`}
                        checked={inputs[p.name] === true}
                        onChange={(e) => setInputs({ ...inputs, [p.name]: e.target.checked })}
                      />
                    ) : (
                      <input
                        aria-label={`Argument ${p.name}`}
                        inputMode={formType(p.type) === "String" ? "text" : "decimal"}
                        placeholder={inputs[p.name] === null ? "None" : PLACEHOLDER[formType(p.type)]}
                        title={formType(p.type) === "DateTime" ? "UTC, e.g. 2026-12-20T14:30:00Z" : undefined}
                        value={typeof inputs[p.name] === "string" ? String(inputs[p.name]) : ""}
                        onChange={(e) => setInputs({ ...inputs, [p.name]: e.target.value })}
                      />
                    )}
                    {optionalItem(p.type) && (
                      <span className="none-toggle">
                        <input
                          type="checkbox"
                          aria-label={`${p.name} is None`}
                          checked={inputs[p.name] === null}
                          onChange={(e) =>
                            setInputs({
                              ...inputs,
                              [p.name]: e.target.checked
                                ? null
                                : formType(p.type) === "Boolean"
                                  ? false
                                  : (enumOf(p.type, manifest?.dataclasses ?? [])?.values[0] ?? ""),
                            })
                          }
                        />
                        None
                      </span>
                    )}
                  </span>
                )}
              </label>
            ))}
            {parameters.length === 0 && <p className="muted">No arguments.</p>}
            <button type="button" className="primary" onClick={run} disabled={running}>
              {running ? "Running…" : "Run"}
            </button>
          </div>
          <div className="run-output">
            {runResult ? (
              <RunResultView result={runResult} />
            ) : (
              <p className="muted">The result appears here.</p>
            )}
          </div>
        </div>
      )}
    </section>
  );
}

function TestReportView({
  report,
  onOpen,
}: {
  report: TestReport | null;
  onOpen: ((ownerId: string) => void) | undefined;
}) {
  if (!report) {
    return <p className="muted run-empty">Press Test to build and run all tests.</p>;
  }
  const { summary } = report;
  const problems = report.results.filter((r) => r.status !== "passed");
  return (
    <div className="test-report" aria-label="Test report">
      <p className={summary.failed + summary.errors > 0 ? "result-error" : "result-ok"}>
        {summary.passed} of {summary.total} passed
        {summary.failed ? ` · ${summary.failed} failed` : ""}
        {summary.errors ? ` · ${summary.errors} errors` : ""}
        {summary.skipped ? ` · ${summary.skipped} skipped` : ""}
        <span className="muted"> · {report.composition} composition · {summary.duration_ms} ms</span>
      </p>
      {summary.total === 0 && <p className="muted">No tests yet. Add one with ✓+ on a method.</p>}
      <ul>
        {problems.map((r, i) => (
          <li key={i} className={r.status}>
            <button type="button" className="link" onClick={() => onOpen?.(r.owner_id)}>
              {r.owner}.{r.method}
            </button>
            <span>"{r.name}"</span>
            {r.status === "failed" && (r.failure || r.expected_failure) ? (
              <span className="result-error">
                expected {r.expected_failure ?? JSON.stringify(r.expected)}, got{" "}
                {r.failure ? `error ${r.failure}` : JSON.stringify(r.actual)}
              </span>
            ) : r.status === "failed" ? (
              <span className="result-error">
                expected {JSON.stringify(r.expected)}, got {JSON.stringify(r.actual)}
              </span>
            ) : (
              <span className={r.status === "skipped" ? "muted" : "result-error"}>
                {r.status}: {r.error}
              </span>
            )}
          </li>
        ))}
      </ul>
    </div>
  );
}

function RunResultView({ result }: { result: RunResult }) {
  return (
    <div className="run-result" aria-label="Run result">
      {result.status === "success" ? (
        <>
          <span className="result-ok">Result</span>
          <pre className="code">
            {typeof result.value === "string"
              ? result.value
              : JSON.stringify(result.value, null, 2)}
          </pre>
        </>
      ) : result.status === "failed" ? (
        <>
          <span className="result-failed">Failed with a declared error</span>
          <pre className="code">{result.error}</pre>
        </>
      ) : (
        <>
          <span className="result-error">
            {result.status === "timeout"
              ? "Timed out"
              : result.status === "unavailable"
                ? "Runtime unavailable"
                : "Error"}
          </span>
          <pre className="code">{result.error}</pre>
        </>
      )}
      {result.stdout && (
        <>
          <span className="muted">stdout</span>
          <pre className="code">{result.stdout}</pre>
        </>
      )}
      {result.stderr && (
        <>
          <span className="muted">stderr</span>
          <pre className="code">{result.stderr}</pre>
        </>
      )}
      <span className="muted">
        {result.duration_ms} ms
        {result.exit_code !== null ? ` · exit code ${result.exit_code}` : ""}
      </span>
    </div>
  );
}
