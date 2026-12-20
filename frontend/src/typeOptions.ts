import { createElement } from "react";
import type { ReactNode } from "react";

import type { SuggestOption } from "./ComponentPicker";
import type { Dataclass, DataclassShape } from "./api/types";
import { ARCHIE_TYPES } from "./api/types";

type Named = Pick<Dataclass | DataclassShape, "id" | "name">;

/** Human-readable form of a type reference: dataclass IDs become names. */
export function displayType(ref: string, dataclasses: Named[]): string {
  const names = new Map(dataclasses.map((d) => [d.id, d.name]));
  return ref.replace(/[a-z][a-z0-9]*(?:[-_][a-z0-9]+)*/g, (id) => names.get(id) ?? id);
}

/**
 * Suggestions for type pickers: built-in types, the project's dataclasses
 * and List[...], Map[String, ...] and Optional[...] of each. The stored value is the type reference (dataclasses
 * by ID); the label shows names. Validation stays in the backend.
 */
export function typeOptions(
  dataclasses: Named[],
  { allowVoid }: { allowVoid: boolean },
): SuggestOption[] {
  const scalars = [
    ...ARCHIE_TYPES.filter((t) => t !== "Void").map((t) => ({ value: t, label: t })),
    ...(allowVoid ? [{ value: "Void", label: "Void" }] : []),
    ...dataclasses.map((d) => ({ value: d.id, label: d.name })),
  ];
  const values = scalars.filter((t) => t.value !== "Void");
  const lists = values.map((t) => ({ value: `List[${t.value}]`, label: `List[${t.label}]` }));
  const maps = values.map((t) => ({
    value: `Map[String, ${t.value}]`,
    label: `Map[String, ${t.label}]`,
  }));
  const optionals = values.map((t) => ({
    value: `Optional[${t.value}]`,
    label: `Optional[${t.label}]`,
  }));
  return [...scalars, ...lists, ...maps, ...optionals];
}

/** Type text with coloured brackets, e.g. List[String], Map[String, Cart]. */
export function highlightType(text: string): ReactNode {
  return text.split(/([[\]])/).map((part, i) =>
    part === "[" || part === "]"
      ? createElement("span", { key: i, className: "bracket" }, part)
      : part,
  );
}
