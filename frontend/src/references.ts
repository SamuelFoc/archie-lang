// Project-wide lookups for navigation (Layer 11): reverse references
// ("used by"), quick-open search, unsaved and changed items, and problems by
// item. Pure functions over the project source; the backend stays
// authoritative for validation.
import type { Diagnostic, Method, Project } from "./api/types";
import { COMPOSITION_ID, compositionId } from "./ProjectTree";

export interface Reference {
  /** Item to open: component, dataclass, interface or composition ID. */
  id: string;
  /** Where the reference is, e.g. "Checkout requires pricing". */
  label: string;
}

const ID = /[a-z][a-z0-9]*(?:[-_][a-z0-9]+)*/g;

/** Dataclass/interface IDs mentioned by a type or dependency target. */
const idsIn = (ref: string): string[] => ref.match(ID) ?? [];

function compositions(project: Project) {
  return [
    { name: "default", id: COMPOSITION_ID, composition: project.composition },
    ...Object.entries(project.compositions)
      .sort(([a], [b]) => a.localeCompare(b))
      .map(([name, composition]) => ({ name, id: compositionId(name), composition })),
  ];
}

function typeUses(project: Project) {
  const uses: { owner: string; label: string; type: string }[] = [];
  const methods = (owner: string, ownerName: string, list: Method[]) => {
    for (const m of list) {
      uses.push({ owner, label: `${ownerName}.${m.name} returns`, type: m.returns });
      for (const e of m.fails) uses.push({ owner, label: `${ownerName}.${m.name} fails`, type: e });
      for (const p of m.parameters) {
        uses.push({ owner, label: `${ownerName}.${m.name}(${p.name})`, type: p.type });
      }
    }
  };
  for (const c of project.components) {
    methods(c.id, c.name, c.methods);
    for (const f of c.state) uses.push({ owner: c.id, label: `${c.name} state ${f.name}`, type: f.type });
    for (const f of c.settings) {
      uses.push({ owner: c.id, label: `${c.name} setting ${f.name}`, type: f.type });
    }
  }
  for (const d of project.dataclasses) {
    for (const f of d.fields) uses.push({ owner: d.id, label: `${d.name}.${f.name}`, type: f.type });
    methods(d.id, d.name, [...d.factories, ...d.methods]);
  }
  for (const i of project.interfaces) methods(i.id, i.name, i.methods);
  for (const e of project.errors) {
    for (const f of e.fields) uses.push({ owner: e.id, label: `${e.name}.${f.name}`, type: f.type });
  }
  return uses;
}

/** Everything that refers to the item `id`. */
export function usedBy(project: Project, id: string): Reference[] {
  const refs: Reference[] = [];
  for (const c of project.components) {
    for (const d of c.dependencies) {
      const instance = compositions(project)
        .flatMap((x) => x.composition.instances)
        .find((i) => i.id === d.target);
      if (idsIn(d.target).includes(id) || instance?.component === id) {
        refs.push({ id: c.id, label: `${c.name} requires ${d.name}` });
      }
    }
    if (c.implements.includes(id)) refs.push({ id: c.id, label: `${c.name} implements it` });
  }
  for (const { name, id: cid, composition } of compositions(project)) {
    for (const i of composition.instances) {
      if (i.component === id) refs.push({ id: cid, label: `${name} composition: instance ${i.name}` });
    }
    for (const b of composition.bindings) {
      const targets = [b.target, ...Object.values(b.targets ?? {})];
      if (b.type === id) refs.push({ id: cid, label: `${name} composition binds it` });
      else if (targets.includes(id)) refs.push({ id: cid, label: `${name} composition binds it to ${b.type}` });
    }
  }
  for (const use of typeUses(project)) {
    if (use.owner !== id && idsIn(use.type).includes(id)) {
      refs.push({ id: use.owner, label: use.label });
    }
  }
  return refs;
}

export type ItemKind = "component" | "dataclass" | "interface" | "enum" | "error" | "composition" | "method";

