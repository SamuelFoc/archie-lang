import { fireEvent, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { ProjectTree } from "./ProjectTree";
import type { Project } from "./api/types";

const project: Project = {
  schema_version: 1, enums: [], errors: [], name: "P", root_component: "app", entry_method: "run",
  folders: ["billing"],
  interfaces: [],
  composition: { instances: [], bindings: [] },
  compositions: {},
  components: [
    { id: "app", name: "Application", description: "", folder: "", implements: [], dependencies: [], settings: [], state: [], methods: [] },
  ],
  dataclasses: [
    { id: "money", name: "Money", description: "", folder: "billing", fields: [], factories: [], methods: [] },
  ],
};

function dataTransfer() {
  const data: Record<string, string> = {};
  return {
    data,
    get types() { return Object.keys(data); },
    setData: (t: string, v: string) => { data[t] = v; },
    getData: (t: string) => data[t] ?? "",
    effectAllowed: "move",
  };
}

describe("ProjectTree", () => {
  it("creates entries from the header in the active folder", async () => {
    const user = userEvent.setup();
    const onCreateDataclass = vi.fn();
    const onChange = vi.fn();
    render(<ProjectTree project={project} selectedId={null} unreachable={new Set()}
      onSelect={() => {}} onChange={onChange} onCreateComponent={() => {}}
      onCreateDataclass={onCreateDataclass} />);

    await user.click(screen.getByText("📁 billing"));
    await user.click(screen.getByRole("button", { name: "New dataclass" }));
    await user.type(screen.getByLabelText("Add dataclass"), "Invoice{Enter}");
    expect(onCreateDataclass).toHaveBeenCalledWith("Invoice", "billing");

    await user.click(screen.getByRole("button", { name: "New folder" }));
    await user.type(screen.getByLabelText("Add folder"), "taxes{Enter}");
    expect(onChange.mock.calls[0]![0].folders).toEqual(["billing", "billing/taxes"]);

    // Escape cancels.
    await user.click(screen.getByRole("button", { name: "New component" }));
    await user.keyboard("{Escape}");
    expect(screen.queryByLabelText("Add component")).toBeNull();
  });

  it("shows folders with components and dataclasses", async () => {
    const onSelect = vi.fn();
    render(<ProjectTree project={project} selectedId={null} unreachable={new Set()}
      onSelect={onSelect} onChange={() => {}} onCreateComponent={() => {}} onCreateDataclass={() => {}} />);

    const billing = screen.getByRole("listitem", { name: "Folder billing" });
    await userEvent.click(within(billing).getByRole("button", { name: "Money" }));
    expect(onSelect).toHaveBeenCalledWith("money");

    await userEvent.click(screen.getByRole("button", { name: "Collapse billing" }));
    expect(screen.queryByRole("button", { name: "Money" })).toBeNull();
  });

  it("moves an item by dragging it onto a folder or the top level", () => {
    const onChange = vi.fn();
    render(<ProjectTree project={project} selectedId={null} unreachable={new Set()}
      onSelect={() => {}} onChange={onChange} onCreateComponent={() => {}} onCreateDataclass={() => {}} />);
    const transfer = dataTransfer();

    fireEvent.dragStart(screen.getByRole("button", { name: /^Application/ }), { dataTransfer: transfer });
    const row = screen.getByText("📁 billing").parentElement!;
    fireEvent.dragOver(row, { dataTransfer: transfer });
    fireEvent.drop(row, { dataTransfer: transfer });
    expect(onChange.mock.calls[0]![0].components[0].folder).toBe("billing");

    fireEvent.dragStart(screen.getByRole("button", { name: "Money" }), { dataTransfer: transfer });
    fireEvent.drop(screen.getByRole("tree", { name: "Project structure" }), { dataTransfer: transfer });
    expect(onChange.mock.calls[1]![0].dataclasses[0].folder).toBe("");
  });

  it("renames and removes folders", async () => {
    const user = userEvent.setup();
    const onChange = vi.fn();
    render(<ProjectTree project={project} selectedId={null} unreachable={new Set()}
      onSelect={() => {}} onChange={onChange} onCreateComponent={() => {}} onCreateDataclass={() => {}} />);

    await user.dblClick(screen.getByText("📁 billing"));
    const input = screen.getByLabelText("Folder name");
    await user.clear(input);
    await user.type(input, "money{Enter}");
    expect(onChange.mock.calls[0]![0].dataclasses[0].folder).toBe("money");

    await user.click(screen.getByRole("button", { name: "Remove folder billing" }));
    expect(onChange.mock.calls[1]![0].dataclasses[0].folder).toBe("");
  });
});
