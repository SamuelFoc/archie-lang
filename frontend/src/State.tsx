import { useRef } from "react";

import type { Dataclass, SettingField, StateField } from "./api/types";
import { draftBlur } from "./AddLine";
import { SuggestInput } from "./ComponentPicker";
import { DraftInput, focusLater } from "./Methods";
import { highlightType, typeOptions } from "./typeOptions";

interface AddingProps {
  /** Show the row for a new entry (opened from the card's add line). */
  adding?: boolean;
  onAddingEnd?: () => void;
}

interface StateProps extends AddingProps {
  state: StateField[];
  dataclasses: Dataclass[];
  onChange: (state: StateField[]) => void;
}

/** `state name: Type = initial` lines (remembered between calls). */
export function State({ state, dataclasses, onChange, ...adding }: StateProps) {
  return (
    <ValueDeclarations
      {...adding}
      keyword="state"
      title="Remembered between calls. One shared instance per program; values are replaced, never changed in place."
      fields={state.map((f) => ({ ...f, value: f.initial }))}
      dataclasses={dataclasses}
      newValue={{ type: "Integer", value: "0" }}
      onChange={(fields) =>
        onChange(fields.map(({ value, ...f }) => ({ ...f, initial: value })))
      }
    />
  );
}

interface SettingsProps extends AddingProps {
  settings: SettingField[];
  dataclasses: Dataclass[];
  onChange: (settings: SettingField[]) => void;
}

/** `setting name: Type = default` lines (read-only; the composition may override). */
export function Settings({ settings, dataclasses, onChange, ...adding }: SettingsProps) {
  return (
    <ValueDeclarations
      {...adding}
      keyword="setting"
      title="Read-only. The composition may override the default: instance x = Component(name=value)."
      fields={settings.map((f) => ({ ...f, value: f.default }))}
      dataclasses={dataclasses}
      newValue={{ type: "Integer", value: "0" }}
      onChange={(fields) =>
        onChange(fields.map(({ value, ...f }) => ({ ...f, default: value })))
      }
    />
  );
}

interface Declared {
  name: string;
  type: string;
  value: string;
  description: string;
}

interface ValueDeclarationsProps extends AddingProps {
  keyword: "state" | "setting";
  title: string;
  fields: Declared[];
  dataclasses: Dataclass[];
  newValue: { type: string; value: string };
  onChange: (fields: Declared[]) => void;
}

/** Shared editor for `<keyword> name: Type = literal` lines. */
function ValueDeclarations({
  keyword,
  title,
  fields: state,
  dataclasses,
  newValue,
  onChange,
  adding = true,
  onAddingEnd = () => {},
}: ValueDeclarationsProps) {
  const label = keyword === "state" ? "State" : "Setting";
  const sectionRef = useRef<HTMLElement>(null);
  const options = typeOptions(dataclasses, { allowVoid: false });
  const update = (index: number, field: Declared) =>
    onChange(state.map((f, i) => (i === index ? field : f)));

  const add = (name: string) => {
    onAddingEnd();
    onChange([...state, { name, ...newValue, description: "" }]);
    focusLater(sectionRef.current, `[data-state="${state.length}"] [aria-label="${label} type"]`);
  };

  return (
    state.length === 0 && !adding ? null : (
    <section className="class-section" aria-label={label} ref={sectionRef}>
      {state.map((field, index) => (
        <div className="decl" key={index} data-state={index}>
          <span className="decl-keyword" title={title}>
            {keyword}
          </span>
          <input
            aria-label={`${label} name`}
            className="code-input var-name"
            value={field.name}
            style={{ width: `${Math.max(field.name.length, 1) + 0.3}ch` }}
            spellCheck={false}
            title={`Clear the name to remove this ${keyword}`}
            onChange={(e) => update(index, { ...field, name: e.target.value })}
            onBlur={() => {
              if (!field.name.trim()) onChange(state.filter((_, i) => i !== index));
            }}
          />
          <span className="punct colon">:</span>
          <SuggestInput
            label={`${label} type`}
            className="type"
            minSize={1}
            value={field.type}
            options={options}
            highlight={highlightType}
            onChange={(type) => update(index, { ...field, type })}
          />
          <span className="punct assign">=</span>
          <input
            aria-label={keyword === "state" ? "Initial value" : "Default value"}
            className="code-input literal"
            value={field.value}
            placeholder="value"
            style={{ width: `${Math.max(field.value.length, 5) + 0.3}ch` }}
            spellCheck={false}
            title='A literal: 0, "text", True, [], {}, Cart(items=[], total=0.0)'
            onChange={(e) => update(index, { ...field, value: e.target.value })}
          />
        </div>
      ))}
      {adding && (
        <div className="decl draft" onBlur={draftBlur(onAddingEnd)}>
          <span className="decl-keyword">{keyword}</span>
          <DraftInput
            label={`New ${keyword} name`}
            placeholder="name"
            className="var-name"
            autoFocus
            onCommit={add}
          />
        </div>
      )}
    </section>
    )
  );
}
