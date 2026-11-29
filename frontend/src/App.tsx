import { useCallback, useEffect, useState } from "react";

import { ApiError, api } from "./api/client";
import { ComponentEditor } from "./ComponentEditor";
import type { Component, Project, ProjectSummary } from "./api/types";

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
  };

  const createProject = async (event: React.FormEvent) => {
    event.preventDefault();
    const name = newName.trim();
    if (!name || !confirmDiscard()) return;
    setBusy(true);
    try {
      const created = await api.createProject(name);
      loaded(created.id, created.project);
      setNewName("");
      setNotice({ kind: "info", message: `Created project “${name}”.` });
      await refreshProjects();
    } catch (error) {
      setNotice(toNotice(error));
    } finally {
      setBusy(false);
    }
  };

  const save = async () => {
    if (!draft || !projectId) return;
    setBusy(true);
    try {
      const saved = await api.saveProject(projectId, draft);
      loaded(saved.id, saved.project);
      setNotice({ kind: "info", message: "Saved." });
      await refreshProjects();
    } catch (error) {
      setNotice(toNotice(error));
    } finally {
      setBusy(false);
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
      </div>
    </div>
  );
}
