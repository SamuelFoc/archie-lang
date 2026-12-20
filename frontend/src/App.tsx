import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import { ApiError, api, followJob } from "./api/client";
import type { ConsoleState } from "./buildConsole";
import { applyEvent, emptyConsole } from "./buildConsole";
import type { Theme } from "./theme";
import { applyTheme, initialTheme } from "./theme";
import type { BuildStatus, RunTab } from "./BuildPanel";
import { BuildOutput, BuildPanel } from "./BuildPanel";
import { ComponentEditor } from "./ComponentEditor";
import { BuildFiles } from "./BuildFiles";
import { CodeViewer } from "./CodeViewer";
import { DataclassEditor } from "./DataclassEditor";
import { EnumEditor, ErrorEditor } from "./ValueTypeEditors";
import { CompositionEditor } from "./CompositionEditor";
import { InterfaceEditor } from "./InterfaceEditor";
import { COMPOSITION_ID, ProjectTree, compositionId, compositionOf } from "./ProjectTree";
import { SettingsMenu } from "./SettingsMenu";
import { TestResultsContext, resultKey } from "./Tests";
import { suggestId } from "./ids";
import { SidebarResizer, useSidebarWidth } from "./SidebarResizer";
import { DependencyGraph } from "./DependencyGraph";
import { QuickOpen } from "./QuickOpen";
import { UsedBy } from "./UsedBy";
import type { SearchItem } from "./references";
import { changedItems, problemsByItem } from "./references";
import type {
  Build,
  BuildManifest,
  Component,
  Dataclass,
  EnumType,
  ErrorType,
  Named,
  Diagnostic,
  Graph,
  Interface,
  Project,
  ProjectSummary,
  Providers,
  RunResult,
  TestReport,
} from "./api/types";

interface Notice {
  kind: "error" | "info";
  message: string;
  details?: string[];
}

