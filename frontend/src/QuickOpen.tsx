import { useEffect, useRef, useState } from "react";

import type { Project } from "./api/types";
import type { SearchItem } from "./references";
import { search } from "./references";

const KIND_LABEL: Record<SearchItem["kind"], string> = {
  component: "component",
  dataclass: "dataclass",
  interface: "interface",
  enum: "enum",
  error: "error",
  composition: "composition",
  method: "method",
};

/** ⌘P / Ctrl+P: fuzzy search over the project's items and methods. */
export function QuickOpen({
  project,
  onOpen,
  onClose,
}: {
  project: Project;
  onOpen: (item: SearchItem) => void;
  onClose: () => void;
}) {
  const [query, setQuery] = useState("");
  const [active, setActive] = useState(0);
  const input = useRef<HTMLInputElement>(null);
  const results = search(project, query);

  useEffect(() => input.current?.focus(), []);
  useEffect(() => setActive(0), [query]);

  const open = (item: SearchItem | undefined) => {
    if (!item) return;
    onOpen(item);
    onClose();
  };

  return (
    <div className="quick-open-backdrop" onMouseDown={onClose}>
      <div
        className="quick-open"
        role="dialog"
        aria-label="Quick open"
        onMouseDown={(e) => e.stopPropagation()}
      >
        <input
          ref={input}
          aria-label="Search the project"
          placeholder="Search components, dataclasses, interfaces, methods…"
          value={query}
          role="combobox"
          aria-expanded="true"
          aria-controls="quick-open-results"
          onChange={(e) => setQuery(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Escape") onClose();
            else if (e.key === "ArrowDown") {
              e.preventDefault();
              setActive((a) => Math.min(a + 1, results.length - 1));
            } else if (e.key === "ArrowUp") {
              e.preventDefault();
              setActive((a) => Math.max(a - 1, 0));
            } else if (e.key === "Enter") {
              e.preventDefault();
              open(results[active]);
            }
          }}
        />
        <ul id="quick-open-results" role="listbox" aria-label="Search results">
          {results.map((item, i) => (
            <li
              key={`${item.kind}-${item.id}-${item.method ?? ""}`}
              role="option"
              aria-selected={i === active}
              className={i === active ? "active" : ""}
              onMouseEnter={() => setActive(i)}
              onClick={() => open(item)}
            >
              <span className={`kind-label kind-${item.kind}`}>{KIND_LABEL[item.kind]}</span>
              <span className="result-name">{item.name}</span>
              {item.detail && <span className="muted result-detail">{item.detail}</span>}
            </li>
          ))}
          {results.length === 0 && <li className="muted">No matches.</li>}
        </ul>
      </div>
    </div>
  );
}
