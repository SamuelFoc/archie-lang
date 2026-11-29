import { useEffect, useState } from "react";

import type { Build, Diagnostic, Parameter, RunResult } from "./api/types";
import type { ConsoleState, MethodProgress } from "./buildConsole";
import { emptyConsole } from "./buildConsole";

export type BuildStatus =
  | { kind: "idle" }
  | { kind: "building" }
  | { kind: "validated"; valid: boolean; diagnostics: Diagnostic[] }
  | { kind: "built"; success: boolean; diagnostics: Diagnostic[] };

type InputValue = string | boolean;

function initialInputs(parameters: Parameter[]): Record<string, InputValue> {
  return Object.fromEntries(
    parameters.map((p) => [p.name, p.type === "Boolean" ? false : ""]),
  );
}

// Form text → JSON value. Numbers that do not parse are sent as text so the
// backend (which owns type checking) reports the problem.
function toArgument(parameter: Parameter, value: InputValue): unknown {
  if (typeof value === "boolean") return value;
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
      {state.methods.length > 0 && (
        <p className="muted">
          {count("completed")} done · {count("generating")} generating · {count("pending")}{" "}
          waiting · {count("failed")} failed · {repairs} repair attempt{repairs === 1 ? "" : "s"}
        </p>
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

interface BuildPanelProps {
  buildConsole?: ConsoleState;
  status: BuildStatus;
  build: Build | null;
  runResult: RunResult | null;
  running: boolean;
  onRun: (args: Record<string, unknown>) => void;
}

export function BuildPanel({
  buildConsole = emptyConsole,
  status,
  build,
  runResult,
  running,
  onRun,
}: BuildPanelProps) {
  const manifest = build?.manifest ?? null;
  const parameters = manifest?.entry_parameters ?? [];
  const [inputs, setInputs] = useState<Record<string, InputValue>>({});
  const [file, setFile] = useState<string | null>(null);

  useEffect(() => {
    setInputs(initialInputs(manifest?.entry_parameters ?? []));
    setFile(
      manifest?.files.find((f) => f !== "archie_main.py" && !f.endsWith("__init__.py")) ?? null,
    );
  }, [manifest]);

  const run = () =>
    onRun(
      Object.fromEntries(
        parameters.map((p) => [p.name, toArgument(p, inputs[p.name] ?? "")]),
      ),
    );

  return (
    <aside className="build-panel" aria-label="Build panel">
      <section>
        <h3>Build output</h3>
        <BuildConsole state={buildConsole} />
        <StatusSummary status={status} />
      </section>

      {build && manifest && (
        <>
          <section>
            <h3>Run</h3>
            <p className="muted">
              {manifest.entry_method}(
              {parameters.map((p) => `${p.name}: ${p.type}`).join(", ")}) →{" "}
              {manifest.entry_returns} · build <code>{manifest.id.slice(0, 8)}</code>
            </p>
            {parameters.map((p) => (
              <label key={p.name} className="field">
                <span>
                  {p.name}: {p.type}
                </span>
                {p.type === "Boolean" ? (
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
            <button type="button" className="primary" onClick={run} disabled={running}>
              {running ? "Running…" : "Run"}
            </button>
            {runResult && <RunResultView result={runResult} />}
          </section>

          <section>
            <h3>Generated Python</h3>
            <div className="tabs" role="tablist">
              {manifest.files.map((name) => (
                <button
                  key={name}
                  type="button"
                  role="tab"
                  aria-selected={file === name}
                  className={file === name ? "selected" : ""}
                  onClick={() => setFile(name)}
                >
                  {name}
                </button>
              ))}
            </div>
            {file && (
              <pre className="code" aria-label="Generated source">
                {build.sources[file]}
              </pre>
            )}
          </section>
        </>
      )}
    </aside>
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
              : JSON.stringify(result.value)}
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
