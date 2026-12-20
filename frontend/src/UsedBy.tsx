import type { Project } from "./api/types";
import { usedBy } from "./references";

/** Reverse references of an item, each opening the referring item. */
export function UsedBy({
  project,
  id,
  onNavigate,
}: {
  project: Project;
  id: string;
  onNavigate: (id: string) => void;
}) {
  const refs = usedBy(project, id);
  return (
    <section className="used-by" aria-label="Used by">
      <h4>Used by</h4>
      {refs.length === 0 ? (
        <p className="muted">Nothing refers to this yet.</p>
      ) : (
        <ul>
          {refs.map((r, i) => (
            <li key={`${r.id}-${i}`}>
              <button type="button" className="link" onClick={() => onNavigate(r.id)}>
                {r.label}
              </button>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
