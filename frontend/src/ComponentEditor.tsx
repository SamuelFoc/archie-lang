import type { ArchieType, Component, GraphComponent, Method, Parameter } from "./api/types";
import { Dependencies, UsedBy } from "./Dependencies";
import { ARCHIE_TYPES, PARAMETER_TYPES } from "./api/types";

function uniqueName(prefix: string, taken: string[]): string {
  let n = 1;
  while (taken.includes(`${prefix}${n}`)) n++;
  return `${prefix}${n}`;
}

function replaceAt<T>(items: T[], index: number, item: T): T[] {
  return items.map((existing, i) => (i === index ? item : existing));
}

function removeAt<T>(items: T[], index: number): T[] {
  return items.filter((_, i) => i !== index);
}

interface ComponentEditorProps {
  component: Component;
  components: Component[];
  isRoot: boolean;
  graphComponent: GraphComponent | null;
  graphStale: boolean;
  onChange: (component: Component) => void;
  onDelete: () => void;
  onNavigate: (componentId: string) => void;
}

export function ComponentEditor({
  component,
  components,
  isRoot,
  graphComponent,
  graphStale,
  onChange,
  onDelete,
  onNavigate,
}: ComponentEditorProps) {
  const setMethods = (methods: Method[]) => onChange({ ...component, methods });

  const addMethod = () =>
    setMethods([
      ...component.methods,
      {
        name: uniqueName(
          "method_",
          component.methods.map((m) => m.name),
        ),
        description: "",
        parameters: [],
        returns: "Void",
      },
    ]);

  return (
    <div className="component-editor">
      <section className="card">
        <div className="section-header">
          <h2>Component</h2>
          <button
            type="button"
            className="danger"
            onClick={onDelete}
            disabled={isRoot}
            title={isRoot ? "The root component cannot be deleted" : undefined}
          >
            Delete component
          </button>
        </div>
        <label className="field">
          <span>Name</span>
          <input
            aria-label="Component name"
            value={component.name}
            onChange={(e) => onChange({ ...component, name: e.target.value })}
          />
        </label>
        <div className="field">
          <span>ID</span>
          <code title="Stable ID; does not change when the component is renamed">
            {component.id}
          </code>
        </div>
        <label className="field">
          <span>Responsibility</span>
          <textarea
            aria-label="Component responsibility"
            rows={3}
            value={component.description}
            placeholder="What is this component responsible for?"
            onChange={(e) => onChange({ ...component, description: e.target.value })}
          />
        </label>
      </section>

      <Dependencies
        component={component}
        components={components}
        onChange={(dependencies) => onChange({ ...component, dependencies })}
        onNavigate={onNavigate}
      />

      <UsedBy
        graphComponent={graphComponent}
        components={components}
        stale={graphStale}
        onNavigate={onNavigate}
      />

      <section>
        <div className="section-header">
          <h2>Methods</h2>
          <button type="button" onClick={addMethod}>
            + Add method
          </button>
        </div>
        {component.methods.length === 0 && (
          <p className="muted">No methods yet.</p>
        )}
        {component.methods.map((method, index) => (
          <MethodEditor
            key={index}
            method={method}
            onChange={(m) => setMethods(replaceAt(component.methods, index, m))}
            onDelete={() => setMethods(removeAt(component.methods, index))}
          />
        ))}
      </section>
    </div>
  );
}

interface MethodEditorProps {
  method: Method;
  onChange: (method: Method) => void;
  onDelete: () => void;
}

function MethodEditor({ method, onChange, onDelete }: MethodEditorProps) {
  const setParameters = (parameters: Parameter[]) =>
    onChange({ ...method, parameters });

  const addParameter = () =>
    setParameters([
      ...method.parameters,
      {
        name: uniqueName(
          "param_",
          method.parameters.map((p) => p.name),
        ),
        type: "String",
      },
    ]);

  const signature = `${method.name}(${method.parameters
    .map((p) => `${p.name}: ${p.type}`)
    .join(", ")}) → ${method.returns}`;

  return (
    <article className="card method" aria-label={`Method ${method.name}`}>
      <div className="section-header">
        <code className="signature">{signature}</code>
        <button type="button" className="danger" onClick={onDelete}>
          Delete method
        </button>
      </div>
      <div className="row">
        <label className="field grow">
          <span>Method name</span>
          <input
            aria-label="Method name"
            value={method.name}
            onChange={(e) => onChange({ ...method, name: e.target.value })}
          />
        </label>
        <label className="field">
          <span>Returns</span>
          <select
            aria-label="Return type"
            value={method.returns}
            onChange={(e) =>
              onChange({ ...method, returns: e.target.value as ArchieType })
            }
          >
            {ARCHIE_TYPES.map((t) => (
              <option key={t}>{t}</option>
            ))}
          </select>
        </label>
      </div>

      <div className="field">
        <span>Parameters</span>
        {method.parameters.map((parameter, index) => (
          <div className="row" key={index}>
            <input
              aria-label="Parameter name"
              className="grow"
              value={parameter.name}
              onChange={(e) =>
                setParameters(
                  replaceAt(method.parameters, index, {
                    ...parameter,
                    name: e.target.value,
                  }),
                )
              }
            />
            <select
              aria-label="Parameter type"
              value={parameter.type}
              onChange={(e) =>
                setParameters(
                  replaceAt(method.parameters, index, {
                    ...parameter,
                    type: e.target.value as ArchieType,
                  }),
                )
              }
            >
              {PARAMETER_TYPES.map((t) => (
                <option key={t}>{t}</option>
              ))}
            </select>
            <button
              type="button"
              className="danger"
              aria-label={`Delete parameter ${parameter.name}`}
              onClick={() => setParameters(removeAt(method.parameters, index))}
            >
              ✕
            </button>
          </div>
        ))}
        <div>
          <button type="button" onClick={addParameter}>
            + Add parameter
          </button>
        </div>
      </div>

      <label className="field">
        <span>Behavior</span>
        <textarea
          aria-label="Method description"
          rows={3}
          value={method.description}
          placeholder="Describe what this method does, in natural language."
          onChange={(e) => onChange({ ...method, description: e.target.value })}
        />
      </label>
    </article>
  );
}