export interface SearchItem {
  kind: ItemKind;
  /** Item to open. */
  id: string;
  name: string;
  /** Owner name for methods; description otherwise. */
  detail: string;
  /** For methods: the method name, to scroll to. */
  method?: string;
}

export function searchItems(project: Project): SearchItem[] {
  const items: SearchItem[] = [];
  const owners = [
    ...project.components.map((c) => ({ kind: "component" as const, o: c, methods: c.methods })),
    ...project.dataclasses.map((d) => ({
      kind: "dataclass" as const,
      o: d,
      methods: [...d.factories, ...d.methods],
    })),
    ...project.interfaces.map((i) => ({ kind: "interface" as const, o: i, methods: i.methods })),
  ];
  for (const { kind, o } of owners) items.push({ kind, id: o.id, name: o.name, detail: o.description });
  for (const e of project.enums) items.push({ kind: "enum", id: e.id, name: e.name, detail: e.description });
  for (const e of project.errors) items.push({ kind: "error", id: e.id, name: e.name, detail: e.description });
  for (const { name, id } of compositions(project)) {
    const label = name === "default" ? "Composition" : `Composition ${name}`;
    items.push({ kind: "composition", id, name: label, detail: "" });
  }
  for (const { o, methods } of owners) {
    for (const m of methods) {
      items.push({ kind: "method", id: o.id, name: m.name, detail: o.name, method: m.name });
    }
  }
  return items;
}

/** Subsequence match score (higher is better), or null if no match. Prefers
 * matches at the start and at word boundaries, like editor quick-open. */
export function matchScore(query: string, text: string): number | null {
  const q = query.toLowerCase().replace(/\s+/g, "");
  const t = text.toLowerCase();
  if (!q) return 0;
  let score = 0;
  let at = 0;
  for (const ch of q) {
    const found = t.indexOf(ch, at);
    if (found < 0) return null;
    const original = text[found] ?? "";
    const boundary =
      found === 0 ||
      /[^a-z0-9]/.test(t[found - 1] ?? "") ||
      (/[A-Z]/.test(original) && /[a-z]/.test(text[found - 1] ?? "")); // camelCase
    score += found === at ? 3 : boundary ? 2 : 1;
    at = found + 1;
  }
  return score - t.length / 100 + (t.startsWith(q) ? 5 : 0);
}

export function search(project: Project, query: string, limit = 50): SearchItem[] {
  return searchItems(project)
    .map((item) => {
      const name = matchScore(query, item.name);
      const full = name ?? matchScore(query, `${item.detail} ${item.name}`);
      return { item, score: name !== null ? name + 10 : full };
    })
    .filter((x): x is { item: SearchItem; score: number } => x.score !== null)
    .sort((a, b) => b.score - a.score)
    .slice(0, limit)
    .map((x) => x.item);
}

/** IDs of items whose source differs between two versions of a project. */
export function changedItems(before: Project, after: Project): Set<string> {
  const changed = new Set<string>();
  const compare = <T extends { id: string }>(a: T[], b: T[]) => {
    const old = new Map(a.map((x) => [x.id, JSON.stringify(x)]));
    for (const x of b) if (old.get(x.id) !== JSON.stringify(x)) changed.add(x.id);
    const now = new Set(b.map((x) => x.id));
    for (const x of a) if (!now.has(x.id)) changed.add(x.id);
  };
  compare(before.components, after.components);
  compare(before.dataclasses, after.dataclasses);
  compare(before.interfaces, after.interfaces);
  compare(before.enums, after.enums);
  compare(before.errors, after.errors);
  const named = (p: Project) => compositions(p).map((x) => ({ ...x.composition, id: x.id }));
  compare(named(before), named(after));
  return changed;
}

export type Severity = "error" | "warning";

/** Worst severity per item ID. */
export function problemsByItem(diagnostics: Diagnostic[]): Map<string, Severity> {
  const result = new Map<string, Severity>();
  for (const d of diagnostics) {
    if (!d.component_id) continue;
    if (result.get(d.component_id) !== "error") result.set(d.component_id, d.severity);
  }
  return result;
}
