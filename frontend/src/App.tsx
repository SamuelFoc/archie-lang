import { useCallback, useEffect, useState } from "react";

import { ApiError, api, followJob } from "./api/client";
import type { ConsoleState } from "./buildConsole";
import { applyEvent, emptyConsole } from "./buildConsole";
import type { Theme } from "./theme";
import { applyTheme, initialTheme } from "./theme";
import type { BuildStatus } from "./BuildPanel";
import { BuildPanel } from "./BuildPanel";
import { ComponentEditor } from "./ComponentEditor";
import { DataclassEditor } from "./DataclassEditor";
import { DependencyGraph } from "./DependencyGraph";
import type {
  Build,
  Component,
  Dataclass,
  Graph,
  Project,
  ProjectSummary,
  Providers,
  RunResult,
} from "./api/types";

interface Notice {
  kind: "error" | "info";
  message: string;
  details?: string[];
}

function toNotice(error: unknown): Notice {
  if (error instanceof ApiError) {
    return { kind: "error", message: error.message, details: error.details };
  }
  return { kind: "error", message: String(error) };
}

// Suggest a stable component ID from a name; the backend validates it.
function suggestId(name: string, taken: string[]): string {
  const base =
    name
      .replace(/([a-z0-9])([A-Z])/g, "$1-$2")
      .toLowerCase()
      .replace(/[^a-z0-9]+/g, "-")
      .replace(/^[^a-z]+|-+$/g, "") || "component";
  if (!taken.includes(base)) return base;
  let n = 2;
  while (taken.includes(`${base}-${n}`)) n++;
  return `${base}-${n}`;
}

// The open project is kept in the URL hash (#hello-world) so a browser
// refresh reopens it.
function projectIdFromHash(): string | null {
  return decodeURIComponent(window.location.hash.slice(1)) || null;
}

