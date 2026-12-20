import { createContext, useContext, useRef } from "react";

import { useFitHeight } from "./fitHeight";

import type { Method, MethodTest, TestResult } from "./api/types";

/** Results of the last test run, by `<owner id>.<method>.<test name>`. */
export const TestResultsContext = createContext<Map<string, TestResult>>(new Map());

export const resultKey = (owner: string, method: string, name: string) =>
  `${owner}.${method}.${name}`;

/** A neutral starting literal for a type, e.g. `""` for String. */
export function emptyLiteral(type: string): string {
  if (type.startsWith("Optional[")) return "None";
  if (type === "String") return '""';
  if (type === "Integer") return "0";
  if (type === "Float") return "0.0";
  if (type === "Boolean") return "False";
  if (type.startsWith("List[")) return "[]";
  if (type.startsWith("Map[")) return "{}";
  return "";
}

export function newTest(method: Method): MethodTest {
  let n = method.tests.length + 1;
  while (method.tests.some((t) => t.name === `test ${n}`)) n++;
  return {
    name: `test ${n}`,
    arguments: Object.fromEntries(method.parameters.map((p) => [p.name, emptyLiteral(p.type)])),
    expected: method.returns === "Void" ? "" : emptyLiteral(method.returns),
    receiver: "",
  };
}

interface TestsProps {
  ownerId: string;
  method: Method;
  /** Dataclass methods are called on a receiver value. */
  receiver: boolean;
  onChange: (tests: MethodTest[]) => void;
}

const width = (text: string, min = 2) => ({ width: `${Math.max(text.length, min) + 0.3}ch` });

/** A literal: as wide as its text, wrapping (and growing) when it does not
 * fit the line. Enter does not insert line breaks. */
function LiteralInput({
  value,
  onValue,
  ...props
}: Omit<React.TextareaHTMLAttributes<HTMLTextAreaElement>, "value" | "onChange"> & {
  value: string;
  onValue: (value: string) => void;
}) {
  const ref = useRef<HTMLTextAreaElement>(null);
  useFitHeight(ref, value);
  return (
    <textarea
      ref={ref}
      rows={1}
      className="code-input literal literal-input"
      value={value}
      style={{ width: `calc(${Math.max((value || String(props.placeholder ?? "")).length, 2) + 0.5}ch + 2px)` }}
      spellCheck={false}
      onChange={(e) => onValue(e.target.value.replace(/\n/g, " "))}
      onKeyDown={(e) => {
        if (e.key === "Enter") e.preventDefault();
      }}
      {...props}
    />
  );
}

/** `test "name": method(param=literal) → expected` lines with results. */
export function Tests({ ownerId, method, receiver, onChange }: TestsProps) {
  const results = useContext(TestResultsContext);
  if (method.tests.length === 0) return null;
  const update = (index: number, test: MethodTest) =>
    onChange(method.tests.map((t, i) => (i === index ? test : t)));

  return (
    <div className="tests" aria-label={`Tests of ${method.name}`}>
      {method.tests.map((test, index) => {
        const result = results.get(resultKey(ownerId, method.name, test.name));
        return (
          <div className="decl test-row" key={index} data-test={index}>
            <span className="decl-keyword test-keyword">test</span>
            <span className="punct">"</span>
            <input
              aria-label="Test name"
              className="code-input test-name"
              value={test.name}
              style={width(test.name, 4)}
              spellCheck={false}
              onChange={(e) => update(index, { ...test, name: e.target.value })}
            />
            <span className="punct colon">":</span>
            {receiver && (
              <>
                <LiteralInput
                  aria-label="Test receiver"
                  value={test.receiver}
                  placeholder="Value(...)"
                  title="The value the method is called on"
                  onValue={(receiver) => update(index, { ...test, receiver })}
                />
                <span className="punct">.</span>
              </>
            )}
            <span className="method-name test-method">{method.name}</span>
            <span className="punct">(</span>
            {method.parameters.map((p, i) => {
              const value = test.arguments[p.name] ?? "";
              return (
                <span className="parameter" key={p.name}>
                  {i > 0 && <span className="punct comma">,</span>}
                  <span className="var-name">{p.name}</span>
                  <span className="punct">=</span>
                  <LiteralInput
                    aria-label={`Test argument ${p.name}`}
                    value={value}
                    onValue={(v) =>
                      update(index, { ...test, arguments: { ...test.arguments, [p.name]: v } })
                    }
                  />
                </span>
              );
            })}
            <span className="punct">)</span>
            <span className="punct arrow">→</span>
            {method.returns === "Void" && method.fails.length === 0 && !test.expected ? (
              <span className="muted">succeeds</span>
            ) : (
              <LiteralInput
                aria-label="Expected value"
                value={test.expected}
                placeholder={method.returns === "Void" ? "succeeds" : undefined}
                title='The expected value, or a declared error such as InvalidOrder(reason="empty")'
                onValue={(expected) => update(index, { ...test, expected })}
              />
            )}
            {result && <TestOutcome result={result} />}
            <span className="spacer" />
            <button
              type="button"
              className="icon danger mini test-remove"
              aria-label={`Delete test ${test.name}`}
              title="Delete test"
              onClick={() => onChange(method.tests.filter((_, i) => i !== index))}
            >
              ✕
            </button>
          </div>
        );
      })}
    </div>
  );
}

function TestOutcome({ result }: { result: TestResult }) {
  if (result.status === "passed") {
    return (
      <span className="test-outcome passed" aria-label="Test passed" title="Passed">
        ✓
      </span>
    );
  }
  if (result.status === "failed") {
    return (
      <span className="test-outcome failed" aria-label="Test failed" title="Failed">
        ✗ got {result.failure ? `error ${result.failure}` : JSON.stringify(result.actual)}
      </span>
    );
  }
  return (
    <span
      className={`test-outcome ${result.status}`}
      aria-label={result.status === "skipped" ? "Test skipped" : "Test error"}
      title={result.error ?? result.status}
    >
      {result.status === "skipped" ? "skipped" : `⚠ ${result.error ?? "error"}`}
    </span>
  );
}
