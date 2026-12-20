import { useRef, useState } from "react";

import { AddLine, draftBlur } from "./AddLine";

import type { Dataclass, DataclassField, Named } from "./api/types";
import { SuggestInput } from "./ComponentPicker";
import { AutoTextarea, DraftInput, Methods, focusLater } from "./Methods";
import { highlightType, typeOptions } from "./typeOptions";

interface DataclassEditorProps {
  dataclass: Dataclass;
  dataclasses: Named[];
  errors?: Named[];
  onChange: (dataclass: Dataclass) => void;
  onDelete: () => void;
}

/** A dataclass in the same class-like card as components. */
export function DataclassEditor({ dataclass, dataclasses, errors = [], onChange, onDelete }: DataclassEditorProps) {
  const self = { value: dataclass.id, label: dataclass.name || dataclass.id };
  const [adding, setAdding] = useState<string | null>(null);
  const end = () => setAdding(null);
  return (
    <article className="class-card" aria-label={`Dataclass ${dataclass.name}`}>
      <header className="class-header">
        <span className="keyword">dataclass</span>
        <input
          aria-label="Dataclass name"
          className="class-name"
          value={dataclass.name}
          style={{ width: `${Math.max(dataclass.name.length, 8) + 1}ch` }}
          placeholder="Name"
          spellCheck={false}
          title={`ID: ${dataclass.id} (stable; type references use it)`}
          onChange={(e) => onChange({ ...dataclass, name: e.target.value })}
        />
        <span className="spacer" />
        <button
          type="button"
          className="icon danger"
          onClick={onDelete}
          aria-label="Delete dataclass"
          title="Delete dataclass"
        >
          🗑
        </button>
      </header>

      <AutoTextarea
        aria-label="Dataclass description"
        className="spec responsibility"
        value={dataclass.description}
        placeholder="What value does this dataclass represent?"
        onChange={(e) => onChange({ ...dataclass, description: e.target.value })}
      />

      <Fields
        fields={dataclass.fields}
        dataclasses={dataclasses}
        adding={adding === "field"}
        onAddingEnd={end}
        onChange={(fields) => onChange({ ...dataclass, fields })}
      />

      <Methods
        kind="factory"
        owner="dataclass"
        methods={dataclass.factories}
        ownerId={dataclass.id}
        dataclasses={dataclasses}
        errors={errors}
        fixedReturn={self}
        adding={adding === "factory"}
        onAddingEnd={end}
        onChange={(factories) => onChange({ ...dataclass, factories })}
      />

      <Methods
        owner="dataclass"
        methods={dataclass.methods}
        ownerId={dataclass.id}
        dataclasses={dataclasses}
        errors={errors}
        adding={adding === "method"}
        onAddingEnd={end}
        onChange={(methods) => onChange({ ...dataclass, methods })}
      />

      {adding === null && (
        <AddLine
          options={[
            { keyword: "field", hint: "a value the dataclass holds" },
            { keyword: "factory", hint: "a named way to create one" },
            { keyword: "method", hint: "behavior returning new values" },
          ]}
          onPick={setAdding}
        />
      )}
    </article>
  );
}

interface FieldsProps {
  fields: DataclassField[];
  dataclasses: Named[];
  onChange: (fields: DataclassField[]) => void;
  adding: boolean;
  onAddingEnd: () => void;
}

export function Fields({ fields, dataclasses, onChange, adding, onAddingEnd }: FieldsProps) {
  const sectionRef = useRef<HTMLElement>(null);
  const options = typeOptions(dataclasses, { allowVoid: false });
  const update = (index: number, field: DataclassField) =>
    onChange(fields.map((f, i) => (i === index ? field : f)));

  const add = (name: string) => {
    onAddingEnd();
    onChange([...fields, { name, type: "String", description: "", min: "", max: "" }]);
    focusLater(sectionRef.current, `[data-field="${fields.length}"] [aria-label="Field type"]`);
  };

  if (fields.length === 0 && !adding) return null;
  return (
    <section className="class-section" aria-label="Fields" ref={sectionRef}>
      {fields.map((field, index) => (
        <div className="decl" key={index} data-field={index}>
          <span className="decl-keyword">field</span>
          <input
            aria-label="Field name"
            className="code-input var-name"
            value={field.name}
            style={{ width: `${Math.max(field.name.length, 1) + 0.3}ch` }}
            spellCheck={false}
            title="Clear the name to remove this field"
            onChange={(e) => update(index, { ...field, name: e.target.value })}
            onBlur={() => {
              if (!field.name.trim()) onChange(fields.filter((_, i) => i !== index));
            }}
          />
          <span className="punct colon">:</span>
          <SuggestInput
            label="Field type"
            className="type"
            highlight={highlightType}
            minSize={1}
            value={field.type}
            options={options}
            onChange={(type) => update(index, { ...field, type })}
          />
          {isNumeric(field.type) && (
            <span className="bounds" aria-label="Constraints">
              <Bound label="Minimum" symbol="≥" value={field.min} onChange={(min) => update(index, { ...field, min })} />
              <Bound label="Maximum" symbol="≤" value={field.max} onChange={(max) => update(index, { ...field, max })} />
            </span>
          )}
        </div>
      ))}
      {adding && (
        <div className="decl draft" onBlur={draftBlur(onAddingEnd)}>
          <span className="decl-keyword">field</span>
          <DraftInput label="New field name" placeholder="name" className="var-name" autoFocus onCommit={add} />
        </div>
      )}
    </section>
  );
}

const NUMERIC = ["Integer", "Float", "Decimal"];

/** Integer, Float, Decimal or Optional of one: fields that may have bounds. */
export function isNumeric(type: string): boolean {
  const inner = /^Optional\[(.*)\]$/.exec(type.replace(/\s/g, ""))?.[1] ?? type.trim();
  return NUMERIC.includes(inner);
}

function Bound({
  label,
  symbol,
  value,
  onChange,
}: {
  label: string;
  symbol: string;
  value: string;
  onChange: (value: string) => void;
}) {
  return (
    <span className={`bound${value ? " set" : ""}`}>
      <span className="punct">{symbol}</span>
      <input
        aria-label={label}
        className="code-input literal"
        value={value}
        placeholder="–"
        style={{ width: `${Math.max(value.length, 1) + 0.5}ch` }}
        spellCheck={false}
        title={`${label} (inclusive); a violating value fails with InvalidValue. Leave empty for none.`}
        onChange={(e) => onChange(e.target.value)}
      />
    </span>
  );
}
