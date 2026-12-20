import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { describe, expect, it } from "vitest";

import { CompositionEditor } from "./CompositionEditor";
import { startAdding } from "./testUtils";
import type { Composition, Project } from "./api/types";

const base: Project = {
  schema_version: 1, enums: [], errors: [], name: "P", root_component: "checkout", entry_method: "run", folders: [],
  dataclasses: [],
  interfaces: [{ id: "discount-policy", name: "DiscountPolicy", description: "", folder: "", methods: [] }],
  composition: { instances: [], bindings: [] },
  compositions: {},
  components: [
    { id: "percent-discount", name: "PercentDiscount", description: "", folder: "", implements: ["discount-policy"],
      dependencies: [], settings: [{ name: "percent", type: "Integer", default: "10", description: "" }],
      state: [], methods: [] },
    { id: "no-discount", name: "NoDiscount", description: "", folder: "", implements: ["discount-policy"],
      dependencies: [], settings: [], state: [], methods: [] },
  ],
};

function Harness({ onComposition }: { onComposition: (c: Composition) => void }) {
  const [project, setProject] = useState(base);
  return (
    <CompositionEditor
      project={project}
      takenIds={project.components.map((c) => c.id)}
      onNavigate={() => {}}
      onChange={(composition) => {
        setProject({ ...project, composition });
        onComposition(composition);
      }}
    />
  );
}

describe("CompositionEditor", () => {
  it("adds an instance with overridden settings and binds the interface", async () => {
    const user = userEvent.setup();
    let latest: Composition = base.composition;
    render(<Harness onComposition={(c) => (latest = c)} />);

    await startAdding(user, "instance");
    await user.type(screen.getByLabelText("New instance name"), "summerSale{Enter}");
    expect(latest.instances).toEqual([
      { id: "summer-sale", name: "summerSale", component: "percent-discount", settings: {} },
    ]);
    const percent = screen.getByLabelText("Setting percent");
    expect(percent).toHaveAttribute("placeholder", "10");
    await user.type(percent, "20");
    expect(latest.instances[0]?.settings).toEqual({ percent: "20" });
    await user.clear(percent);
    expect(latest.instances[0]?.settings).toEqual({}); // Empty keeps the default.
    await user.type(percent, "20");

    await startAdding(user, "bind");
    await user.type(screen.getByRole("combobox", { name: "New binding" }), "DiscountPolicy");
    await user.keyboard("{Enter}");
    expect(latest.bindings).toEqual([{ type: "discount-policy", target: "percent-discount", targets: null }]);

    // The target picker offers implementations, including instances.
    const target = screen.getByRole("combobox", { name: "Binding target for DiscountPolicy" });
    await user.clear(target);
    await user.type(target, "summer{Enter}");
    expect(latest.bindings[0]?.target).toBe("summer-sale");
  });

  it("edits map bindings", async () => {
    const user = userEvent.setup();
    let latest: Composition = base.composition;
    render(<Harness onComposition={(c) => (latest = c)} />);

    await startAdding(user, "bind");
    await user.type(screen.getByRole("combobox", { name: "New binding" }), "Map{Enter}");
    expect(latest.bindings).toEqual([{ type: "Map[String, discount-policy]", target: null, targets: {} }]);

    await user.type(screen.getByLabelText("New map key"), "basic{Enter}");
    const basic = screen.getByRole("combobox", { name: "Target for basic" });
    await user.clear(basic);
    await user.type(basic, "NoDis{Enter}");
    await user.type(screen.getByLabelText("New map key"), "premium{Enter}");
    expect(latest.bindings[0]?.targets).toEqual({ basic: "no-discount", premium: "percent-discount" });
  });
});
