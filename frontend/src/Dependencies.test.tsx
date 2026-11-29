import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { Dependencies } from "./Dependencies";
import type { Component } from "./api/types";

const component = (id: string, name: string, deps: Component["dependencies"] = []): Component => ({
  id,
  name,
  description: "",
  folder: "",
  dependencies: deps,
  state: [],
  methods: [],
});

describe("Dependencies", () => {
  it("adds a dependency from the trailing empty row", async () => {
    const user = userEvent.setup();
    const onChange = vi.fn();
    const app = component("application", "Application");
    render(
      <Dependencies component={app} components={[app, component("greeter", "Greeter")]}
        onChange={onChange} onNavigate={() => {}} />,
    );

    await user.type(screen.getByRole("combobox", { name: "New dependency component" }), "gre");
    await user.keyboard("{Enter}");

    // Name derived from the component when none was typed.
    expect(onChange).toHaveBeenLastCalledWith([{ name: "greeter", component_id: "greeter" }]);
  });

  it("keeps a name typed before choosing the component", async () => {
    const user = userEvent.setup();
    const onChange = vi.fn();
    const app = component("application", "Application", [{ name: "a", component_id: "greeter" }]);
    render(
      <Dependencies component={app} components={[app, component("greeter", "Greeter")]}
        onChange={onChange} onNavigate={() => {}} />,
    );

    await user.type(screen.getByLabelText("New dependency name"), "second");
    await user.type(screen.getByRole("combobox", { name: "New dependency component" }), "Greeter");
    await user.tab();

    expect(onChange).toHaveBeenLastCalledWith([
      { name: "a", component_id: "greeter" },
      { name: "second", component_id: "greeter" },
    ]);
  });

  it("shows no empty row when there is no other component", () => {
    const app = component("application", "Application");
    render(<Dependencies component={app} components={[app]} onChange={() => {}} onNavigate={() => {}} />);
    expect(screen.queryByLabelText("New dependency component")).toBeNull();
    // Nothing to require: the section stays empty instead of showing a hint.
    expect(screen.queryByText("requires")).toBeNull();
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

    expect(screen.getByLabelText("Dependency component for ghost")).toHaveAttribute("aria-invalid", "true");
    const greeter = screen.getByRole("combobox", { name: "Dependency component for greeter" });
    const user = userEvent.setup();
    // A plain click edits; Cmd/Ctrl-click navigates.
    await user.click(greeter);
    expect(onNavigate).not.toHaveBeenCalled();
    await user.keyboard("{Escape}");
    await user.keyboard("{Control>}");
    await user.click(greeter);
    await user.keyboard("{/Control}");
    expect(onNavigate).toHaveBeenCalledWith("greeter");
    // Keyboard alternative.
    greeter.focus();
    await user.keyboard("{Meta>}{Enter}{/Meta}");
    expect(onNavigate).toHaveBeenCalledTimes(2);
    // Missing targets cannot be opened.
    await user.keyboard("{Control>}");
    await user.click(screen.getByRole("combobox", { name: "Dependency component for ghost" }));
    await user.keyboard("{/Control}");
    expect(onNavigate).toHaveBeenCalledTimes(2);
  });

  it("chooses the dependency target by typing with suggestions", async () => {
    const user = userEvent.setup();
    const onChange = vi.fn();
    const app = component("application", "Application", [{ name: "dep", component_id: "greeter" }]);
    const all = [app, component("greeter", "Greeter"), component("word-counter", "WordCounter"),
      component("counter-ui", "UiCounter")];
    render(<Dependencies component={app} components={all} onChange={onChange} onNavigate={() => {}} />);

    const input = screen.getByRole("combobox", { name: "Dependency component for dep" });
    expect(input).toHaveValue("Greeter");
    await user.clear(input);
    await user.type(input, "count");

    // Prefix matches are not required; both counters match, nothing else.
    const options = screen.getAllByRole("option").map((o) => o.textContent);
    expect(options).toEqual(["WordCounter", "UiCounter"]);

    await user.keyboard("{ArrowDown}{Enter}");
    expect(onChange).toHaveBeenLastCalledWith([{ name: "dep", component_id: "counter-ui" }]);
  });

  it("reverts unmatched text on blur and never stores it", async () => {
    const user = userEvent.setup();
    const onChange = vi.fn();
    const app = component("application", "Application", [{ name: "dep", component_id: "greeter" }]);
    render(<Dependencies component={app} components={[app, component("greeter", "Greeter")]}
      onChange={onChange} onNavigate={() => {}} />);

    const input = screen.getByRole("combobox", { name: "Dependency component for dep" });
    await user.clear(input);
    await user.type(input, "Nope");
    await user.tab();

    expect(input).toHaveValue("Greeter");
    expect(onChange).not.toHaveBeenCalled();
  });
});
