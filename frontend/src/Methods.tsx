import { useRef, useState } from "react";

import type { Method, Named, Parameter, StateUse } from "./api/types";
import { draftBlur } from "./AddLine";
import { useFitHeight } from "./fitHeight";
import { Tests, newTest } from "./Tests";
import { SuggestInput } from "./ComponentPicker";
import type { SuggestOption } from "./ComponentPicker";
import { highlightType, typeOptions } from "./typeOptions";

export type MethodKind = "method" | "factory";

const KIND = {
  method: { title: "Method", placeholder: "newMethod" },
  factory: { title: "Factory", placeholder: "fromText" },
} as const;

function replaceAt<T>(items: T[], index: number, item: T): T[] {
  return items.map((existing, i) => (i === index ? item : existing));
}

function swap<T>(items: T[], a: number, b: number): T[] {
  const copy = [...items];
  [copy[a], copy[b]] = [copy[b] as T, copy[a] as T];
  return copy;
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
    const now = document.activeElement;
    // Focus is unchanged, or was lost because the entry it was in went away
    // (the add row closes after committing). Never steal it from elsewhere.
    const lost = now === null || now === document.body;
    if (now !== before && !lost) return;
    root?.querySelector<HTMLElement>(selector)?.focus();
  });
}

/** A textarea that grows with its content. */
export function AutoTextarea(props: React.TextareaHTMLAttributes<HTMLTextAreaElement>) {
  const ref = useRef<HTMLTextAreaElement>(null);
  useFitHeight(ref, props.value);
  return <textarea ref={ref} rows={1} {...props} />;
}

interface DraftInputProps {
  label: string;
  placeholder: string;
  className?: string;
  inputRef?: React.Ref<HTMLInputElement>;
  autoFocus?: boolean;
  onCommit: (text: string) => void;
}

/**
 * The trailing empty entry of a list. Typing a name and pressing Enter (or
 * leaving the field) turns it into a real entry; an empty draft is ignored.
 */
export function DraftInput({
  label,
  placeholder,
  className = "",
  inputRef,
  autoFocus = false,
  onCommit,
}: DraftInputProps) {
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
      autoFocus={autoFocus}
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
  /** The project's value types (dataclasses, enums), offered in type pickers. */
  dataclasses?: Named[];
  /** The project's declared errors, offered in `fails`. */
  errors?: Named[];
  kind?: MethodKind;
  /** Factories always return their dataclass: shown, not editable. */
  fixedReturn?: SuggestOption;
  /** Who may call private members, for the visibility tooltip. Interface
   * methods are always public. */
  owner?: "component" | "dataclass" | "interface";
  /** The component's state fields, which methods may declare in `uses`. */
  stateNames?: string[];
  /** Owner ID (component or dataclass), for tests and their results. */
  ownerId?: string;
  /** Show the empty row for a new method (opened from the card's add line). */
  adding?: boolean;
  onAddingEnd?: () => void;
  /** Name of the program's entry method if it is in this list. */
  entryName?: string | null;
  /** Make a method the program's entry point (components only). */
  onMakeEntry?: (methodName: string) => void;
}

export function Methods({
  methods,
  onChange,
  dataclasses = [],
  errors = [],
  kind = "method",
  fixedReturn,
  owner = "component",
  entryName = null,
  onMakeEntry,
  stateNames = [],
  adding = true,
  onAddingEnd = () => {},
  ownerId = "",
}: MethodsProps) {
  const sectionRef = useRef<HTMLElement>(null);
  const k = KIND[kind];
  const parameterOptions = typeOptions(dataclasses, { allowVoid: false });
  const returnOptions = typeOptions(dataclasses, { allowVoid: true });

  const addMethod = (name: string) => {
    onAddingEnd();
    onChange([
      ...methods,
      {
        name,
        description: "",
        parameters: [],
        returns: fixedReturn?.value ?? "Void",
        visibility: "public",
        uses: [],
        tests: [],
        fails: [],
      },
    ]);
    // Continue with the new method's parameters.
    focusLater(
      sectionRef.current,
      `[data-method="${methods.length}"] [aria-label="New parameter name"]`,
    );
  };

  if (methods.length === 0 && !adding) return null;
  return (
    <section className="class-section methods" aria-label={`${k.title}s`} ref={sectionRef}>
      {methods.map((method, index) => (
        <MethodEditor
          key={index}
          index={index}
          kind={kind}
          owner={owner}
          method={method}
          parameterOptions={parameterOptions}
          returnOptions={returnOptions}
          fixedReturn={fixedReturn}
          isEntry={entryName !== null && method.name === entryName}
          ownerId={ownerId}
          stateNames={stateNames}
          errors={errors}
          {...(onMakeEntry ? { onMakeEntry: () => onMakeEntry(method.name) } : {})}
          onChange={(m) => onChange(replaceAt(methods, index, m))}
          onDelete={() => {
            const tests = method.tests.length;
            if (
              tests > 0 &&
              !window.confirm(`Delete ${method.name} and its ${tests} test${tests === 1 ? "" : "s"}?`)
            ) {
              return;
            }
            onChange(removeAt(methods, index));
          }}
          {...(index > 0 ? { onMoveUp: () => onChange(swap(methods, index, index - 1)) } : {})}
          {...(index < methods.length - 1
            ? { onMoveDown: () => onChange(swap(methods, index, index + 1)) }
            : {})}
          onDuplicate={() => {
            const names = new Set(methods.map((m) => m.name));
            let name = `${method.name}Copy`;
            for (let n = 2; names.has(name); n++) name = `${method.name}Copy${n}`;
            onChange([...methods.slice(0, index + 1), { ...method, name }, ...methods.slice(index + 1)]);
            focusLater(sectionRef.current, `[data-method="${index + 1}"] [aria-label="${k.title} name"]`);
          }}
        />
      ))}
      {adding && (
      <div className="method draft" onBlur={draftBlur(onAddingEnd)}>
        <div className="signature-line">
          <span className="decl-keyword">{kind}</span>
          <DraftInput
            label={`New ${kind} name`}
            placeholder={k.placeholder}
            className="method-name"
            autoFocus
            onCommit={addMethod}
          />
          <span className="punct">()</span>
        </div>
      </div>
      )}
    </section>
  );
}

