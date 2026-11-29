import { useEffect, useState } from "react";

import type {
  Build,
  BuildManifest,
  DataclassShape,
  Diagnostic,
  Parameter,
  RunResult,
} from "./api/types";
import { displayType } from "./typeOptions";
import type { ConsoleState, MethodProgress } from "./buildConsole";
import { emptyConsole } from "./buildConsole";

export type BuildStatus =
  | { kind: "idle" }
  | { kind: "building" }
  | { kind: "validated"; valid: boolean; diagnostics: Diagnostic[] }
  | { kind: "built"; success: boolean; diagnostics: Diagnostic[] };

type InputValue = string | boolean;

const SCALARS = ["String", "Integer", "Float", "Boolean"];

/** Dataclass and List parameters are edited as JSON. */
const isStructured = (type: string) => !SCALARS.includes(type);

/** An example JSON value of a type, used to pre-fill structured inputs. */
function template(type: string, shapes: DataclassShape[], depth = 0): unknown {
  const list = /^List\[(.+)\]$/.exec(type);
  if (list?.[1]) return depth > 4 ? [] : [template(list[1], shapes, depth + 1)];
  if (type === "Integer") return 0;
  if (type === "Float") return 0.0;
  if (type === "Boolean") return false;
  if (type === "String") return "";
  const shape = shapes.find((d) => d.id === type);
  if (!shape || depth > 4) return {};
  return Object.fromEntries(shape.fields.map((f) => [f.name, template(f.type, shapes, depth + 1)]));
}

function initialInputs(parameters: Parameter[], shapes: DataclassShape[]): Record<string, InputValue> {
  return Object.fromEntries(
    parameters.map((p) => [
      p.name,
      p.type === "Boolean"
        ? false
        : isStructured(p.type)
          ? JSON.stringify(template(p.type, shapes), null, 2)
          : "",
    ]),
  );
}

// Form text → JSON value. Values that do not parse (numbers, JSON) are sent
// as text so the backend, which owns type checking, reports the problem.
function toArgument(parameter: Parameter, value: InputValue): unknown {
  if (typeof value === "boolean") return value;
  if (isStructured(parameter.type)) {
    try {
      return JSON.parse(value) as unknown;
    } catch {
      return value;
    }
  }
  if (parameter.type === "Integer" || parameter.type === "Float") {
    const trimmed = value.trim();
    const number = Number(trimmed);
    return trimmed !== "" && Number.isFinite(number) ? number : value;
  }
  return value;
}

function DiagnosticList({ diagnostics }: { diagnostics: Diagnostic[] }) {
  if (diagnostics.length === 0) return null;
  return (
    <ul className="diagnostics">
      {diagnostics.map((d, i) => (
        <li key={i} className={d.severity}>
          <span className="severity">{d.severity}</span> {d.message}{" "}
          <code className="muted">{d.code}</code>
        </li>
      ))}
    </ul>
  );
}

function StatusSummary({ status }: { status: BuildStatus }) {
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
      <DiagnosticList diagnostics={status.diagnostics} />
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

function BuildConsole({ state }: { state: ConsoleState }) {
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
              <code>
                {m.component}.{m.method}
              </code>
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
            {m.reason && <div className="reason">{m.reason}</div>}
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
}: {
  buildConsole?: ConsoleState;
  status: BuildStatus;
  open?: boolean;
  onToggle?: () => void;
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
          <BuildConsole state={buildConsole} />
          <StatusSummary status={status} />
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
}: BuildPanelProps) {
  const manifest = build?.manifest ?? null;
  const show = (type: string) => displayType(type, manifest?.dataclasses ?? []);
  const parameters = manifest?.entry_parameters ?? [];
  const [inputs, setInputs] = useState<Record<string, InputValue>>({});

  useEffect(() => {
    setInputs(initialInputs(manifest?.entry_parameters ?? [], manifest?.dataclasses ?? []));
  }, [manifest]);

  const run = () =>
    onRun(
      Object.fromEntries(
        parameters.map((p) => [p.name, toArgument(p, inputs[p.name] ?? "")]),
      ),
    );

  return (
    <section className="run-panel" aria-label="Run panel">
      <header className="run-panel-header">
        <h3>Run</h3>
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
                {b.id.slice(0, 8)} · {new Date(b.created_at).toLocaleTimeString()}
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
            out of date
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
      {!build || !manifest ? (
        <p className="muted run-empty">Build the project to run it.</p>
      ) : (
        <div className="run-body">
          <div className="run-inputs">
            {parameters.map((p) => (
              <label key={p.name} className="field">
                <span>
                  {p.name}: {show(p.type)}
                </span>
                {isStructured(p.type) ? (
                  <textarea
                    aria-label={`Argument ${p.name}`}
                    className="json-input"
                    spellCheck={false}
                    rows={Math.min(12, String(inputs[p.name] ?? "").split("\n").length)}
                    value={String(inputs[p.name] ?? "")}
                    onChange={(e) => setInputs({ ...inputs, [p.name]: e.target.value })}
                  />
                ) : p.type === "Boolean" ? (
                  <input
                    type="checkbox"
                    aria-label={`Argument ${p.name}`}
                    checked={inputs[p.name] === true}
                    onChange={(e) => setInputs({ ...inputs, [p.name]: e.target.checked })}
                  />
                ) : (
                  <input
                    aria-label={`Argument ${p.name}`}
                    inputMode={p.type === "String" ? "text" : "decimal"}
                    value={String(inputs[p.name] ?? "")}
                    onChange={(e) => setInputs({ ...inputs, [p.name]: e.target.value })}
                  />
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
