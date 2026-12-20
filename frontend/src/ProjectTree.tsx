import { useState } from "react";

import type { Project } from "./api/types";
import { addFolder, allFolders, moveItem, removeFolder, renameFolder } from "./folders";

const DRAG_TYPE = "application/x-archie-item";

type Kind = "component" | "dataclass" | "interface" | "enum" | "error";

interface Item {
  id: string;
  name: string;
  kind: Kind;
  folder: string;
}

/** Selecting this ID opens the project's default composition. */
export const COMPOSITION_ID = "@composition";

/** Selection ID of a composition ("default" or a named one). */
export const compositionId = (name: string) =>
  name === "default" ? COMPOSITION_ID : `${COMPOSITION_ID}:${name}`;

/** The composition name of a selection ID, or null. */
export function compositionOf(id: string | null): string | null {
  if (id === COMPOSITION_ID) return "default";
  return id?.startsWith(`${COMPOSITION_ID}:`) ? id.slice(COMPOSITION_ID.length + 1) : null;
}

const MARK: Record<Kind, string> = { component: "C", dataclass: "D", interface: "I", enum: "E", error: "!" };
const TITLE: Record<Kind, string> = {
  component: "Component",
  dataclass: "Dataclass",
  interface: "Interface",
  enum: "Enum",
  error: "Error",
};

interface ProjectTreeProps {
  project: Project;
  selectedId: string | null;
  unreachable: Set<string>;
  onSelect: (id: string) => void;
  onChange: (project: Project) => void;
  onCreateComponent: (name: string, folder: string) => void;
  onCreateDataclass: (name: string, folder: string) => void;
  onCreateInterface?: (name: string, folder: string) => void;
  onCreateComposition?: (name: string) => void;
  onCreateEnum?: (name: string, folder: string) => void;
  onCreateError?: (name: string, folder: string) => void;
  /** Worst diagnostic severity per item (last validation or build). */
  problems?: Map<string, "error" | "warning">;
  /** Items with unsaved changes. */
  changed?: Set<string>;
}

/** Problem and unsaved markers after an item's name. */
function Markers({
  id,
  problems,
  changed,
}: {
  id: string;
  problems: Map<string, "error" | "warning">;
  changed: Set<string>;
}) {
  const severity = problems.get(id);
  if (!severity && !changed.has(id)) return null;
  return (
    <span className="markers">
      {severity && (
        <span
          className={`problem-marker ${severity}`}
          role="img"
          aria-label={severity === "error" ? "Has errors" : "Has warnings"}
          title={severity === "error" ? "Has errors" : "Has warnings"}
        >
          {severity === "error" ? "✕" : "!"}
        </span>
      )}
      {changed.has(id) && (
        <span className="unsaved-dot" role="img" aria-label="Modified" title="Unsaved changes">
          ●
        </span>
      )}
    </span>
  );
}

type CreateKind = Kind | "folder" | "composition";

const CREATE = {
  component: { label: "Add component", placeholder: "NewComponent" },
  dataclass: { label: "Add dataclass", placeholder: "NewDataclass" },
  interface: { label: "Add interface", placeholder: "NewInterface" },
  enum: { label: "Add enum", placeholder: "NewEnum" },
  error: { label: "Add error", placeholder: "NewError" },
  composition: { label: "Add composition", placeholder: "testing" },
  folder: { label: "Add folder", placeholder: "folder or a/b" },
} as const;

