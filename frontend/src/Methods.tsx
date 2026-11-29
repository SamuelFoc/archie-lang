import { useLayoutEffect, useRef, useState } from "react";

import type { ArchieType, Method, Parameter } from "./api/types";
import { ARCHIE_TYPES, PARAMETER_TYPES } from "./api/types";
import { SuggestInput } from "./ComponentPicker";

const typeOptions = (types: readonly ArchieType[]) => types.map((t) => ({ value: t, label: t }));
const RETURN_OPTIONS = typeOptions(ARCHIE_TYPES);
const PARAMETER_OPTIONS = typeOptions(PARAMETER_TYPES);

function replaceAt<T>(items: T[], index: number, item: T): T[] {
  return items.map((existing, i) => (i === index ? item : existing));
}

function removeAt<T>(items: T[], index: number): T[] {
  return items.filter((_, i) => i !== index);
}

/**
 * Focus an element inside `root` once React has rendered it, unless the user
 * has moved focus elsewhere meanwhile (e.g. the entry was committed by
 * clicking another field).
 */
export function focusLater(root: HTMLElement | null, selector: string) {
  const before = document.activeElement;
  requestAnimationFrame(() => {
    if (document.activeElement !== before) return;
    root?.querySelector<HTMLElement>(selector)?.focus();
  });
}

/** A textarea that grows with its content. */
export function AutoTextarea(props: React.TextareaHTMLAttributes<HTMLTextAreaElement>) {
  const ref = useRef<HTMLTextAreaElement>(null);
  useLayoutEffect(() => {
    const el = ref.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = `${el.scrollHeight}px`;
  }, [props.value]);
  return <textarea ref={ref} rows={1} {...props} />;
}

interface DraftInputProps {
  label: string;
  placeholder: string;
  className?: string;
  inputRef?: React.Ref<HTMLInputElement>;
  onCommit: (text: string) => void;
}

/**
 * The trailing empty entry of a list. Typing a name and pressing Enter (or
 * leaving the field) turns it into a real entry; an empty draft is ignored.
 */
function DraftInput({ label, placeholder, className = "", inputRef, onCommit }: DraftInputProps) {
  const [text, setText] = useState("");
  const commit = () => {
    const name = text.trim();
    setText("");
    if (name) onCommit(name);
  };
  return (
    <input
      ref={inputRef}
      aria-label={label}
      className={`code-input draft-input ${className}`}
      value={text}
      placeholder={placeholder}
      style={{ width: `${Math.max(text.length || placeholder.length, 1) + 0.3}ch` }}
      spellCheck={false}
      onChange={(e) => setText(e.target.value)}
      onKeyDown={(e) => {
        if (e.key === "Enter") {
          e.preventDefault();
          commit();
        } else if (e.key === "Escape") {
          setText("");
        }
      }}
      onBlur={commit}
    />
  );
}

interface MethodsProps {
  methods: Method[];
  onChange: (methods: Method[]) => void;
}

export function Methods({ methods, onChange }: MethodsProps) {
  const sectionRef = useRef<HTMLElement>(null);

  const addMethod = (name: string) => {
    onChange([
      ...methods,
      { name, description: "", parameters: [], returns: "Void", visibility: "public" },
    ]);
    // Continue with the new method's parameters.
    focusLater(
      sectionRef.current,
      `[data-method="${methods.length}"] [aria-label="New parameter name"]`,
    );
  };

  return (
    <section className="class-section methods" aria-label="Methods" ref={sectionRef}>
      {methods.map((method, index) => (
        <MethodEditor
          key={index}
          index={index}
          method={method}
          onChange={(m) => onChange(replaceAt(methods, index, m))}
          onDelete={() => onChange(removeAt(methods, index))}
        />
      ))}
      <div className="method draft">
        <div className="signature-line">
          <span className="decl-keyword">method</span>
          <DraftInput label="New method name" placeholder="newMethod" className="method-name" onCommit={addMethod} />
          <span className="punct">()</span>
        </div>
      </div>
    </section>
  );
}

interface MethodEditorProps {
  index: number;
  method: Method;
  onChange: (method: Method) => void;
  onDelete: () => void;
}

function MethodEditor({ index, method, onChange, onDelete }: MethodEditorProps) {
  const rowRef = useRef<HTMLElement>(null);
  const setParameters = (parameters: Parameter[]) => onChange({ ...method, parameters });
  const isPrivate = method.visibility === "private";

  const addParameter = (name: string) => {
    setParameters([...method.parameters, { name, type: "String" }]);
    // Continue with the new parameter's type.
    focusLater(
      rowRef.current,
      `[data-parameter="${method.parameters.length}"] [aria-label="Parameter type"]`,
    );
  };

  return (
    <article className="method" aria-label={`Method ${method.name}`} data-method={index} ref={rowRef}>
      <div className="signature-line">
        <button
          type="button"
          className={`decl-keyword visibility ${isPrivate ? "private" : "public"}`}
          aria-label={isPrivate ? "Make method public" : "Make method private"}
          aria-pressed={isPrivate}
          title={
            isPrivate
              ? "Private: only this component's methods can call it. Click to make public."
              : "Public: other components can call it. Click to make private."
          }
          onClick={() => onChange({ ...method, visibility: isPrivate ? "public" : "private" })}
        >
          {isPrivate && <span className="modifier">private </span>}method
        </button>
        <input
          aria-label="Method name"
          className="code-input method-name"
          value={method.name}
          style={{ width: `${Math.max(method.name.length, 1) + 0.3}ch` }}
          spellCheck={false}
          onChange={(e) => onChange({ ...method, name: e.target.value })}
        />
        <span className="punct">(</span>
        {method.parameters.map((parameter, i) => (
          <span className="parameter" key={i} data-parameter={i}>
            {i > 0 && <span className="punct comma">,</span>}
            <input
              aria-label="Parameter name"
              className="code-input var-name"
              value={parameter.name}
              style={{ width: `${Math.max(parameter.name.length, 1) + 0.3}ch` }}
              spellCheck={false}
              title="Clear the name to remove this parameter"
              onChange={(e) =>
                setParameters(replaceAt(method.parameters, i, { ...parameter, name: e.target.value }))
              }
              onBlur={() => {
                if (!parameter.name.trim()) setParameters(removeAt(method.parameters, i));
              }}
            />
            <span className="punct colon">:</span>
            <SuggestInput
              label="Parameter type"
              className="type"
              minSize={1}
              value={parameter.type}
              options={PARAMETER_OPTIONS}
              onChange={(type) =>
                setParameters(replaceAt(method.parameters, i, { ...parameter, type: type as ArchieType }))
              }
            />
          </span>
        ))}
        <span className="parameter param-draft">
          {method.parameters.length > 0 && <span className="punct comma">,</span>}
          <DraftInput
            label="New parameter name"
            placeholder="param"
            className="var-name"
            onCommit={addParameter}
          />
        </span>
        <span className="punct">)</span>
        <span className="punct arrow">→</span>
        <SuggestInput
          label="Return type"
          className="type"
          minSize={1}
          value={method.returns}
          options={RETURN_OPTIONS}
          onChange={(returns) => onChange({ ...method, returns: returns as ArchieType })}
        />
        <span className="spacer" />
        <button
          type="button"
          className="icon danger"
          aria-label="Delete method"
          title="Delete method"
          onClick={onDelete}
        >
          ✕
        </button>
      </div>
      <AutoTextarea
        aria-label="Method description"
        className="spec"
        value={method.description}
        placeholder="Describe what this method does…"
        onChange={(e) => onChange({ ...method, description: e.target.value })}
      />
    </article>
  );
}
