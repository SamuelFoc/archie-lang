import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { Dependencies, UsedBy } from "./Dependencies";
import type { Component } from "./api/types";

const component = (id: string, name: string, deps: Component["dependencies"] = []): Component => ({
  id,
  name,
  description: "",
  dependencies: deps,
  methods: [],
});

describe("Dependencies", () => {
  it("adds a dependency with an alias derived from the component name", async () => {
    const onChange = vi.fn();
    const app = component("application", "Application");
    render(
      <Dependencies component={app} components={[app, component("greeter", "Greeter")]}
        onChange={onChange} onNavigate={() => {}} />,
    );

    await userEvent.click(screen.getByRole("button", { name: "+ Add dependency" }));

    expect(onChange).toHaveBeenCalledWith([{ name: "greeter", component_id: "greeter" }]);
  });

  it("is disabled when there is no other component", () => {
    const app = component("application", "Application");
    render(<Dependencies component={app} components={[app]} onChange={() => {}} onNavigate={() => {}} />);
    expect(screen.getByRole("button", { name: "+ Add dependency" })).toBeDisabled();
  });

  it("navigates into a dependency and flags missing ones", async () => {
    const onNavigate = vi.fn();
    const app = component("application", "Application", [
      { name: "greeter", component_id: "greeter" },
      { name: "ghost", component_id: "ghost" },
    ]);
    render(
      <Dependencies component={app} components={[app, component("greeter", "Greeter")]}
        onChange={() => {}} onNavigate={onNavigate} />,
    );

    await userEvent.click(screen.getByRole("button", { name: "Open Greeter" }));
    expect(onNavigate).toHaveBeenCalledWith("greeter");
    expect(screen.getByRole("button", { name: "Open ghost" })).toBeDisabled();
    expect(screen.getByText("(missing: ghost)")).toBeInTheDocument();
  });

  it("lists reverse dependencies from the graph", async () => {
    const onNavigate = vi.fn();
    render(
      <UsedBy
        graphComponent={{ id: "greeter", name: "Greeter", reachable: true, dependencies: [],
          dependents: [{ component_id: "application", alias: "greeter" }] }}
        components={[component("application", "Application")]}
        stale={false}
        onNavigate={onNavigate}
      />,
    );
    await userEvent.click(screen.getByRole("button", { name: "Application" }));
    expect(onNavigate).toHaveBeenCalledWith("application");
  });
});