/** Components and dataclasses in folders; drag items onto folders to move them. */
export function ProjectTree({
  project,
  selectedId,
  unreachable,
  onSelect,
  onChange,
  onCreateComponent,
  onCreateDataclass,
  onCreateInterface,
  onCreateComposition,
  onCreateEnum,
  onCreateError,
  problems = new Map(),
  changed = new Set(),
}: ProjectTreeProps) {
  const [collapsed, setCollapsed] = useState<Set<string>>(new Set());
  const [dropTarget, setDropTarget] = useState<string | null>(null);
  // Like VS Code: new entries go into the active folder (the last clicked
  // folder, or the folder of the selected item).
  const [activeFolder, setActiveFolder] = useState("");
  const [creating, setCreating] = useState<CreateKind | null>(null);
  const folders = allFolders(project);
  const items: Item[] = [
    ...project.components.map((c) => ({ id: c.id, name: c.name, kind: "component" as const, folder: c.folder })),
    ...project.dataclasses.map((d) => ({ id: d.id, name: d.name, kind: "dataclass" as const, folder: d.folder })),
    ...project.interfaces.map((i) => ({ id: i.id, name: i.name, kind: "interface" as const, folder: i.folder })),
    ...project.enums.map((e) => ({ id: e.id, name: e.name, kind: "enum" as const, folder: e.folder })),
    ...project.errors.map((e) => ({ id: e.id, name: e.name, kind: "error" as const, folder: e.folder })),
  ];
  const kindOrder: Record<Kind, number> = { interface: 0, component: 1, dataclass: 2, enum: 3, error: 4 };

  const dropProps = (folder: string) => ({
    onDragOver: (e: React.DragEvent) => {
      if (!e.dataTransfer.types.includes(DRAG_TYPE)) return;
      e.preventDefault();
      e.stopPropagation();
      setDropTarget(folder);
    },
    onDragLeave: () => setDropTarget((t) => (t === folder ? null : t)),
    onDrop: (e: React.DragEvent) => {
      const id = e.dataTransfer.getData(DRAG_TYPE);
      e.preventDefault();
      e.stopPropagation();
      setDropTarget(null);
      if (id) onChange(moveItem(project, id, folder));
    },
  });

  const toggle = (folder: string) =>
    setCollapsed((c) => {
      const next = new Set(c);
      if (next.has(folder)) next.delete(folder);
      else next.add(folder);
      return next;
    });

  const renderItem = (item: Item) => (
    <li key={item.id}>
      <button
        type="button"
        draggable
        className={`tree-item${item.id === selectedId ? " selected" : ""}`}
        onClick={() => {
          setActiveFolder(item.folder);
          onSelect(item.id);
        }}
        onDragStart={(e) => {
          e.dataTransfer.setData(DRAG_TYPE, item.id);
          e.dataTransfer.effectAllowed = "move";
        }}
      >
        <span className={`kind ${item.kind}`} title={TITLE[item.kind]} aria-hidden="true">
          {MARK[item.kind]}
        </span>
        <span className="tree-name">{item.name || <em>(unnamed)</em>}</span>
        <Markers id={item.id} problems={problems} changed={changed} />
        {item.id === project.root_component ? (
          <span className="badge">root</span>
        ) : (
          unreachable.has(item.id) && (
            <span className="badge" title="Not reachable from the root">
              unused
            </span>
          )
        )}
      </button>
    </li>
  );

  const renderLevel = (parent: string, depth: number) => {
    const children = folders.filter(
      (f) => f.split("/").slice(0, -1).join("/") === parent,
    );
    const here = items
      .filter((i) => i.folder === parent)
      .sort((a, b) => kindOrder[a.kind] - kindOrder[b.kind]);
    return (
      <ul className="tree" style={{ "--depth": depth } as React.CSSProperties}>
        {creating && creating !== "composition" && activeFolder === parent && (
          <li>
            <CreateInput
              kind={creating}
              onCancel={() => setCreating(null)}
              onCreate={(name) => {
                setCreating(null);
                if (creating === "component") onCreateComponent(name, parent);
                else if (creating === "dataclass") onCreateDataclass(name, parent);
                else if (creating === "interface") onCreateInterface?.(name, parent);
                else if (creating === "enum") onCreateEnum?.(name, parent);
                else if (creating === "error") onCreateError?.(name, parent);
                else onChange(addFolder(project, parent ? `${parent}/${name}` : name));
              }}
            />
          </li>
        )}
        {children.map((folder) => (
          <FolderNode
            key={folder}
            folder={folder}
            active={activeFolder === folder}
            onActivate={() => setActiveFolder(folder)}
            open={!collapsed.has(folder)}
            dropping={dropTarget === folder}
            dropProps={dropProps(folder)}
            onToggle={() => toggle(folder)}
            onRename={(to) => onChange(renameFolder(project, folder, to))}
            onRemove={() => onChange(removeFolder(project, folder))}
          >
            {renderLevel(folder, depth + 1)}
          </FolderNode>
        ))}
        {here.map(renderItem)}
      </ul>
    );
  };

  const startCreate = (kind: CreateKind) => {
    // Make sure the target folder is open so the input is visible.
    setCollapsed((c) => {
      const next = new Set(c);
      next.delete(activeFolder);
      return next;
    });
    setCreating(kind);
  };

  return (
    <>
      <div className="tree-header">
        <h3>Project</h3>
        <span className="spacer" />
        <button
          type="button"
          className="icon tree-action"
          aria-label="New component"
          title={`New component${activeFolder ? ` in ${activeFolder}` : ""}`}
          onClick={() => startCreate("component")}
        >
          <span className="kind component">C</span>+
        </button>
        <button
          type="button"
          className="icon tree-action"
          aria-label="New dataclass"
          title={`New dataclass${activeFolder ? ` in ${activeFolder}` : ""}`}
          onClick={() => startCreate("dataclass")}
        >
          <span className="kind dataclass">D</span>+
        </button>
        {onCreateInterface && (
          <button
            type="button"
            className="icon tree-action"
            aria-label="New interface"
            title={`New interface${activeFolder ? ` in ${activeFolder}` : ""}`}
            onClick={() => startCreate("interface")}
          >
            <span className="kind interface">I</span>+
          </button>
        )}
        {onCreateEnum && (
          <button
            type="button"
            className="icon tree-action"
            aria-label="New enum"
            title={`New enum${activeFolder ? ` in ${activeFolder}` : ""}`}
            onClick={() => startCreate("enum")}
          >
            <span className="kind enum">E</span>+
          </button>
        )}
        {onCreateError && (
          <button
            type="button"
            className="icon tree-action"
            aria-label="New error"
            title={`New error${activeFolder ? ` in ${activeFolder}` : ""}`}
            onClick={() => startCreate("error")}
          >
            <span className="kind error">!</span>+
          </button>
        )}
        {onCreateComposition && (
          <button
            type="button"
            className="icon tree-action"
            aria-label="New composition"
            title="New composition (e.g. testing, with fakes)"
            onClick={() => setCreating("composition")}
          >
            ⚙+
          </button>
        )}
        <button
          type="button"
          className="icon tree-action"
          aria-label="New folder"
          title={`New folder${activeFolder ? ` in ${activeFolder}` : ""}`}
          onClick={() => startCreate("folder")}
        >
          📁+
        </button>
      </div>
      <div
        className={`project-tree${dropTarget === "" ? " dropping" : ""}`}
        aria-label="Project structure"
        role="tree"
        {...dropProps("")}
        onClick={(e) => {
          // Clicking empty space targets the top level.
          if (e.target === e.currentTarget) setActiveFolder("");
        }}
      >
        <ul className="tree">
          {["default", ...Object.keys(project.compositions).sort()].map((name) => {
            const c = name === "default" ? project.composition : project.compositions[name];
            const count = (c?.bindings.length ?? 0) + (c?.instances.length ?? 0);
            const id = compositionId(name);
            return (
              <li key={id}>
                <button
                  type="button"
                  className={`tree-item composition-item${selectedId === id ? " selected" : ""}`}
                  onClick={() => onSelect(id)}
                  title={`The ${name} composition: how the program is assembled`}
                >
                  <span className="kind composition" aria-hidden="true">⚙</span>
                  <span className="tree-name">
                    {name === "default" ? "Composition" : `Composition ${name}`}
                  </span>
                  <Markers id={id} problems={problems} changed={changed} />
                  {count > 0 && <span className="badge">{count}</span>}
                </button>
              </li>
            );
          })}
          {creating === "composition" && (
            <li>
              <CreateInput
                kind="composition"
                onCancel={() => setCreating(null)}
                onCreate={(name) => {
                  setCreating(null);
                  onCreateComposition?.(name);
                }}
              />
            </li>
          )}
        </ul>
        {renderLevel("", 0)}
      </div>
    </>
  );
}

