import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { describe, expect, it } from "vitest";

import { ComponentEditor } from "./ComponentEditor";
import { DataclassEditor, isNumeric } from "./DataclassEditor";
import { EnumEditor } from "./ValueTypeEditors";
import { startAdding } from "./testUtils";
import type { Component, Dataclass, EnumType } from "./api/types";

const calculator: Component = {
  id: "calculator",
  name: "Calculator",
  description: "Totals orders.",
  folder: "",
  implements: [],
  dependencies: [],
  settings: [],
  state: [],
  methods: [
    {
      name: "total",
      description: "",
      parameters: [],
      returns: "Decimal",
      visibility: "public",
      uses: [],
      tests: [],
      fails: [],
    },
  ],
};

function ComponentHarness({ onState }: { onState: (c: Component) => void }) {
  const [component, setComponent] = useState(calculator);
  return (
    <ComponentEditor
      component={component}
      components={[component]}
      dataclasses={[]}
      errors={[{ id: "invalid-order", name: "InvalidOrder" }]}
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

describe("fails", () => {
  it("declares and removes errors on a method", async () => {
    const user = userEvent.setup();
    let latest = calculator;
    render(<ComponentHarness onState={(c) => (latest = c)} />);
    await user.hover(screen.getByRole("article", { name: "Method total" }));
    await user.type(screen.getByRole("combobox", { name: "Add error" }), "Inv{Enter}");
    expect(latest.methods[0]?.fails).toEqual(["invalid-order"]);
    expect(screen.getByLabelText("Declared errors")).toHaveTextContent("InvalidOrder");
    await user.click(screen.getByRole("button", { name: "Stop failing with InvalidOrder" }));
    expect(latest.methods[0]?.fails).toEqual([]);
  });
});

describe("enums", () => {
  it("adds values", async () => {
    const user = userEvent.setup();
    let latest: EnumType = { id: "status", name: "Status", description: "", folder: "", values: [] };
    function Harness() {
      const [value, setValue] = useState(latest);
      return (
        <EnumEditor
          value={value}
          onChange={(v) => {
            setValue(v);
            latest = v;
          }}
          onDelete={() => {}}
        />
      );
    }
    render(<Harness />);
    await user.type(screen.getByLabelText("New value name"), "open{Enter}");
    expect(latest.values).toEqual([{ name: "open", description: "" }]);
    await startAdding(user, "value");
    await user.type(screen.getByLabelText("New value name"), "paid{Enter}");
    expect(latest.values.map((v) => v.name)).toEqual(["open", "paid"]);
  });
});

describe("constraints", () => {
  it("knows numeric types", () => {
    expect(isNumeric("Decimal")).toBe(true);
    expect(isNumeric("Optional[Integer]")).toBe(true);
    expect(isNumeric("String")).toBe(false);
  });

  it("edits min and max of numeric fields", async () => {
    const user = userEvent.setup();
    let latest: Dataclass = {
      id: "line",
      name: "Line",
      description: "",
      folder: "",
      factories: [],
      methods: [],
      fields: [
        { name: "quantity", type: "Integer", description: "", min: "", max: "" },
        { name: "label", type: "String", description: "", min: "", max: "" },
      ],
    };
    function Harness() {
      const [value, setValue] = useState(latest);
      return (
        <DataclassEditor
          dataclass={value}
          dataclasses={[value]}
          onChange={(v) => {
            setValue(v);
            latest = v;
          }}
          onDelete={() => {}}
        />
      );
    }
    render(<Harness />);
    expect(screen.getAllByLabelText("Minimum")).toHaveLength(1);
    await user.type(screen.getByLabelText("Minimum"), "1");
    expect(latest.fields[0]?.min).toBe("1");
  });
});
