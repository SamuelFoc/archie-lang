import { useEffect, useId, useRef, useState } from "react";

import type { Component } from "./api/types";

export interface SuggestOption {
  value: string;
  label: string;
  detail?: string;
}

interface SuggestInputProps {
  value: string; // Currently selected option value (may be unknown).
  options: SuggestOption[];
  label: string;
  placeholder?: string;
  onChange: (componentId: string) => void;
  /** Cmd-click (Ctrl-click elsewhere) or Cmd/Ctrl+Enter opens the target. */
  onOpen?: (value: string) => void;
  className?: string;
  /** Minimum width in characters. */
  minSize?: number;
  autoFocus?: boolean;
  /** Syntax-highlighted rendering of the text, shown while not editing. */
  highlight?: (text: string) => React.ReactNode;
}

const isMac = typeof navigator !== "undefined" && /Mac|iPhone|iPad/.test(navigator.platform);
const openKey = isMac ? "⌘" : "Ctrl";

/** True while Cmd (macOS) or Ctrl is held, to show the link affordance. */
function useModifierHeld(): boolean {
  const [held, setHeld] = useState(false);
  useEffect(() => {
    const update = (e: KeyboardEvent) => setHeld(isMac ? e.metaKey : e.ctrlKey);
    const reset = () => setHeld(false);
    window.addEventListener("keydown", update);
    window.addEventListener("keyup", update);
    window.addEventListener("blur", reset);
    return () => {
      window.removeEventListener("keydown", update);
      window.removeEventListener("keyup", update);
      window.removeEventListener("blur", reset);
    };
  }, []);
  return held;
}

function rank(options: SuggestOption[], query: string): SuggestOption[] {
  const q = query.trim().toLowerCase();
  if (!q) return options;
  const label = (o: SuggestOption) => o.label.toLowerCase();
  const starts = options.filter((o) => label(o).startsWith(q));
  const contains = options.filter((o) => !label(o).startsWith(q) && label(o).includes(q));
  return [...starts, ...contains];
}

/**
 * Inline, code-styled input with type-ahead suggestions. Only an existing
 * option can be chosen, so the stored value is always valid; unmatched text
 * is reverted when the input loses focus.
 */
export function SuggestInput({
  value,
  options: candidates,
  label,
  placeholder = "",
  onChange,
  onOpen,
  className = "",
  minSize = 6,
  highlight,
  autoFocus = false,
}: SuggestInputProps) {
  const modifierHeld = useModifierHeld();
  const current = candidates.find((c) => c.value === value);
  const currentText = current?.label ?? value;
  const [text, setText] = useState(currentText);
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(0);
  const listId = useId();
  const inputRef = useRef<HTMLInputElement>(null);

  // Follow renames and external changes while not being edited.
  useEffect(() => {
    if (!open) setText(currentText);
  }, [currentText, open]);

  const suggestions = open ? rank(candidates, text) : [];
  const exact = candidates.find((c) => c.label === text.trim());

  const choose = (option: SuggestOption) => {
    setText(option.label);
    setOpen(false);
    if (option.value !== value) onChange(option.value);
  };

  const cancel = () => {
    setText(currentText);
    setOpen(false);
  };

  const open_ = () => {
    if (!current || !onOpen) return;
    setOpen(false);
    setText(currentText);
    onOpen(current.value);
  };

  const onKeyDown = (e: React.KeyboardEvent<HTMLInputElement>) => {
    if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) {
      e.preventDefault();
      open_();
    } else if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      e.preventDefault();
      setOpen(true);
      const n = Math.max(suggestions.length, 1);
      setActive((i) => (e.key === "ArrowDown" ? i + 1 : i - 1 + n) % n);
    } else if ((e.key === "Enter" || e.key === "Tab") && open) {
      const pick = suggestions[active] ?? exact;
      if (pick) {
        if (e.key === "Enter") e.preventDefault();
        choose(pick);
      }
    } else if (e.key === "Escape") {
      cancel();
      inputRef.current?.blur();
    }
  };

  // An empty value is a deliberate blank (e.g. the "new row"), not an error.
  const unmatched = !open && !current && value !== "";
  const linkable = Boolean(current && onOpen);
  return (
    <span className={`picker${highlight && !open ? " highlighted" : ""}`}>
      {highlight && !open && text && (
        // An input cannot colour parts of its text: draw a coloured copy over
        // it (click-through); the real input is used as soon as it is focused.
        <span className={`code-input picker-overlay ${className}`} aria-hidden="true">
          {highlight(text)}
        </span>
      )}
      <input
        ref={inputRef}
        autoFocus={autoFocus}
        role="combobox"
        aria-label={label}
        aria-expanded={open && suggestions.length > 0}
        aria-controls={listId}
        aria-autocomplete="list"
        aria-invalid={unmatched}
        aria-activedescendant={
          open && suggestions[active] ? `${listId}-${active}` : undefined
        }
        className={`code-input ${className}${unmatched || (open && !exact && text.trim()) ? " missing" : ""}${
          linkable && modifierHeld ? " link-hint" : ""
        }`}
        value={text}
        style={{ width: `${Math.max(text.length || placeholder.length, minSize) + 0.3}ch` }}
        spellCheck={false}
        autoComplete="off"
        placeholder={placeholder}
        title={
          unmatched
            ? `Unknown: ${value}`
            : linkable
              ? `${openKey}-click to open ${currentText}`
              : undefined
        }
        onMouseDown={(e) => {
          if (linkable && (e.metaKey || e.ctrlKey)) {
            // Navigate instead of focusing/editing the input.
            e.preventDefault();
            open_();
          }
        }}
        onFocus={(e) => {
          e.target.select();
          setActive(0);
          setOpen(true);
        }}
        onChange={(e) => {
          setText(e.target.value);
          setActive(0);
          setOpen(true);
        }}
        onKeyDown={onKeyDown}
        onBlur={() => {
          if (exact) choose(exact);
          else cancel();
        }}
      />
      {open && suggestions.length > 0 && (
        <ul className="suggestions" role="listbox" id={listId}>
          {suggestions.map((c, i) => (
            <li
              key={c.value}
              id={`${listId}-${i}`}
              role="option"
              aria-selected={i === active}
              className={i === active ? "active" : ""}
              // mousedown, not click: runs before the input's blur.
              onMouseDown={(e) => {
                e.preventDefault();
                choose(c);
              }}
              onMouseEnter={() => setActive(i)}
            >
              {c.label}
              {c.detail && <span className="muted"> — {c.detail}</span>}
            </li>
          ))}
        </ul>
      )}
    </span>
  );
}

interface ComponentPickerProps {
  value: string; // Component ID currently referenced (may be missing).
  candidates: Component[];
  label: string;
  placeholder?: string;
  onChange: (componentId: string) => void;
  onOpen?: (componentId: string) => void;
}

/** Choose a component by name; the stored value is its stable ID. */
export function ComponentPicker({ candidates, placeholder = "Component", ...props }: ComponentPickerProps) {
  const options = candidates.map((c) => ({
    value: c.id,
    label: c.name,
    ...(c.description ? { detail: c.description } : {}),
  }));
  return <SuggestInput {...props} options={options} placeholder={placeholder} className="type" />;
}