export default function App() {
  const [projects, setProjects] = useState<ProjectSummary[]>([]);
  const [projectId, setProjectId] = useState<string | null>(projectIdFromHash);
  const [draft, setDraft] = useState<Project | null>(null);
  const [savedJson, setSavedJson] = useState<string>("");
  // Navigation trail: sidebar selection followed by dependencies opened from it.
  const [trail, setTrail] = useState<string[]>([]);
  const [graph, setGraph] = useState<Graph | null>(null);
  const [newComponent, setNewComponent] = useState("");
  const [newDataclass, setNewDataclass] = useState("");
  const [newName, setNewName] = useState("");
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState<Notice | null>(null);
  const [theme, setTheme] = useState<Theme>(initialTheme);
  const toggleTheme = () => {
    const next = theme === "dark" ? "light" : "dark";
    applyTheme(next, true);
    setTheme(next);
  };
  const [providers, setProviders] = useState<Providers | null>(null);
  const [provider, setProvider] = useState<string | null>(null);
  // null = the provider's configured default.
  const [reasoningEffort, setReasoningEffort] = useState<string | null>(null);
  const [buildConsole, setBuildConsole] = useState<ConsoleState>(emptyConsole);
  const [status, setStatus] = useState<BuildStatus>({ kind: "idle" });
  const [build, setBuild] = useState<Build | null>(null);
  const [runResult, setRunResult] = useState<RunResult | null>(null);
  const [running, setRunning] = useState(false);

  const dirty = draft !== null && JSON.stringify(draft) !== savedJson;

  const refreshProjects = useCallback(async () => {
    try {
      setProjects(await api.listProjects());
    } catch (error) {
      setNotice(toNotice(error));
    }
  }, []);

  useEffect(() => {
    void refreshProjects();
    api
      .getProviders()
      .then((p) => {
        setProviders(p);
        setProvider(p.default);
      })
      .catch(() => setProviders(null));
  }, [refreshProjects]);

  const loaded = (id: string, project: Project) => {
    setProjectId(id);
    setDraft(project);
    setSavedJson(JSON.stringify(project));
    setTrail((current) => {
      const exists = (cid: string) =>
        project.components.some((c) => c.id === cid) ||
        project.dataclasses.some((d) => d.id === cid);
      const kept = current.filter(exists);
      return kept.length > 0 ? kept : [project.root_component];
    });
    window.location.hash = id;
    api
      .getGraph(id)
      .then(setGraph)
      .catch(() => setGraph(null));
  };

  useEffect(() => {
    if (!projectId || draft) return;
    api
      .getProject(projectId)
      .then((r) => loaded(r.id, r.project))
      .catch((error) => {
        setNotice(toNotice(error));
        setProjectId(null);
        window.location.hash = "";
      });
  }, [projectId, draft]);

  useEffect(() => {
    if (!dirty) return;
    const warn = (e: BeforeUnloadEvent) => e.preventDefault();
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [dirty]);

  const confirmDiscard = () =>
    !dirty || window.confirm("Discard unsaved changes?");

  const openProject = (id: string) => {
    if (!id || !confirmDiscard()) return;
    setNotice(null);
    setDraft(null);
    setGraph(null);
    setTrail([]);
    setProjectId(id);
    resetBuild();
  };

  const resetBuild = () => {
    setStatus({ kind: "idle" });
    setBuildConsole(emptyConsole);
    setBuild(null);
    setRunResult(null);
  };

  const createProject = async (event: React.FormEvent) => {
    event.preventDefault();
    const name = newName.trim();
    if (!name || !confirmDiscard()) return;
    setBusy(true);
    try {
      const created = await api.createProject(name);
      setTrail([]);
      loaded(created.id, created.project);
      resetBuild();
      setNewName("");
      setNotice({ kind: "info", message: `Created project “${name}”.` });
      await refreshProjects();
    } catch (error) {
      setNotice(toNotice(error));
    } finally {
      setBusy(false);
    }
  };

  // Saves the draft; returns false if saving failed (notice is shown).
  const persist = async (): Promise<boolean> => {
    if (!draft || !projectId) return false;
    try {
      const saved = await api.saveProject(projectId, draft);
      loaded(saved.id, saved.project);
      await refreshProjects();
      return true;
    } catch (error) {
      setNotice(toNotice(error));
      return false;
    }
  };

  const save = async () => {
    setBusy(true);
    if (await persist()) setNotice({ kind: "info", message: "Saved." });
    setBusy(false);
  };

  // Validate and Build operate on saved source, so unsaved edits are saved first.
  const withSavedProject = async (action: (id: string) => Promise<void>) => {
    if (!projectId) return;
    setBusy(true);
    setNotice(null);
    try {
      if (dirty && !(await persist())) return;
      await action(projectId);
    } catch (error) {
      setNotice(toNotice(error));
    } finally {
      setBusy(false);
    }
  };

  const validate = () =>
    withSavedProject(async (id) => {
      const result = await api.validateProject(id);
      setStatus({ kind: "validated", ...result });
    });

  const buildProject = () =>
    withSavedProject(async (id) => {
      setBuildConsole(emptyConsole);
      setStatus({ kind: "building" });
      const job = await api.startBuild(id, provider, activeProvider?.reasoning_efforts.length ? reasoningEffort : null);
      const final = await followJob(job.id, (event) =>
        setBuildConsole((current) => applyEvent(current, event)),
      );
      const result = final.result;
      if (!result) {
        setStatus({ kind: "built", success: false, diagnostics: [] });
        return;
      }
      setStatus({ kind: "built", success: result.success, diagnostics: result.diagnostics });
      if (result.build) {
        setBuild(result.build);
        setRunResult(null);
      }
    });

  const run = async (args: Record<string, unknown>) => {
    if (!build) return;
    setRunning(true);
    setNotice(null);
    try {
      setRunResult(await api.runBuild(build.manifest.id, args));
    } catch (error) {
      setRunResult(null);
      setNotice(toNotice(error));
    } finally {
      setRunning(false);
    }
  };

  const updateComponent = (updated: Component) => {
    if (!draft) return;
    let entry = draft.entry_method;
    if (updated.id === draft.root_component) {
      const before = draft.components.find((c) => c.id === updated.id)?.methods ?? [];
      const at = before.findIndex((m) => m.name === entry);
      const renamed = at >= 0 ? updated.methods[at] : undefined;
      if (at >= 0 && updated.methods.length === before.length && renamed) {
        // The entry point is referenced by name: follow renames.
        entry = renamed.name;
      } else if (at < 0 && updated.methods.length > before.length) {
        // No entry point yet: the first method added to the root becomes it.
        entry = updated.methods[updated.methods.length - 1]?.name ?? entry;
      }
    }
    setDraft({
      ...draft,
      entry_method: entry,
      components: draft.components.map((c) => (c.id === updated.id ? updated : c)),
    });
  };

  /** Marking a method as entry also makes its component the root. */
  const makeEntry = (componentId: string, methodName: string) => {
    if (!draft) return;
    setDraft({ ...draft, root_component: componentId, entry_method: methodName });
  };

  const activeProvider = providers?.providers.find((p) => p.name === provider) ?? null;

  const selectedId = trail[trail.length - 1] ?? null;
  const selected = draft?.components.find((c) => c.id === selectedId) ?? null;
  const selectedDataclass = draft?.dataclasses.find((d) => d.id === selectedId) ?? null;
  const nameOf = (id: string) =>
    draft?.components.find((c) => c.id === id)?.name ??
    draft?.dataclasses.find((d) => d.id === id)?.name ??
    id;
  // Components and dataclasses share one ID namespace.
  const takenIds = () => [
    ...(draft?.components ?? []).map((c) => c.id),
    ...(draft?.dataclasses ?? []).map((d) => d.id),
  ];

  const navigateTo = (id: string) =>
    setTrail((current) => {
      const existing = current.indexOf(id);
      return existing >= 0 ? current.slice(0, existing + 1) : [...current, id];
    });

  const addComponent = (event: React.FormEvent) => {
    event.preventDefault();
    const name = newComponent.trim();
    if (!draft || !name) return;
    const id = suggestId(name, takenIds());
    setDraft({
      ...draft,
      components: [
        ...draft.components,
        { id, name, description: "", dependencies: [], state: [], methods: [] },
      ],
    });
    setNewComponent("");
    setTrail([id]);
  };

  const addDataclass = (event: React.FormEvent) => {
    event.preventDefault();
    const name = newDataclass.trim();
    if (!draft || !name) return;
    const id = suggestId(name, takenIds());
    setDraft({
      ...draft,
      dataclasses: [
        ...draft.dataclasses,
        { id, name, description: "", fields: [], factories: [], methods: [] },
      ],
    });
    setNewDataclass("");
    setTrail([id]);
  };

  const updateDataclass = (updated: Dataclass) => {
    if (!draft) return;
    setDraft({
      ...draft,
      dataclasses: draft.dataclasses.map((d) => (d.id === updated.id ? updated : d)),
    });
  };

  const deleteDataclass = (dataclass: Dataclass) => {
    if (!draft) return;
    if (!window.confirm(`Delete dataclass ${dataclass.name}? Types that use it become invalid.`)) {
      return;
    }
    setDraft({ ...draft, dataclasses: draft.dataclasses.filter((d) => d.id !== dataclass.id) });
    setTrail([draft.root_component]);
  };

  const deleteComponent = (component: Component) => {
    if (!draft) return;
    const users = draft.components.filter(
      (c) => c.id !== component.id && c.dependencies.some((d) => d.component_id === component.id),
    );
    const warning = users.length
      ? ` It is used by ${users.map((c) => c.name).join(", ")}; those dependencies will become invalid.`
      : "";
    if (!window.confirm(`Delete component ${component.name}?${warning}`)) return;
    setDraft({ ...draft, components: draft.components.filter((c) => c.id !== component.id) });
    setTrail([draft.root_component]);
  };

  return (
    <div className="ide">
      <header className="toolbar">
        <strong className="logo">Archie</strong>
        <button
          type="button"
          className="icon theme-toggle"
          onClick={toggleTheme}
          aria-label={theme === "dark" ? "Switch to light mode" : "Switch to dark mode"}
          title={theme === "dark" ? "Switch to light mode" : "Switch to dark mode"}
        >
          {theme === "dark" ? "☀︎" : "☾"}
        </button>
        <select
          aria-label="Project"
          value={projectId ?? ""}
          onChange={(e) => openProject(e.target.value)}
        >
          <option value="" disabled>
            Select a project…
          </option>
          {projects.map((p) => (
            <option key={p.id} value={p.id}>
              {p.name}
            </option>
          ))}
        </select>
        <form className="new-project" onSubmit={createProject}>
          <input
            aria-label="New project name"
            placeholder="New project name"
            value={newName}
            onChange={(e) => setNewName(e.target.value)}
          />
          <button type="submit" disabled={busy || !newName.trim()}>
            Create
          </button>
        </form>
        <div className="spacer" />
        {draft && (
          <span className={dirty ? "status dirty" : "status"}>
            {dirty ? "Unsaved changes" : "All changes saved"}
          </span>
        )}
        <button
          type="button"
          className="primary"
          onClick={save}
          disabled={!draft || busy || !dirty}
        >
          Save
        </button>
        <button type="button" onClick={validate} disabled={!draft || busy}>
          Validate
        </button>
        <button type="button" onClick={buildProject} disabled={!draft || busy}>
          Build
        </button>
        {providers && providers.providers.length > 1 ? (
          <label className="provider-select">
            <span>Provider</span>
            <select
              aria-label="Implementation provider"
              value={provider ?? ""}
              onChange={(e) => {
                setProvider(e.target.value);
                setReasoningEffort(null);
              }}
              disabled={busy}
            >
              {providers.providers.map((p) => (
                <option key={p.name} value={p.name}>
                  {p.label}
                  {p.model ? ` (${p.model})` : ""}
                </option>
              ))}
            </select>
          </label>
        ) : (
          providers?.providers[0] && (
            <span className="badge provider" title="Active implementation provider">
              Provider: {providers.providers[0].label}
            </span>
          )
        )}
        {activeProvider && activeProvider.reasoning_efforts.length > 0 && (
          <label className="provider-select">
            <span>Reasoning</span>
            <select
              aria-label="Reasoning effort"
              value={reasoningEffort ?? ""}
              onChange={(e) => setReasoningEffort(e.target.value || null)}
              disabled={busy}
            >
              <option value="">
                default ({activeProvider.reasoning_effort ?? "model default"})
              </option>
              {activeProvider.reasoning_efforts.map((effort) => (
                <option key={effort} value={effort}>
                  {effort}
                </option>
              ))}
            </select>
          </label>
        )}
      </header>

      {notice && (
        <div className={`notice ${notice.kind}`} role={notice.kind === "error" ? "alert" : "status"}>
          <span>{notice.message}</span>
          {notice.details && notice.details.length > 0 && (
            <ul>
              {notice.details.map((d, i) => (
                <li key={i}>{d}</li>
              ))}
            </ul>
          )}
          <button type="button" className="link" onClick={() => setNotice(null)}>
            Dismiss
          </button>
        </div>
      )}

      <div className="body">
        <aside className="sidebar">
          <h3>Components</h3>
          {draft ? (
            <ul>
              {draft.components.map((c) => (
                <li key={c.id}>
                  <button
                    type="button"
                    className={c.id === selectedId ? "selected" : ""}
                    onClick={() => setTrail([c.id])}
                  >
                    {c.name || <em>(unnamed)</em>}
                    {c.id === draft.root_component ? (
                      <span className="badge">root</span>
                    ) : (
                      graph?.components.some((g) => g.id === c.id && !g.reachable) && (
                        <span className="badge" title="Not reachable from the root">
                          unused
                        </span>
                      )
                    )}
                  </button>
                </li>
              ))}
            </ul>
          ) : (
            <p className="muted">No project open.</p>
          )}
          {draft && (
            <form className="new-component" onSubmit={addComponent}>
              <input
                aria-label="Add component"
                placeholder="NewComponent"
                value={newComponent}
                onChange={(e) => setNewComponent(e.target.value)}
              />
              <button type="submit" disabled={!newComponent.trim()}>
                + Add
              </button>
            </form>
          )}
          {draft && (
            <>
              <h3 className="sidebar-heading">Dataclasses</h3>
              <ul>
                {draft.dataclasses.map((d) => (
                  <li key={d.id}>
                    <button
                      type="button"
                      className={d.id === selectedId ? "selected" : ""}
                      onClick={() => setTrail([d.id])}
                    >
                      {d.name || <em>(unnamed)</em>}
                    </button>
                  </li>
                ))}
              </ul>
              <form className="new-component" onSubmit={addDataclass}>
                <input
                  aria-label="Add dataclass"
                  placeholder="NewDataclass"
                  value={newDataclass}
                  onChange={(e) => setNewDataclass(e.target.value)}
                />
                <button type="submit" disabled={!newDataclass.trim()}>
                  + Add
                </button>
              </form>
            </>
          )}
        </aside>
        <main className="main">
          {selectedDataclass && draft ? (
            <DataclassEditor
              key={selectedDataclass.id}
              dataclass={selectedDataclass}
              dataclasses={draft.dataclasses}
              onChange={updateDataclass}
              onDelete={() => deleteDataclass(selectedDataclass)}
            />
          ) : selected && draft ? (
            <>
              <nav className="breadcrumbs" aria-label="Breadcrumbs">
                {trail.map((id, i) => (
                  <span key={`${id}-${i}`}>
                    {i > 0 && <span className="muted"> → </span>}
                    {i === trail.length - 1 ? (
                      <strong>{nameOf(id)}</strong>
                    ) : (
                      <button type="button" className="link" onClick={() => setTrail(trail.slice(0, i + 1))}>
                        {nameOf(id)}
                      </button>
                    )}
                  </span>
                ))}
              </nav>
              <ComponentEditor
                key={selected.id}
                component={selected}
                components={draft.components}
                dataclasses={draft.dataclasses}
                isRoot={selected.id === draft.root_component}
                entryName={selected.id === draft.root_component ? draft.entry_method : null}
                onMakeEntry={(name) => makeEntry(selected.id, name)}
                onChange={updateComponent}
                onDelete={() => deleteComponent(selected)}
                onNavigate={navigateTo}
              />
              <DependencyGraph
                graph={graph}
                componentId={selected.id}
                stale={dirty}
                onNavigate={navigateTo}
              />
            </>
          ) : (
            <div className="empty">
              <h2>Welcome to Archie</h2>
              <p>Select a project or create a new one from the toolbar.</p>
            </div>
          )}
        </main>
        {draft && (
          <BuildPanel
            buildConsole={buildConsole}
            status={status}
            build={build}
            runResult={runResult}
            running={running}
            onRun={run}
          />
        )}
      </div>
    </div>
  );
}
