import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { describe, expect, it } from "vitest";

import { TestResultsContext, Tests, emptyLiteral, newTest, resultKey } from "./Tests";
import type { Method, TestResult } from "./api/types";

const count: Method = {
  name: "count",
  fails: [],
  description: "Count words.",
  parameters: [{ name: "text", type: "String" }],
  returns: "Integer",
  visibility: "public",
  uses: [],
  tests: [{ name: "two words", arguments: { text: '"Hello world"' }, expected: "2", receiver: "" }],
};

function Harness({ results = new Map(), onTests }: {
  results?: Map<string, TestResult>;
  onTests?: (m: Method) => void;
}) {
  const [method, setMethod] = useState(count);
  return (
    <TestResultsContext.Provider value={results}>
      <Tests ownerId="word-counter" method={method} receiver={false}
        onChange={(tests) => { const m = { ...method, tests }; setMethod(m); onTests?.(m); }} />
    </TestResultsContext.Provider>
  );
}

const result = (status: TestResult["status"], actual: unknown = null): TestResult => ({
  owner_id: "word-counter", owner: "WordCounter", method: "count", name: "two words",
  status, expected: 2, actual, error: status === "error" ? "ValueError: boom" : null, failure: null, expected_failure: null, duration_ms: 1,
});

describe("Tests", () => {
  it("renders tests as calls and edits them", async () => {
    const user = userEvent.setup();
    let latest = count;
    render(<Harness onTests={(m) => (latest = m)} />);
    expect(screen.getByLabelText("Test name")).toHaveValue("two words");
    expect(screen.getByLabelText("Test argument text")).toHaveValue('"Hello world"');

    const expected = screen.getByLabelText("Expected value");
    await user.clear(expected);
    await user.type(expected, "3");
    expect(latest.tests[0]?.expected).toBe("3");

    await user.click(screen.getByRole("button", { name: "Delete test two words" }));
    expect(latest.tests).toEqual([]);
  });

  it("shows results inline", () => {
    const key = resultKey("word-counter", "count", "two words");
    const { rerender } = render(<Harness results={new Map([[key, result("passed", 2)]])} />);
    expect(screen.getByLabelText("Test passed")).toHaveTextContent("✓");
    rerender(<Harness results={new Map([[key, result("failed", 3)]])} />);
    expect(screen.getByLabelText("Test failed")).toHaveTextContent("got 3");
    rerender(<Harness results={new Map([[key, result("error")]])} />);
    expect(screen.getByLabelText("Test error")).toHaveTextContent("ValueError: boom");
  });

  it("prefills new tests with empty literals of the right types", () => {
    expect(newTest(count)).toEqual({
      name: "test 2", arguments: { text: '""' }, expected: "0", receiver: "",
    });
    expect(emptyLiteral("List[money]")).toBe("[]");
    expect(emptyLiteral("money")).toBe("");
    expect(emptyLiteral("Optional[String]")).toBe("None");
  });
});
