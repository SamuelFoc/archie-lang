import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import App from "./App";
import type { Project } from "./api/types";

// A minimal in-memory fake of the backend API, enough to exercise the UI.
function fakeBackend() {
  const projects = new Map<string, Project>();
  const calls: { method: string; path: string; body: unknown }[] = [];

  const json = (status: number, body: unknown) =>
    new Response(JSON.stringify(body), {
      status,
      headers: { "Content-Type": "application/json" },
    });

  const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const path = String(input).replace(/^\/api/, "");
    const method = init?.method ?? "GET";
    const body: unknown = init?.body ? JSON.parse(String(init.body)) : undefined;
    calls.push({ method, path, body });

    if (path === "/projects" && method === "GET") {
      return json(
        200,
        [...projects].map(([id, p]) => ({ id, name: p.name })),
      );
    }
    if (path === "/projects" && method === "POST") {
      const { name } = body as { name: string };
      const id = name.toLowerCase().replace(/\s+/g, "-");
      const project: Project = {
        schema_version: 1,
        name,
        root_component: "application",
        entry_method: "run",
        dataclasses: [],
        components: [
          { id: "application", name: "Application", description: "", dependencies: [], methods: [] },
        ],
      };
      projects.set(id, project);
      return json(201, { id, project });
    }
    const id = decodeURIComponent(path.replace("/projects/", ""));
    if (!projects.has(id)) return json(404, { detail: "Project not found" });
    if (method === "PUT") {
      const project = body as Project;
      if (project.components.some((c) => c.methods.some((m) => !/^\w+$/.test(m.name)))) {
        return json(422, {
          detail: [{ loc: ["body", "components", 0, "methods", 0, "name"], msg: "String should match pattern", type: "x" }],
        });
      }
      projects.set(id, project);
    }
    return json(200, { id, project: projects.get(id) });
  });

  return { projects, calls, fetchMock };
}

describe("Archie IDE", () => {
  let backend: ReturnType<typeof fakeBackend>;

  beforeEach(() => {
    backend = fakeBackend();
    vi.stubGlobal("fetch", backend.fetchMock);
    window.location.hash = "";
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("creates a project, defines a method and saves it", async () => {
    const user = userEvent.setup();
    render(<App />);

    await user.type(screen.getByLabelText("New project name"), "Hello World");
    await user.click(screen.getByRole("button", { name: "Create" }));

    expect(await screen.findByLabelText("Component name")).toHaveValue("Application");
    expect(window.location.hash).toBe("#hello-world");

    // Typing into the trailing empty row creates the method.
    await user.type(screen.getByLabelText("New method name"), "run{Enter}");
    expect(screen.getByLabelText("Method name")).toHaveValue("run");
    const returns = screen.getByRole("combobox", { name: "Return type" });
    expect(returns).toHaveValue("Void");
    await user.clear(returns);
    await user.type(returns, "Str{Enter}");
    expect(returns).toHaveValue("String");
    await user.type(screen.getByLabelText("Method description"), "Return the string Hello World.");

    expect(screen.getByText("Unsaved changes")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Save" }));

    await screen.findByText("All changes saved");
    expect(backend.projects.get("hello-world")?.components[0]?.methods).toEqual([
      {
        name: "run",
        description: "Return the string Hello World.",
        parameters: [],
        returns: "String",
        visibility: "public",
      },
    ]);
  });

  it("edits and deletes parameters and methods", async () => {
    const user = userEvent.setup();
    render(<App />);
    await user.type(screen.getByLabelText("New project name"), "P");
    await user.click(screen.getByRole("button", { name: "Create" }));
    await user.type(await screen.findByLabelText("New method name"), "calc{Enter}");

    // Focus moved into the new method's parameter slot.
    await waitFor(() => expect(screen.getByLabelText("New parameter name")).toHaveFocus());
    await user.keyboard("a{Enter}");
    await user.type(screen.getByLabelText("New parameter name"), "b{Enter}");
    const types = screen.getAllByRole("combobox", { name: "Parameter type" });
    expect(types.map((t) => (t as HTMLInputElement).value)).toEqual(["String", "String"]);
    await user.clear(types[1]!);
    await user.type(types[1]!, "Int{Enter}");
    expect(types[1]).toHaveValue("Integer");

    // Void is a return type only.
    await user.clear(types[0]!);
    await user.type(types[0]!, "Vo");
    expect(screen.queryByRole("option", { name: "Void" })).toBeNull();
    await user.keyboard("{Escape}");
    expect(types[0]).toHaveValue("String");

    // Clearing a parameter's name removes it.
    await user.clear(screen.getAllByLabelText("Parameter name")[0]!);
    await user.tab();
    expect(screen.getAllByLabelText("Parameter name").map((i) => (i as HTMLInputElement).value)).toEqual(["b"]);

    // The keyword toggles visibility.
    await user.click(screen.getByRole("button", { name: "Make method private" }));
    expect(screen.getByRole("button", { name: "Make method public" })).toHaveTextContent("private method");
    await user.click(screen.getByRole("button", { name: "Make method public" }));
    expect(screen.getByRole("button", { name: "Make method private" })).toHaveTextContent(/^method$/);

    await user.click(screen.getByRole("button", { name: "Delete method" }));
    expect(screen.queryByLabelText("Method name")).toBeNull();
  });

  it("reopens the project named in the URL", async () => {
    backend.projects.set("saved", {
      schema_version: 1,
      name: "Saved",
      root_component: "application",
      entry_method: "run",
      dataclasses: [],
      components: [
        {
          id: "application",
          name: "Application",
          description: "Entry point.",
          dependencies: [],
          methods: [
            { name: "run", description: "Say hi.", parameters: [], returns: "String", visibility: "public" },
          ],
        },
      ],
    });
    window.location.hash = "#saved";

    render(<App />);

    expect(await screen.findByLabelText("Component responsibility")).toHaveValue("Entry point.");
    expect(screen.getByLabelText("Method name")).toHaveValue("run");
    expect(screen.getByText("All changes saved")).toBeInTheDocument();
  });

  it("shows backend validation errors on save", async () => {
    const user = userEvent.setup();
    render(<App />);
    await user.type(screen.getByLabelText("New project name"), "P");
    await user.click(screen.getByRole("button", { name: "Create" }));
    await user.type(await screen.findByLabelText("New method name"), "my{Enter}");
    await user.type(screen.getByLabelText("Method name"), " bad");

    await user.click(screen.getByRole("button", { name: "Save" }));

    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("components.0.methods.0.name: String should match pattern");
    await waitFor(() => expect(screen.getByText("Unsaved changes")).toBeInTheDocument());
  });
});
