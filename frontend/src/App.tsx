import { useCallback, useEffect, useState } from "react";

import { ApiError, api } from "./api/client";
import type { BuildStatus } from "./BuildPanel";
import { BuildPanel } from "./BuildPanel";
import { ComponentEditor } from "./ComponentEditor";
import type { Build, Component, Project, ProjectSummary, RunResult } from "./api/types";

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
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [newName, setNewName] = useState("");
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState<Notice | null>(null);
  const [provider, setProvider] = useState<string | null>(null);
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
      .getProvider()
      .then((p) => setProvider(p.name))
      .catch(() => setProvider(null));
  }, [refreshProjects]);

  const loaded = (id: string, project: Project) => {
    setProjectId(id);
    setDraft(project);
    setSavedJson(JSON.stringify(project));
    setSelectedId((current) =>
      project.components.some((c) => c.id === current)
        ? current
        : project.root_component,
    );
    window.location.hash = id;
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
    setProjectId(id);
    resetBuild();
  };

  const resetBuild = () => {
    setStatus({ kind: "idle" });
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
      const result = await api.buildProject(id);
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
    setDraft({
      ...draft,
      components: draft.components.map((c) => (c.id === updated.id ? updated : c)),
    });
  };

  const selected = draft?.components.find((c) => c.id === selectedId) ?? null;

  return (
    <div className="ide">
      <header className="toolbar">
        <strong className="logo">Archie</strong>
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
        {provider && (
          <span className="badge provider" title="Active implementation provider">
            Provider: {provider === "demo" ? "Demo" : provider}
          </span>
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
                    onClick={() => setSelectedId(c.id)}
                  >
                    {c.name || <em>(unnamed)</em>}
                    {c.id === draft.root_component && (
                      <span className="badge">root</span>
                    )}
                  </button>
                </li>
              ))}
            </ul>
          ) : (
            <p className="muted">No project open.</p>
          )}
        </aside>
        <main className="main">
          {selected ? (
            <ComponentEditor component={selected} onChange={updateComponent} />
          ) : (
            <div className="empty">
              <h2>Welcome to Archie</h2>
              <p>Select a project or create a new one from the toolbar.</p>
            </div>
          )}
        </main>
        {draft && (
          <BuildPanel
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