interface CreateInputProps {
  kind: CreateKind;
  onCreate: (name: string) => void;
  onCancel: () => void;
}

/** Inline name entry; Enter creates, Escape or leaving cancels. */
function CreateInput({ kind, onCreate, onCancel }: CreateInputProps) {
  const [text, setText] = useState("");
  const create = () => (text.trim() ? onCreate(text.trim()) : onCancel());
  return (
    <div className="tree-create">
      {kind === "folder" ? (
        <span aria-hidden="true">📁</span>
      ) : kind === "composition" ? (
        <span aria-hidden="true">⚙</span>
      ) : (
        <span className={`kind ${kind}`} aria-hidden="true">
          {MARK[kind as Kind]}
        </span>
      )}
      <input
        aria-label={CREATE[kind].label}
        placeholder={CREATE[kind].placeholder}
        value={text}
        autoFocus
        spellCheck={false}
        onChange={(e) => setText(e.target.value)}
        onKeyDown={(e) => {
          if (e.key === "Enter") {
            e.preventDefault();
            create();
          } else if (e.key === "Escape") {
            onCancel();
          }
        }}
        onBlur={onCancel}
      />
    </div>
  );
}

interface FolderNodeProps {
  folder: string;
  active: boolean;
  onActivate: () => void;
  open: boolean;
  dropping: boolean;
  dropProps: React.HTMLAttributes<HTMLElement>;
  onToggle: () => void;
  onRename: (to: string) => void;
  onRemove: () => void;
  children: React.ReactNode;
}

