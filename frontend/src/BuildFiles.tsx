import { useState } from "react";

import type { Build } from "./api/types";

interface BuildFilesProps {
  build: Build | null;
  openFile: string | null;
  onOpen: (path: string) => void;
}

interface Node {
  folders: Map<string, Node>;
  files: string[];
}

function tree(paths: string[]): Node {
  const root: Node = { folders: new Map(), files: [] };
  for (const path of paths) {
    const parts = path.split("/");
    let node = root;
    for (const part of parts.slice(0, -1)) {
      if (!node.folders.has(part)) node.folders.set(part, { folders: new Map(), files: [] });
      node = node.folders.get(part)!;
    }
    node.files.push(path);
  }
  return root;
}

/** The generated files of the last build, collapsed by default. */
export function BuildFiles({ build, openFile, onOpen }: BuildFilesProps) {
  const [open, setOpen] = useState(false);
  const [collapsed, setCollapsed] = useState<Set<string>>(new Set());

  const toggle = (path: string) =>
    setCollapsed((c) => {
      const next = new Set(c);
      if (next.has(path)) next.delete(path);
      else next.add(path);
      return next;
    });

  const render = (node: Node, prefix: string) => (
    <ul className="tree">
      {[...node.folders.entries()]
        .sort(([a], [b]) => a.localeCompare(b))
        .map(([name, child]) => {
          const path = prefix ? `${prefix}/${name}` : name;
          const expanded = !collapsed.has(path);
          return (
            <li key={path} className="tree-folder" aria-label={`Build folder ${path}`}>
              <div className="folder-row">
                <button
                  type="button"
                  className="folder-toggle"
                  aria-expanded={expanded}
                  aria-label={`${expanded ? "Collapse" : "Expand"} ${name}`}
                  onClick={() => toggle(path)}
                >
                  {expanded ? "▾" : "▸"}
                </button>
                <span className="folder-name" onClick={() => toggle(path)}>
                  📁 {name}
                </span>
              </div>
              {expanded && render(child, path)}
            </li>
          );
        })}
      {[...node.files].sort().map((path) => (
        <li key={path}>
          <button
            type="button"
            className={`tree-item${openFile === path ? " selected" : ""}`}
            onClick={() => onOpen(path)}
          >
            <span className="kind file" aria-hidden="true">
              py
            </span>
            <span className="tree-name">{path.split("/").pop()}</span>
          </button>
        </li>
      ))}
    </ul>
  );

  return (
    <section className="build-files" aria-label="Build files">
      <div className="tree-header">
        <button
          type="button"
          className="section-toggle"
          aria-expanded={open}
          aria-label={open ? "Hide generated files" : "Show generated files"}
          onClick={() => setOpen((o) => !o)}
        >
          <span className="folder-toggle-icon">{open ? "▾" : "▸"}</span>
          <h3>Build</h3>
        </button>
        <span className="spacer" />
        {build && (
          <code className="muted build-id" title={`Build ${build.manifest.id}`}>
            {build.manifest.id.slice(0, 8)}
          </code>
        )}
      </div>
      {open &&
        (build ? (
          render(tree(build.manifest.files.filter((f) => !f.endsWith("__init__.py"))), "")
        ) : (
          <p className="muted build-empty">Build the project to see the generated code.</p>
        ))}
    </section>
  );
}
