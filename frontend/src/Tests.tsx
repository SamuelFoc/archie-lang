import { createContext, useContext } from "react";

import type { Method, MethodTest, TestResult } from "./api/types";

/** Results of the last test run, by `<owner id>.<method>.<test name>`. */
export const TestResultsContext = createContext<Map<string, TestResult>>(new Map());

export const resultKey = (owner: string, method: string, name: string) =>
  `${owner}.${method}.${name}`;

/** A neutral starting literal for a type, e.g. `""` for String. */
export function emptyLiteral(type: string): string {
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
                <input
                  aria-label="Test receiver"
                  className="code-input literal"
                  value={test.receiver}
                  placeholder="Value(...)"
                  style={width(test.receiver || "Value(...)")}
                  spellCheck={false}
                  title="The value the method is called on"
                  onChange={(e) => update(index, { ...test, receiver: e.target.value })}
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
                  <input
                    aria-label={`Test argument ${p.name}`}
                    className="code-input literal"
                    value={value}
                    style={width(value)}
                    spellCheck={false}
                    onChange={(e) =>
                      update(index, {
                        ...test,
                        arguments: { ...test.arguments, [p.name]: e.target.value },
                      })
                    }
                  />
                </span>
              );
            })}
            <span className="punct">)</span>
            <span className="punct arrow">→</span>
            {method.returns === "Void" ? (
              <span className="muted">succeeds</span>
            ) : (
              <input
                aria-label="Expected value"
                className="code-input literal"
                value={test.expected}
                style={width(test.expected)}
                spellCheck={false}
                onChange={(e) => update(index, { ...test, expected: e.target.value })}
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
        ✗ got {JSON.stringify(result.actual)}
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