function FolderNode({
  folder,
  active,
  onActivate,
  open,
  dropping,
  dropProps,
  onToggle,
  onRename,
  onRemove,
  children,
}: FolderNodeProps) {
  const name = folder.split("/").pop() ?? folder;
  const [editing, setEditing] = useState(false);
  const [text, setText] = useState(name);
  const commit = () => {
    setEditing(false);
    const parent = folder.split("/").slice(0, -1).join("/");
    if (text.trim() && text.trim() !== name) onRename(parent ? `${parent}/${text}` : text);
  };
  return (
    <li className="tree-folder" aria-label={`Folder ${folder}`}>
      <div
        className={`folder-row${dropping ? " dropping" : ""}${active ? " active" : ""}`}
        onClick={onActivate}
        {...dropProps}
      >
        <button
          type="button"
          className="folder-toggle"
          aria-expanded={open}
          aria-label={`${open ? "Collapse" : "Expand"} ${name}`}
          onClick={onToggle}
        >
          {open ? "▾" : "▸"}
        </button>
        {editing ? (
          <input
            aria-label="Folder name"
            className="folder-name-input"
            value={text}
            autoFocus
            onChange={(e) => setText(e.target.value)}
            onBlur={commit}
            onKeyDown={(e) => {
              if (e.key === "Enter") commit();
              if (e.key === "Escape") {
                setText(name);
                setEditing(false);
              }
            }}
          />
        ) : (
          <span
            className="folder-name"
            title="Double-click to rename"
            onDoubleClick={() => {
              setText(name);
              setEditing(true);
            }}
          >
            📁 {name}
          </span>
        )}
        <button
          type="button"
          className="icon danger mini folder-remove"
          aria-label={`Remove folder ${folder}`}
          title="Remove folder (its contents move up)"
          onClick={onRemove}
        >
          ✕
        </button>
      </div>
      {open && children}
    </li>
  );
}
