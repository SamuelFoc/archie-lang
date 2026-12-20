import type { Project } from "./api/types";

// Folders are editor organization only. Items name their folder in `folder`
// ("billing/carts"); the project lists all folders (so empty ones persist).

export function normalizeFolder(path: string): string {
  return path
    .split("/")
    .map((part) => part.trim())
    .filter(Boolean)
    .join("/");
}

const parentOf = (path: string) => path.split("/").slice(0, -1).join("/");
const within = (path: string, folder: string) => path === folder || path.startsWith(`${folder}/`);

/** Declared folders, folders used by items, and all their ancestors. */
export function allFolders(project: Project): string[] {
  const found = new Set<string>();
  const add = (path: string) => {
    for (let p = normalizeFolder(path); p; p = parentOf(p)) found.add(p);
  };
  project.folders.forEach(add);
  project.components.forEach((c) => add(c.folder));
  project.dataclasses.forEach((d) => add(d.folder));
  project.interfaces.forEach((i) => add(i.folder));
  project.enums.forEach((e) => add(e.folder));
  project.errors.forEach((e) => add(e.folder));
  return [...found].sort((a, b) => a.localeCompare(b));
}

export function moveItem(project: Project, id: string, folder: string): Project {
  const to = normalizeFolder(folder);
  return {
    ...project,
    components: project.components.map((c) => (c.id === id ? { ...c, folder: to } : c)),
    dataclasses: project.dataclasses.map((d) => (d.id === id ? { ...d, folder: to } : d)),
    interfaces: project.interfaces.map((i) => (i.id === id ? { ...i, folder: to } : i)),
    enums: project.enums.map((e) => (e.id === id ? { ...e, folder: to } : e)),
    errors: project.errors.map((e) => (e.id === id ? { ...e, folder: to } : e)),
  };
}

export function addFolder(project: Project, path: string): Project {
  const folder = normalizeFolder(path);
  if (!folder || allFolders(project).includes(folder)) return project;
  return { ...project, folders: [...project.folders, folder].sort() };
}

function remap(project: Project, fn: (path: string) => string): Project {
  return {
    ...project,
    folders: [...new Set(project.folders.map(fn).filter(Boolean))].sort(),
    components: project.components.map((c) => ({ ...c, folder: fn(c.folder) })),
    dataclasses: project.dataclasses.map((d) => ({ ...d, folder: fn(d.folder) })),
    interfaces: project.interfaces.map((i) => ({ ...i, folder: fn(i.folder) })),
    enums: project.enums.map((e) => ({ ...e, folder: fn(e.folder) })),
    errors: project.errors.map((e) => ({ ...e, folder: fn(e.folder) })),
  };
}

/** Rename (or move) a folder with everything inside it. */
export function renameFolder(project: Project, from: string, to: string): Project {
  const target = normalizeFolder(to);
  if (!target || target === from || within(target, from)) return project;
  return remap(project, (path) =>
    within(path, from) ? target + path.slice(from.length) : path,
  );
}

/** Remove a folder; its contents move up one level. */
export function removeFolder(project: Project, folder: string): Project {
  const parent = parentOf(folder);
  return remap(project, (path) => {
    if (!within(path, folder)) return path;
    const rest = path.slice(folder.length).replace(/^\//, "");
    return normalizeFolder(parent && rest ? `${parent}/${rest}` : parent || rest);
  });
}