interface MethodEditorProps {
  index: number;
  kind: MethodKind;
  owner: "component" | "dataclass" | "interface";
  method: Method;
  parameterOptions: SuggestOption[];
  returnOptions: SuggestOption[];
  fixedReturn: SuggestOption | undefined;
  isEntry: boolean;
  ownerId: string;
  stateNames: string[];
  errors: Named[];
  onMakeEntry?: () => void;
  onChange: (method: Method) => void;
  onDelete: () => void;
  onMoveUp?: () => void;
  onMoveDown?: () => void;
  onDuplicate: () => void;
}

function MethodEditor({
  index,
  kind,
  owner,
  method,
  parameterOptions,
  returnOptions,
  fixedReturn,
  isEntry,
  ownerId,
  stateNames,
  errors,
  onMakeEntry,
  onChange,
  onDelete,
  onMoveUp,
  onMoveDown,
  onDuplicate,
}: MethodEditorProps) {
  const title = KIND[kind].title;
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
    <article className="method" aria-label={`${title} ${method.name}`} data-method={index} ref={rowRef}>
      <div className="signature-line">
        {isEntry && (
          <span className="decl-keyword entry" title="The program's entry point: Run calls this method.">
            entry
          </span>
        )}
        {owner === "interface" ? (
          <span className="decl-keyword" title="Interface methods are always public">
            method
          </span>
        ) : (
        <button
          type="button"
          className={`decl-keyword visibility ${isPrivate ? "private" : "public"}`}
          aria-label={isPrivate ? `Make ${kind} public` : `Make ${kind} private`}
          aria-pressed={isPrivate}
          // The entry point must stay public.
          disabled={isEntry}
          title={
            isEntry
              ? "The entry point is always public."
              : isPrivate
                ? `Private: only this ${owner}'s own code can call it. Click to make public.`
                : "Public: other code can call it. Click to make private."
          }
          onClick={() => onChange({ ...method, visibility: isPrivate ? "public" : "private" })}
        >
          {isPrivate && <span className="modifier">private </span>}
          {kind}
        </button>
        )}
        <input
          aria-label={`${title} name`}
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
              highlight={highlightType}
              minSize={1}
              value={parameter.type}
              options={parameterOptions}
              onChange={(type) => setParameters(replaceAt(method.parameters, i, { ...parameter, type }))}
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
        {fixedReturn ? (
          <span className="type fixed-type" title={`A factory returns ${fixedReturn.label}`}>
            {fixedReturn.label}
          </span>
        ) : (
          <SuggestInput
            label="Return type"
            className="type"
            highlight={highlightType}
            minSize={1}
            value={method.returns}
            options={returnOptions}
            onChange={(returns) => onChange({ ...method, returns })}
          />
        )}
        {(stateNames.length > 0 || method.uses.length > 0) && (
          <Uses
            uses={method.uses}
            stateNames={stateNames}
            onChange={(uses) => onChange({ ...method, uses })}
          />
        )}
        {(errors.length > 0 || method.fails.length > 0) && (
          <Fails
            fails={method.fails}
            errors={errors}
            onChange={(fails) => onChange({ ...method, fails })}
          />
        )}
        <span className="spacer" />
        {owner !== "interface" && (
          <button
            type="button"
            className="icon add-test"
            aria-label={`Add test to ${method.name}`}
            title="Add a test (an example this method must satisfy)"
            onClick={() => {
              onChange({ ...method, tests: [...method.tests, newTest(method)] });
              focusLater(
                rowRef.current,
                `[data-test="${method.tests.length}"] [aria-label="Test name"]`,
              );
            }}
          >
            ✓+
          </button>
        )}
        {onMakeEntry && !isEntry && (
          <button
            type="button"
            className="icon make-entry"
            aria-label={`Make ${method.name} the entry point`}
            title={isPrivate ? "A private method cannot be the entry point" : "Make this the entry point"}
            disabled={isPrivate}
            onClick={onMakeEntry}
          >
            ▶
          </button>
        )}
        <span className="method-tools">
          <button
            type="button"
            className="icon"
            aria-label={`Move ${method.name} up`}
            title="Move up"
            disabled={!onMoveUp}
            onClick={onMoveUp}
          >
            ↑
          </button>
          <button
            type="button"
            className="icon"
            aria-label={`Move ${method.name} down`}
            title="Move down"
            disabled={!onMoveDown}
            onClick={onMoveDown}
          >
            ↓
          </button>
          <button
            type="button"
            className="icon"
            aria-label={`Duplicate ${method.name}`}
            title={`Duplicate ${kind}`}
            onClick={onDuplicate}
          >
            ⧉
          </button>
        </span>
        <button
          type="button"
          className="icon danger"
          aria-label={`Delete ${kind}`}
          title={`Delete ${kind}`}
          onClick={onDelete}
        >
          ✕
        </button>
      </div>
      <AutoTextarea
        aria-label={`${title} description`}
        className="spec"
        value={method.description}
        placeholder={`Describe what this ${kind} does…`}
        onChange={(e) => onChange({ ...method, description: e.target.value })}
      />
      {owner !== "interface" && (
        <Tests
          ownerId={ownerId}
          method={method}
          receiver={owner === "dataclass" && kind === "method"}
          onChange={(tests) => onChange({ ...method, tests })}
        />
      )}
    </article>
  );
}

