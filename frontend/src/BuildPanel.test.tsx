import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { BuildPanel } from "./BuildPanel";
import type { Build } from "./api/types";

const build: Build = {
  manifest: {
    id: "0123456789abcdef0123456789abcdef",
    project_id: "p",
    project_name: "P",
    created_at: "2026-11-29T00:00:00Z",
    provider: "demo",
    model: null,
    reasoning_effort: null,
    provider_calls: 1,
    target: "python",
    root_component: "application",
    entry_method: "run",
    entry_parameters: [
      { name: "name", type: "String" },
      { name: "count", type: "Integer" },
      { name: "loud", type: "Boolean" },
    ],
    entry_returns: "String",
    files: ["application.py", "archie_main.py"],
    dataclasses: [],
  },
  sources: { "application.py": "class Application: ...", "archie_main.py": "main()" },
};

describe("BuildPanel", () => {
  it("derives inputs from the entry method and sends typed arguments", async () => {
    const user = userEvent.setup();
    const onRun = vi.fn();
    render(
      <BuildPanel status={{ kind: "built", success: true, diagnostics: [] }} build={build}
        runResult={null} running={false} onRun={onRun} />,
    );

    await user.type(screen.getByLabelText("Argument name"), "Archie");
    await user.type(screen.getByLabelText("Argument count"), "3");
    await user.click(screen.getByLabelText("Argument loud"));
    await user.click(screen.getByRole("button", { name: "Run" }));

    expect(onRun).toHaveBeenCalledWith({ name: "Archie", count: 3, loud: true });
  });

  it("sends unparsable numbers as text so the backend reports them", async () => {
    const user = userEvent.setup();
    const onRun = vi.fn();
    render(
      <BuildPanel status={{ kind: "idle" }} build={build} runResult={null}
        running={false} onRun={onRun} />,
    );
    await user.type(screen.getByLabelText("Argument count"), "abc");
    await user.click(screen.getByRole("button", { name: "Run" }));
    expect(onRun).toHaveBeenCalledWith({ name: "", count: "abc", loud: false });
  });

  it("shows generated source and switches files", async () => {
    const user = userEvent.setup();
    render(
      <BuildPanel status={{ kind: "idle" }} build={build} runResult={null}
        running={false} onRun={() => {}} />,
    );
    expect(screen.getByLabelText("Generated source")).toHaveTextContent("class Application");
    await user.click(screen.getByRole("tab", { name: "archie_main.py" }));
    expect(screen.getByLabelText("Generated source")).toHaveTextContent("main()");
  });

  it("edits dataclass and list arguments as JSON with a template", async () => {
    const user = userEvent.setup();
    const onRun = vi.fn();
    const structured: Build = {
      ...build,
      manifest: {
        ...build.manifest,
        entry_parameters: [{ name: "prices", type: "List[money]" }],
        entry_returns: "money",
        dataclasses: [
          {
            id: "money",
            name: "Money",
            fields: [
              { name: "cents", type: "Integer", description: "" },
              { name: "currency", type: "String", description: "" },
            ],
          },
        ],
      },
    };
    render(
      <BuildPanel status={{ kind: "idle" }} build={structured} runResult={null}
        running={false} onRun={onRun} />,
    );

    expect(screen.getByText("prices: List[Money]")).toBeInTheDocument();
    const input = screen.getByLabelText("Argument prices");
    expect(JSON.parse((input as HTMLTextAreaElement).value)).toEqual([{ cents: 0, currency: "" }]);
    await user.clear(input);
    await user.click(input);
    await user.paste('[{"cents": 5, "currency": "EUR"}]');
    await user.click(screen.getByRole("button", { name: "Run" }));
    expect(onRun).toHaveBeenCalledWith({ prices: [{ cents: 5, currency: "EUR" }] });
  });

  it("shows diagnostics and run results", () => {
    render(
      <BuildPanel
        status={{
          kind: "built",
          success: false,
          diagnostics: [{ severity: "error", code: "unsupported_behavior", message: "Nope.", component_id: null, method: null }],
        }}
        build={build}
        runResult={{ status: "success", value: "Hello, Archie!", error: null, stdout: "", stderr: "", exit_code: 0, duration_ms: 12 }}
        running={false}
        onRun={() => {}}
      />,
    );
    expect(screen.getByText("Build failed.")).toBeInTheDocument();
    expect(screen.getByText("Nope.")).toBeInTheDocument();
    expect(screen.getByLabelText("Run result")).toHaveTextContent("Hello, Archie!");
  });
});