/** Scroll a method (or factory) card of the open editor into view. */
function revealMethod(name: string) {
  window.setTimeout(() => {
    const card = document.querySelector(
      `[aria-label="Method ${CSS.escape(name)}"], [aria-label="Factory ${CSS.escape(name)}"]`,
    );
    if (!(card instanceof HTMLElement)) return;
    card.scrollIntoView?.({ block: "center" });
    card.classList.add("flash");
    window.setTimeout(() => card.classList.remove("flash"), 1200);
  }, 0);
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
  // Navigation trail: sidebar selection followed by dependencies opened from it.
  const [trail, setTrail] = useState<string[]>([]);
  const [graph, setGraph] = useState<Graph | null>(null);
  const [newName, setNewName] = useState("");
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState<Notice | null>(null);
  const [theme, setTheme] = useState<Theme>(initialTheme);
  const [sidebarWidth, setSidebarWidth] = useSidebarWidth();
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
  // A generated file shown read-only in the main area (instead of a component).
  const [openFile, setOpenFile] = useState<string | null>(null);
  // Panels: build output (sidebar) opens on Validate/Build and stays open
  // until closed; the Run panel (bottom) opens after a successful build.
  const [outputOpen, setOutputOpen] = useState(false);
  const [runOpen, setRunOpen] = useState(false);
  // Layer 8: incremental builds.
  const [regenerate, setRegenerate] = useState(false);
  const [savedHash, setSavedHash] = useState("");
  const [history, setHistory] = useState<BuildManifest[]>([]);
  // Layer 9: compositions for Build and Test, and the last test report.
  const [buildComposition, setBuildComposition] = useState("default");
  const [testComposition, setTestComposition] = useState<string | null>(null);
  const [testReport, setTestReport] = useState<TestReport | null>(null);
  const [runTab, setRunTab] = useState<RunTab>("run");
  // Layer 11: quick open, backend reachability, the open build's source.
  const [quickOpen, setQuickOpen] = useState(false);
  const [offline, setOffline] = useState(false);
  const [buildSource, setBuildSource] = useState<Project | null>(null);

  const dirty = draft !== null && JSON.stringify(draft) !== savedJson;
  const changed = useMemo(
    () => (draft && savedJson ? changedItems(JSON.parse(savedJson) as Project, draft) : new Set<string>()),
    [draft, savedJson],
  );
  const problems: Diagnostic[] =
    status.kind === "validated" || status.kind === "built" ? status.diagnostics : [];

  const refreshProjects = useCallback(async () => {
    try {
      setProjects(await api.listProjects());
      setOffline(false);
    } catch (error) {
      if (error instanceof ApiError && error.offline) setOffline(true);
      else setNotice(toNotice(error));
    }
  }, []);

  const connect = useCallback(() => {
    void refreshProjects();
    api
      .getProviders()
      .then((p) => {
        setProviders(p);
        setProvider((current) => current ?? p.default);
      })
      .catch(() => setProviders(null));
  }, [refreshProjects]);

  useEffect(connect, [connect]);

  // The open build's stored source, to count items changed since it.
  useEffect(() => {
    setBuildSource(null);
    if (!build) return;
    let current = true;
    api
      .getBuildSource(build.manifest.id)
      .then((source) => current && setBuildSource(source))
      .catch(() => undefined); // Builds before v0.1.0 have no stored source.
    return () => {
      current = false;
    };
  }, [build]);

  const refreshHistory = (id: string) =>
    api
      .listBuilds(id)
      .then(setHistory)
      .catch(() => setHistory([]));

  const loaded = (id: string, project: Project, hash = "") => {
    setSavedHash(hash);
    setProjectId(id);
    setDraft(project);
    setSavedJson(JSON.stringify(project));
    setTrail((current) => {
      const exists = (cid: string) =>
        compositionOf(cid) === "default" ||
        (compositionOf(cid) ?? "") in project.compositions ||
        project.components.some((c) => c.id === cid) ||
        project.dataclasses.some((d) => d.id === cid) ||
        project.enums.some((e) => e.id === cid) ||
        project.errors.some((e) => e.id === cid) ||
        project.interfaces.some((i) => i.id === cid);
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
      .then((r) => {
        loaded(r.id, r.project, r.source_hash);
        void refreshHistory(r.id);
      })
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
    setOpenFile(null);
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
      loaded(created.id, created.project, created.source_hash);
      setHistory([]);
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
      loaded(saved.id, saved.project, saved.source_hash);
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

  // ⌘S / Ctrl+S saves from anywhere (also while typing) and never opens the
  // browser's "Save page" dialog. A ref keeps the listener on current state.
  const shortcutSave = useRef<() => void>(() => {});
  shortcutSave.current = () => {
    if (draft && dirty && !busy) void save();
  };
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && !e.altKey && !e.shiftKey && e.key.toLowerCase() === "s") {
        e.preventDefault();
        shortcutSave.current();
      }
      // ⌘P / Ctrl+P: quick open (instead of the browser's print dialog).
      if ((e.metaKey || e.ctrlKey) && !e.altKey && !e.shiftKey && e.key.toLowerCase() === "p") {
        e.preventDefault();
        setQuickOpen(true);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  // Validate and Build operate on saved source, so unsaved edits are saved first.
  const withSavedProject = async (action: (id: string) => Promise<void>) => {
    if (!projectId) return;
    setBusy(true);
    setNotice(null);
    try {
      if (dirty && !(await persist())) return;
      await action(projectId);
    } catch (error) {
      if (error instanceof ApiError && error.offline) setOffline(true);
      setNotice(toNotice(error));
    } finally {
      setBusy(false);
    }
  };

  // Problems open the Problems tab of the bottom panel.
  const showProblems = (diagnostics: Diagnostic[]) => {
    if (diagnostics.length === 0) return;
    setRunTab("problems");
    setRunOpen(true);
  };

  const validate = () =>
    withSavedProject(async (id) => {
      setOutputOpen(true);
      const result = await api.validateProject(id);
      setStatus({ kind: "validated", ...result });
      showProblems(result.diagnostics);
    });

  // Start a build job; if this project is already building (409), follow
  // the running build instead of starting another.
  const startOrJoinBuild = async (id: string, composition: string) => {
    try {
      return await api.startBuild(
        id,
        provider,
        activeProvider?.reasoning_efforts.length ? reasoningEffort : null,
        regenerate,
        composition,
      );
    } catch (error) {
      if (error instanceof ApiError && error.status === 409 && error.jobId) {
        setNotice({ kind: "info", message: "This project is already building; following that build." });
        return api.getJob(error.jobId);
      }
      throw error;
    }
  };

  // Build with a composition; returns the build if it succeeded.
  const buildWith = async (id: string, composition: string): Promise<Build | null> => {
    setBuildConsole(emptyConsole);
    setOutputOpen(true);
    setStatus({ kind: "building" });
    const job = await startOrJoinBuild(id, composition);
    const final = await followJob(job.id, (event) =>
      setBuildConsole((current) => applyEvent(current, event)),
    );
    const result = final.result;
    if (!result) {
      setStatus({ kind: "built", success: false, diagnostics: [] });
      return null;
    }
    setStatus({ kind: "built", success: result.success, diagnostics: result.diagnostics });
    if (!result.success) showProblems(result.diagnostics);
    if (result.build) {
      setBuild(result.build);
      setRunResult(null);
      void refreshHistory(id);
    }
    return result.build ?? null;
  };

  // Tests run against a build of the test composition (mostly cached).
  const testProject = () =>
    withSavedProject(async (id) => {
      const built = await buildWith(id, effectiveTestComposition);
      if (!built) return;
      const report = await api.runTests(built.manifest.id);
      setTestReport(report);
      setRunTab("tests");
      setRunOpen(true);
    });

  const buildProject = () =>
    withSavedProject(async (id) => {
      if (await buildWith(id, buildComposition)) {
        setRunTab("run");
        setRunOpen(true);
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
      if (updated.methods.some((m) => m.name === entry)) {
        // Still there (possibly moved or duplicated): keep it.
      } else if (at >= 0 && updated.methods.length === before.length && renamed) {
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
  const selectedInterface = draft?.interfaces.find((i) => i.id === selectedId) ?? null;
  const selectedEnum = draft?.enums.find((e) => e.id === selectedId) ?? null;
  const selectedError = draft?.errors.find((e) => e.id === selectedId) ?? null;
  // Types offered in pickers (errors are not value types; they go in fails).
  const valueTypes = draft ? [...draft.dataclasses, ...draft.enums] : [];
  const errorTypes = draft?.errors ?? [];
  const selectedComposition = compositionOf(selectedId);
  const compositionNames = draft ? ["default", ...Object.keys(draft.compositions).sort()] : [];
  // Tests use "testing" when it exists, unless another one was chosen.
  const effectiveTestComposition =
    testComposition !== null && compositionNames.includes(testComposition)
      ? testComposition
      : compositionNames.includes("testing")
        ? "testing"
        : "default";
  const testResults = new Map(
    (testReport?.results ?? []).map((r) => [resultKey(r.owner_id, r.method, r.name), r]),
  );
  const nameOf = (id: string) =>
    draft?.components.find((c) => c.id === id)?.name ??
    draft?.dataclasses.find((d) => d.id === id)?.name ??
    draft?.interfaces.find((i) => i.id === id)?.name ??
    draft?.enums.find((e) => e.id === id)?.name ??
    draft?.errors.find((e) => e.id === id)?.name ??
    (compositionOf(id) !== null ? `Composition ${compositionOf(id)}` : id);
  // Components and dataclasses share one ID namespace.
  const takenIds = () => [
    ...(draft?.components ?? []).map((c) => c.id),
    ...(draft?.dataclasses ?? []).map((d) => d.id),
    ...(draft?.interfaces ?? []).map((i) => i.id),
    ...(draft?.enums ?? []).map((e) => e.id),
    ...(draft?.errors ?? []).map((e) => e.id),
    ...(draft?.composition.instances ?? []).map((i) => i.id),
  ];

  // Open an item from the sidebar, search or a diagnostic (a new trail).
  const openItem = (id: string, method?: string | null) => {
    setOpenFile(null);
    setTrail([id]);
    if (method) revealMethod(method);
  };

  const openSearchResult = (item: SearchItem) => openItem(item.id, item.method);
  const openDiagnostic = (d: Diagnostic) => {
    if (d.component_id) openItem(d.component_id, d.method);
  };
  const openByName = (name: string) => {
    const item =
      draft?.components.find((c) => c.name === name) ?? draft?.dataclasses.find((d) => d.name === name);
    if (item) openItem(item.id);
  };

  const navigateTo = (target: string) => {
    // Map[String, x] opens the interface x; a named instance opens the composition.
    const id =
      /^Map\[String, ?(.+)\]$/.exec(target)?.[1] ??
      (draft?.composition.instances.some((i) => i.id === target) ? COMPOSITION_ID : target);
    setOpenFile(null);
    setTrail((current) => {
      const existing = current.indexOf(id);
      return existing >= 0 ? current.slice(0, existing + 1) : [...current, id];
    });
  };

  const createComponent = (name: string, folder: string) => {
    if (!draft) return;
    const id = suggestId(name, takenIds());
    setDraft({
      ...draft,
      components: [
        ...draft.components,
        {
          id,
          name,
          description: "",
          folder,
          implements: [],
          dependencies: [],
          settings: [],
          state: [],
          methods: [],
        },
      ],
    });
    setTrail([id]);
  };

  const createDataclass = (name: string, folder: string) => {
    if (!draft) return;
    const id = suggestId(name, takenIds());
    setDraft({
      ...draft,
      dataclasses: [
        ...draft.dataclasses,
        { id, name, description: "", folder, fields: [], factories: [], methods: [] },
      ],
    });
    setTrail([id]);
  };

  const createEnum = (name: string, folder: string) => {
    if (!draft) return;
    const id = suggestId(name, takenIds());
    setDraft({ ...draft, enums: [...draft.enums, { id, name, description: "", folder, values: [] }] });
    setTrail([id]);
  };

  const createError = (name: string, folder: string) => {
    if (!draft) return;
    const id = suggestId(name, takenIds());
    setDraft({ ...draft, errors: [...draft.errors, { id, name, description: "", folder, fields: [] }] });
    setTrail([id]);
  };

  const updateEnum = (updated: EnumType) => {
    if (!draft) return;
    setDraft({ ...draft, enums: draft.enums.map((e) => (e.id === updated.id ? updated : e)) });
  };

  const updateError = (updated: ErrorType) => {
    if (!draft) return;
    setDraft({ ...draft, errors: draft.errors.map((e) => (e.id === updated.id ? updated : e)) });
  };

  const deleteValueType = (kind: "enum" | "error", item: Named) => {
    if (!draft) return;
    const effect = kind === "enum" ? "Types that use it" : "Methods that declare it";
    if (!window.confirm(`Delete ${kind} ${item.name}? ${effect} become invalid.`)) return;
    setDraft(
      kind === "enum"
        ? { ...draft, enums: draft.enums.filter((e) => e.id !== item.id) }
        : { ...draft, errors: draft.errors.filter((e) => e.id !== item.id) },
    );
    setTrail([draft.root_component]);
  };

  const createComposition = (raw: string) => {
    if (!draft) return;
    const name = raw.trim().toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "");
    if (!name || name === "default" || name in draft.compositions) return;
    setDraft({ ...draft, compositions: { ...draft.compositions, [name]: { instances: [], bindings: [] } } });
    setTrail([compositionId(name)]);
  };

  const deleteComposition = (name: string) => {
    if (!draft || !window.confirm(`Delete the ${name} composition?`)) return;
    const rest = { ...draft.compositions };
    delete rest[name];
    setDraft({ ...draft, compositions: rest });
    setTrail([COMPOSITION_ID]);
  };

  const createInterface = (name: string, folder: string) => {
    if (!draft) return;
    const id = suggestId(name, takenIds());
    setDraft({
      ...draft,
      interfaces: [...draft.interfaces, { id, name, description: "", folder, methods: [] }],
    });
    setTrail([id]);
  };

  const updateInterface = (updated: Interface) => {
    if (!draft) return;
    setDraft({
      ...draft,
      interfaces: draft.interfaces.map((i) => (i.id === updated.id ? updated : i)),
    });
  };

  const deleteInterface = (iface: Interface) => {
    if (!draft) return;
    if (!window.confirm(`Delete interface ${iface.name}? Components and bindings that use it become invalid.`)) {
      return;
    }
    setDraft({ ...draft, interfaces: draft.interfaces.filter((i) => i.id !== iface.id) });
    setTrail([draft.root_component]);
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
      (c) => c.id !== component.id && c.dependencies.some((d) => d.target === component.id),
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
        <button
          type="button"
          className="icon theme-toggle"
          onClick={toggleTheme}
          aria-label={theme === "dark" ? "Switch to light mode" : "Switch to dark mode"}
          title={theme === "dark" ? "Switch to light mode" : "Switch to dark mode"}
        >
          {theme === "dark" ? "☀︎" : "☾"}
        </button>
        <strong className="logo">Archie</strong>
        <span className="toolbar-separator" role="separator" aria-orientation="vertical" />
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
          <button
            type="button"
            className="search-button"
            aria-label="Quick open"
            aria-keyshortcuts="Meta+P Control+P"
            title={`Search the project (${/Mac|iPhone|iPad/.test(navigator.platform) ? "⌘" : "Ctrl+"}P)`}
            onClick={() => setQuickOpen(true)}
          >
            <span aria-hidden="true">⌕</span> Search
          </button>
        )}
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
          title={`Save (${/Mac|iPhone|iPad/.test(navigator.platform) ? "⌘" : "Ctrl+"}S)`}
          aria-keyshortcuts="Meta+S Control+S"
        >
          Save
        </button>
        <button type="button" onClick={validate} disabled={!draft || busy}>
          Validate
        </button>
        <button type="button" onClick={buildProject} disabled={!draft || busy}>
          Build
        </button>
        <button
          type="button"
          onClick={testProject}
          disabled={!draft || busy}
          title={`Build with the ${effectiveTestComposition} composition and run all tests`}
        >
          Test
        </button>
        <button
          type="button"
          className={`icon toolbar-icon${runOpen ? " active" : ""}`}
          aria-label="Toggle run panel"
          aria-pressed={runOpen}
          title={runOpen ? "Hide the Run panel" : "Show the Run panel"}
          onClick={() => setRunOpen((o) => !o)}
          disabled={!draft}
        >
          <svg width="20" height="20" viewBox="0 0 24 24" aria-hidden="true" fill="none"
            stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
            <rect x="3" y="3" width="18" height="18" rx="2" />
            <line x1="3" y1="15" x2="21" y2="15" />
          </svg>
        </button>
        <SettingsMenu
          providers={providers}
          provider={provider}
          reasoningEffort={reasoningEffort}
          disabled={busy}
          onProvider={(name) => {
            setProvider(name);
            setReasoningEffort(null);
          }}
          onReasoningEffort={setReasoningEffort}
          regenerate={regenerate}
          onRegenerate={setRegenerate}
          compositions={compositionNames}
          buildComposition={buildComposition}
          testComposition={effectiveTestComposition}
          onBuildComposition={setBuildComposition}
          onTestComposition={setTestComposition}
        />
      </header>

      {offline && (
        <div className="notice error offline" role="alert">
          <span>
            Cannot reach the Archie backend. Start it with <code>./dev.sh</code> (or see the
            README), then retry.
          </span>
          <button type="button" onClick={connect}>
            Retry
          </button>
        </div>
      )}

      {quickOpen && draft && (
        <QuickOpen project={draft} onOpen={openSearchResult} onClose={() => setQuickOpen(false)} />
      )}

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
        <aside className="sidebar" style={{ width: sidebarWidth }}>
          {draft ? (
            <ProjectTree
              project={draft}
              selectedId={selectedId}
              unreachable={
                new Set(graph?.components.filter((g) => !g.reachable).map((g) => g.id) ?? [])
              }
              onSelect={(id) => openItem(id)}
              problems={problemsByItem(problems)}
              changed={changed}
              onChange={setDraft}
              onCreateComponent={createComponent}
              onCreateDataclass={createDataclass}
              onCreateInterface={createInterface}
              onCreateEnum={createEnum}
              onCreateError={createError}
              onCreateComposition={createComposition}
            />
          ) : (
            <>
              <h3>Project</h3>
              <p className="muted">No project open.</p>
            </>
          )}
          {draft && (
            <BuildOutput
              buildConsole={buildConsole}
              status={status}
              open={outputOpen}
              onToggle={() => setOutputOpen((o) => !o)}
              onOpenDiagnostic={openDiagnostic}
              onOpenMethod={openByName}
              onShowProblems={() => {
                setRunTab("problems");
                setRunOpen(true);
              }}
            />
          )}
          {draft && <BuildFiles build={build} openFile={openFile} onOpen={setOpenFile} />}
        </aside>
        <SidebarResizer width={sidebarWidth} onResize={setSidebarWidth} />
        <div className="workbench">
        <TestResultsContext.Provider value={testResults}>
        <main className="main">
          {openFile && build && build.sources[openFile] !== undefined ? (
            <CodeViewer build={build} path={openFile} onClose={() => setOpenFile(null)} />
          ) : selectedComposition !== null && draft ? (
            <CompositionEditor
              key={selectedComposition}
              project={draft}
              name={selectedComposition}
              takenIds={takenIds()}
              onChange={(composition) =>
                setDraft(
                  selectedComposition === "default"
                    ? { ...draft, composition }
                    : {
                        ...draft,
                        compositions: { ...draft.compositions, [selectedComposition]: composition },
                      },
                )
              }
              {...(selectedComposition === "default"
                ? {}
                : { onDelete: () => deleteComposition(selectedComposition) })}
              onNavigate={navigateTo}
            />
          ) : selectedInterface && draft ? (
            <>
            <InterfaceEditor
              key={selectedInterface.id}
              iface={selectedInterface}
              dataclasses={valueTypes}
              errors={errorTypes}
              implementers={draft.components
                .filter((c) => c.implements.includes(selectedInterface.id))
                .map((c) => c.name)}
              onChange={updateInterface}
              onDelete={() => deleteInterface(selectedInterface)}
            />
            <UsedBy project={draft} id={selectedInterface.id} onNavigate={navigateTo} />
            </>
          ) : selectedDataclass && draft ? (
            <>
            <DataclassEditor
              key={selectedDataclass.id}
              dataclass={selectedDataclass}
              dataclasses={valueTypes}
              errors={errorTypes}
              onChange={updateDataclass}
              onDelete={() => deleteDataclass(selectedDataclass)}
            />
            <UsedBy project={draft} id={selectedDataclass.id} onNavigate={navigateTo} />
            </>
          ) : selectedEnum && draft ? (
            <>
              <EnumEditor
                key={selectedEnum.id}
                value={selectedEnum}
                onChange={updateEnum}
                onDelete={() => deleteValueType("enum", selectedEnum)}
              />
              <UsedBy project={draft} id={selectedEnum.id} onNavigate={navigateTo} />
            </>
          ) : selectedError && draft ? (
            <>
              <ErrorEditor
                key={selectedError.id}
                value={selectedError}
                types={valueTypes}
                onChange={updateError}
                onDelete={() => deleteValueType("error", selectedError)}
              />
              <UsedBy project={draft} id={selectedError.id} onNavigate={navigateTo} />
            </>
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
                dataclasses={valueTypes}
                errors={errorTypes}
                interfaces={draft.interfaces}
                instances={draft.composition.instances}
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
              <UsedBy project={draft} id={selected.id} onNavigate={navigateTo} />
            </>
          ) : projectId && !draft ? (
            <div className="empty" role="status">
              <p className="muted">Loading project…</p>
            </div>
          ) : (
            <div className="empty">
              <h2>Welcome to Archie</h2>
              <p>Select a project or create a new one from the toolbar.</p>
            </div>
          )}
        </main>
        </TestResultsContext.Provider>
        {draft && runOpen && (
          <BuildPanel
            build={build}
            history={history}
            stale={
              build !== null &&
              (dirty || (savedHash !== "" && build.manifest.source_hash !== savedHash))
            }
            onSelectBuild={(id) => {
              api
                .getBuild(id)
                .then((b) => {
                  setBuild(b);
                  setRunResult(null);
                })
                .catch((error) => setNotice(toNotice(error)));
            }}
            runResult={runResult}
            running={running}
            onRun={run}
            onClose={() => setRunOpen(false)}
            tab={runTab}
            onTab={setRunTab}
            testReport={testReport}
            onOpenTest={(ownerId) => openItem(ownerId)}
            problems={problems}
            onOpenDiagnostic={openDiagnostic}
            changedSinceBuild={buildSource && draft ? changedItems(buildSource, draft).size : null}
          />
        )}
        </div>
      </div>
    </div>
  );
}