interface UsesProps {
  uses: StateUse[];
  stateNames: string[];
  onChange: (uses: StateUse[]) => void;
}

/** `uses carts, *items`: read or (with *) replace declared state. */
function Uses({ uses, stateNames, onChange }: UsesProps) {
  const unused = stateNames.filter((n) => !uses.some((u) => u.name === n));
  return (
    <span className="uses" aria-label="State used">
      <span className="decl-keyword uses-keyword">uses</span>
      {uses.map((use, i) => (
        <span key={use.name} className="use">
          {i > 0 && <span className="punct comma">,</span>}
          <button
            type="button"
            className={`use-name${stateNames.includes(use.name) ? "" : " missing"}`}
            aria-label={`${use.writes ? "Replaces" : "Reads"} ${use.name}`}
            aria-pressed={use.writes}
            title={
              use.writes
                ? `Replaces ${use.name}. Click to make it read-only.`
                : `Reads ${use.name}. Click to allow replacing it (*).`
            }
            onClick={() =>
              onChange(uses.map((u, j) => (j === i ? { ...u, writes: !u.writes } : u)))
            }
          >
            {use.writes && <span className="star">*</span>}
            {use.name}
          </button>
          <button
            type="button"
            className="icon danger mini"
            aria-label={`Stop using ${use.name}`}
            title="Remove"
            onClick={() => onChange(uses.filter((_, j) => j !== i))}
          >
            ✕
          </button>
        </span>
      ))}
      {unused.length > 0 && (
        <span className="use-draft">
          {uses.length > 0 && <span className="punct comma">,</span>}
          <SuggestInput
            label="Use state"
            className="var-name"
            minSize={1}
            value=""
            placeholder="state"
            options={unused.map((n) => ({ value: n, label: n }))}
            onChange={(name) => onChange([...uses, { name, writes: false }])}
          />
        </span>
      )}
    </span>
  );
}

interface FailsProps {
  fails: string[];
  errors: Named[];
  onChange: (fails: string[]) => void;
}

/** `fails E1, E2`: the declared errors a method may fail with. */
function Fails({ fails, errors, onChange }: FailsProps) {
  const names = new Map(errors.map((e) => [e.id, e.name]));
  const unused = errors.filter((e) => !fails.includes(e.id));
  return (
    <span className="uses fails" aria-label="Declared errors">
      <span className="decl-keyword uses-keyword fails-keyword">fails</span>
      {fails.map((id, i) => (
        <span key={id} className="use">
          {i > 0 && <span className="punct comma">,</span>}
          <span className={`use-name error-name${names.has(id) ? "" : " missing"}`}>
            {names.get(id) ?? id}
          </span>
          <button
            type="button"
            className="icon danger mini"
            aria-label={`Stop failing with ${names.get(id) ?? id}`}
            title="Remove"
            onClick={() => onChange(fails.filter((_, j) => j !== i))}
          >
            ✕
          </button>
        </span>
      ))}
      {unused.length > 0 && (
        <span className="use-draft">
          {fails.length > 0 && <span className="punct comma">,</span>}
          <SuggestInput
            label="Add error"
            className="var-name"
            minSize={1}
            value=""
            placeholder="error"
            options={unused.map((e) => ({ value: e.id, label: e.name }))}
            onChange={(id) => onChange([...fails, id])}
          />
        </span>
      )}
    </span>
  );
}
