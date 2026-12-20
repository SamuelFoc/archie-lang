import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { BuildOutput, BuildPanel } from "./BuildPanel";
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
    source_hash: "abc", file_hashes: {}, method_keys: {},
    statistics: { generated: 1, cached: 0, provider_calls: 1, failed: 0, duration_ms: 5 },
    compiler_version: "0.0.8", prompt_version: "6",
    composition: "default", method_signatures: {},

    dataclasses: [],
  },
  sources: { "application.py": "class Application: ...", "archie_main.py": "main()" },
};

describe("BuildPanel", () => {
  it("derives inputs from the entry method and sends typed arguments", async () => {
    const user = userEvent.setup();
    const onRun = vi.fn();
    render(
      <BuildPanel build={build}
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
      <BuildPanel build={build} runResult={null}
        running={false} onRun={onRun} />,
    );
    await user.type(screen.getByLabelText("Argument count"), "abc");
    await user.click(screen.getByRole("button", { name: "Run" }));
    expect(onRun).toHaveBeenCalledWith({ name: "", count: "abc", loud: false });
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
      <BuildPanel build={structured} runResult={null}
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

  it("sends None for Optional arguments until a value is entered", async () => {
    const user = userEvent.setup();
    const onRun = vi.fn();
    const optional: Build = {
      ...build,
      manifest: {
        ...build.manifest,
        entry_parameters: [
          { name: "text", type: "Optional[String]" },
          { name: "limit", type: "Optional[Integer]" },
          { name: "report", type: "Optional[report]" },
        ],
        dataclasses: [
          {
            id: "report",
            name: "Report",
            fields: [
              { name: "words", type: "Integer", description: "" },
              { name: "longest", type: "Optional[String]", description: "" },
            ],
          },
        ],
      },
    };
    render(<BuildPanel build={optional} runResult={null} running={false} onRun={onRun} />);

    expect(screen.getByLabelText("text is None")).toBeChecked();
    const report = screen.getByLabelText("Argument report") as HTMLTextAreaElement;
    expect(JSON.parse(report.value)).toEqual({ words: 0, longest: null });
    await user.click(screen.getByRole("button", { name: "Run" }));
    expect(onRun).toHaveBeenLastCalledWith({
      text: null, limit: null, report: { words: 0, longest: null },
    });

    await user.type(screen.getByLabelText("Argument limit"), "3");
    expect(screen.getByLabelText("limit is None")).not.toBeChecked();
    await user.clear(report);
    await user.type(report, "null");
    await user.click(screen.getByRole("button", { name: "Run" }));
    expect(onRun).toHaveBeenLastCalledWith({ text: null, limit: 3, report: null });

    await user.click(screen.getByLabelText("limit is None"));
    await user.click(screen.getByLabelText("text is None"));
    await user.click(screen.getByRole("button", { name: "Run" }));
    expect(onRun).toHaveBeenLastCalledWith({ text: "", limit: null, report: null });
  });

  it("shows diagnostics and run results", () => {
    render(
      <>
        <BuildOutput
          status={{
            kind: "built",
            success: false,
            diagnostics: [{ severity: "error", code: "unsupported_behavior", message: "Nope.", component_id: null, method: null }],
          }}
        />
        <BuildPanel
          build={build}
          runResult={{ status: "success", value: "Hello, Archie!", error: null, stdout: "", stderr: "", exit_code: 0, duration_ms: 12 }}
          running={false}
          onRun={() => {}}
        />
      </>,
    );
    expect(screen.getByText("Build failed.")).toBeInTheDocument();
    expect(screen.getByText("Nope.")).toBeInTheDocument();
    expect(screen.getByLabelText("Run result")).toHaveTextContent("Hello, Archie!");
  });

  it("asks for a build before running", () => {
    render(<BuildPanel build={null} runResult={null} running={false} onRun={() => {}} />);
    expect(screen.getByText("Build the project to run it.")).toBeInTheDocument();
  });
});
