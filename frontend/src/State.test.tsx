import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { describe, expect, it } from "vitest";

import { ComponentEditor } from "./ComponentEditor";
import { startAdding } from "./testUtils";
import type { Component } from "./api/types";

function Harness({ initial, onState }: { initial: Component; onState: (c: Component) => void }) {
  const [component, setComponent] = useState(initial);
  return (
    <ComponentEditor
      component={component}
      components={[component]}
      dataclasses={[]}
      isRoot={false}
      entryName={null}
      onMakeEntry={() => {}}
      onChange={(c) => {
        setComponent(c);
        onState(c);
      }}
      onDelete={() => {}}
      onNavigate={() => {}}
    />
  );
}

const counter: Component = {
  id: "counter",
  name: "Counter",
  description: "Counts.",
  folder: "",
  implements: [],
  dependencies: [],
  settings: [],
  state: [],
  methods: [
    { name: "increment", description: "Add one.", parameters: [], returns: "Void",
      visibility: "public", uses: [], tests: [], fails: [] },
  ],
};

describe("component state", () => {
  it("declares state and method access", async () => {
    const user = userEvent.setup();
    let latest = counter;
    render(<Harness initial={counter} onState={(c) => (latest = c)} />);

    await startAdding(user, "state");
    await user.type(screen.getByLabelText("New state name"), "count{Enter}");
    expect(latest.state).toEqual([{ name: "count", type: "Integer", initial: "0", description: "" }]);
    await waitFor(() => expect(screen.getByRole("combobox", { name: "State type" })).toHaveFocus());

    const initial = screen.getByLabelText("Initial value");
    await user.clear(initial);
    await user.type(initial, "10");
    expect(latest.state[0]?.initial).toBe("10");

    // uses: pick the state, then toggle * (replace).
    const method = screen.getByRole("article", { name: "Method increment" });
    await user.hover(method);
    await user.type(screen.getByRole("combobox", { name: "Use state" }), "co{Enter}");
    expect(latest.methods[0]?.uses).toEqual([{ name: "count", writes: false }]);
    await user.click(screen.getByRole("button", { name: "Reads count" }));
    expect(latest.methods[0]?.uses).toEqual([{ name: "count", writes: true }]);
    expect(screen.getByRole("button", { name: "Replaces count" })).toHaveTextContent("*count");

    await user.click(screen.getByRole("button", { name: "Stop using count" }));
    expect(latest.methods[0]?.uses).toEqual([]);
  });

  it("hides uses on components without state", () => {
    render(<Harness initial={counter} onState={() => {}} />);
    expect(screen.queryByLabelText("State used")).toBeNull();
  });
});
