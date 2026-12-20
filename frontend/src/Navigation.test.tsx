import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { BuildPanel, DiagnosticList } from "./BuildPanel";
import { Methods } from "./Methods";
import { ProjectTree } from "./ProjectTree";
import { QuickOpen } from "./QuickOpen";
import { UsedBy } from "./UsedBy";
import type { Diagnostic, Method, Project } from "./api/types";

const method = (name: string, extra: Partial<Method> = {}): Method => ({
  name, description: "", parameters: [], returns: "String", visibility: "public", uses: [], tests: [], fails: [], ...extra,
});

const project: Project = {
  schema_version: 1, enums: [], errors: [], name: "P", root_component: "app", entry_method: "run", folders: [],
  interfaces: [], composition: { instances: [], bindings: [] }, compositions: {},
  components: [
    { id: "app", name: "Application", description: "", folder: "", implements: [],
      dependencies: [{ name: "counter", target: "word-counter" }], settings: [], state: [],
      methods: [method("run")] },
    { id: "word-counter", name: "WordCounter", description: "Counts words.", folder: "", implements: [],
      dependencies: [], settings: [], state: [], methods: [method("count")] },
  ],
  dataclasses: [],
};

const error: Diagnostic = {
  code: "missing_behavior", severity: "error", message: "WordCounter.count has no behavior description.",
  component_id: "word-counter", method: "count",
};

describe("QuickOpen", () => {
  it("searches and opens with the keyboard", async () => {
    const user = userEvent.setup();
    const onOpen = vi.fn();
    const onClose = vi.fn();
    render(<QuickOpen project={project} onOpen={onOpen} onClose={onClose} />);
    const input = screen.getByLabelText("Search the project");
    expect(input).toHaveFocus();
    await user.type(input, "count");
    const results = within(screen.getByRole("listbox", { name: "Search results" })).getAllByRole("option");
    expect(results[0]).toHaveTextContent("method");
    expect(results[0]).toHaveTextContent("count");
    await user.keyboard("{ArrowDown}{Enter}");
    expect(onOpen).toHaveBeenCalledWith(expect.objectContaining({ id: "word-counter" }));
    expect(onClose).toHaveBeenCalled();
  });

  it("closes on Escape", async () => {
    const user = userEvent.setup();
    const onClose = vi.fn();
    render(<QuickOpen project={project} onOpen={() => {}} onClose={onClose} />);
    await user.keyboard("{Escape}");
    expect(onClose).toHaveBeenCalled();
  });
});

describe("UsedBy", () => {
  it("lists reverse references that navigate", async () => {
    const user = userEvent.setup();
    const onNavigate = vi.fn();
    render(<UsedBy project={project} id="word-counter" onNavigate={onNavigate} />);
    await user.click(screen.getByRole("button", { name: "Application requires counter" }));
    expect(onNavigate).toHaveBeenCalledWith("app");
  });

  it("says when nothing refers to an item", () => {
    render(<UsedBy project={project} id="app" onNavigate={() => {}} />);
    expect(screen.getByText("Nothing refers to this yet.")).toBeInTheDocument();
  });
});

describe("problems", () => {
  it("marks tree items with problems and unsaved changes", () => {
    render(<ProjectTree project={project} selectedId={null} unreachable={new Set()}
      onSelect={() => {}} onChange={() => {}} onCreateComponent={() => {}} onCreateDataclass={() => {}}
      problems={new Map([["word-counter", "error"]])} changed={new Set(["app"])} />);
    const tree = screen.getByRole("tree", { name: "Project structure" });
    expect(within(tree).getByRole("button", { name: /WordCounter/ })).toContainElement(
      screen.getByRole("img", { name: "Has errors" }),
    );
    expect(within(tree).getByRole("button", { name: /Application/ })).toContainElement(
      screen.getByRole("img", { name: "Modified" }),
    );
  });

  it("opens the item of a diagnostic", async () => {
    const user = userEvent.setup();
    const onOpen = vi.fn();
    render(<DiagnosticList diagnostics={[error]} onOpen={onOpen} />);
    await user.click(screen.getByRole("button", { name: /has no behavior description/ }));
    expect(onOpen).toHaveBeenCalledWith(error);
  });

  it("shows a Problems tab with a count", async () => {
    const user = userEvent.setup();
    const onTab = vi.fn();
    const onOpenDiagnostic = vi.fn();
    render(<BuildPanel build={null} runResult={null} running={false} onRun={() => {}}
      tab="problems" onTab={onTab} problems={[error]} onOpenDiagnostic={onOpenDiagnostic} />);
    expect(screen.getByRole("tab", { name: "Problems 1" })).toHaveAttribute("aria-selected", "true");
    await user.click(within(screen.getByLabelText("Problems")).getByRole("button"));
    expect(onOpenDiagnostic).toHaveBeenCalledWith(error);
  });
});

describe("method editing", () => {
  it("moves, duplicates and confirms deleting methods with tests", async () => {
    const user = userEvent.setup();
    const onChange = vi.fn();
    const tested = method("b", { tests: [{ name: "t", arguments: {}, expected: '""', receiver: "" }] });
    render(<Methods methods={[method("a"), tested]} onChange={onChange} adding={false} />);

    expect(screen.getByRole("button", { name: "Move a up" })).toBeDisabled();
    await user.click(screen.getByRole("button", { name: "Move a down" }));
    expect(onChange).toHaveBeenLastCalledWith([tested, method("a")]);

    await user.click(screen.getByRole("button", { name: "Duplicate a" }));
    expect(onChange.mock.lastCall?.[0].map((m: Method) => m.name)).toEqual(["a", "aCopy", "b"]);

    const confirm = vi.spyOn(window, "confirm").mockReturnValue(false);
    const b = screen.getByRole("article", { name: "Method b" });
    await user.click(within(b).getByRole("button", { name: "Delete method" }));
    expect(confirm).toHaveBeenCalledWith("Delete b and its 1 test?");
    expect(onChange).toHaveBeenCalledTimes(2);
    confirm.mockReturnValue(true);
    await user.click(within(b).getByRole("button", { name: "Delete method" }));
    expect(onChange).toHaveBeenLastCalledWith([method("a")]);
    confirm.mockRestore();
  });
});
