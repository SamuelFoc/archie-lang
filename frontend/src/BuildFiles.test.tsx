import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { BuildFiles } from "./BuildFiles";
import { CodeViewer } from "./CodeViewer";
import type { Build } from "./api/types";

const build: Build = {
  manifest: {
    id: "0123456789abcdef0123456789abcdef", project_id: "p", project_name: "P",
    created_at: "2026-11-29T00:00:00Z", provider: "demo", model: null, reasoning_effort: null,
    provider_calls: 1, target: "python", root_component: "application", entry_method: "run",
    entry_parameters: [], entry_returns: "String", dataclasses: [],
    source_hash: "abc", file_hashes: {}, method_keys: {},
    statistics: { generated: 1, cached: 0, provider_calls: 1, failed: 0, duration_ms: 5 },
    compiler_version: "0.0.8", prompt_version: "6",
    composition: "default", method_signatures: {},
    
    files: ["archie_main.py", "components/__init__.py", "components/application.py"],
  },
  sources: {
    "archie_main.py": "def main():\n    pass\n",
    "components/__init__.py": "",
    "components/application.py": "class Application:\n    # Says hi.\n    def run(self) -> str:\n        return 'Hi'\n",
  },
};

describe("BuildFiles", () => {
  it("is collapsed by default and opens generated files", async () => {
    const user = userEvent.setup();
    const onOpen = vi.fn();
    render(<BuildFiles build={build} openFile={null} onOpen={onOpen} />);

    expect(screen.queryByRole("button", { name: "application.py" })).toBeNull();
    await user.click(screen.getByRole("button", { name: "Show generated files" }));

    // Folder tree; __init__.py is hidden.
    expect(screen.getByRole("listitem", { name: "Build folder components" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "__init__.py" })).toBeNull();
    await user.click(screen.getByRole("button", { name: "application.py" }));
    expect(onOpen).toHaveBeenCalledWith("components/application.py");
  });

  it("says when there is no build yet", async () => {
    render(<BuildFiles build={null} openFile={null} onOpen={() => {}} />);
    await userEvent.click(screen.getByRole("button", { name: "Show generated files" }));
    expect(screen.getByText(/Build the project/)).toBeInTheDocument();
  });
});

describe("CodeViewer", () => {
  it("shows a read-only file with line numbers and highlighting", () => {
    render(<CodeViewer build={build} path="components/application.py" onClose={() => {}} />);
    const source = screen.getByLabelText("Generated source");
    expect(source).toHaveTextContent("class Application:");
    expect(source.querySelectorAll(".code-line")).toHaveLength(4);
    expect(source.querySelector(".py-keyword")?.textContent).toBe("class");
    expect(source.querySelector(".py-class")?.textContent).toBe("Application");
    expect(source.querySelector(".py-comment")?.textContent).toBe("# Says hi.");
    expect(source.querySelector(".py-string")?.textContent).toBe("'Hi'");
    expect(screen.queryByRole("textbox")).toBeNull(); // Not editable.
    expect(screen.getByText(/read-only/)).toBeInTheDocument();
  });
});
