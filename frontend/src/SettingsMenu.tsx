import { useEffect, useId, useRef, useState } from "react";

import type { Providers } from "./api/types";

interface SettingsMenuProps {
  providers: Providers | null;
  provider: string | null;
  reasoningEffort: string | null;
  disabled: boolean;
  onProvider: (name: string) => void;
  onReasoningEffort: (effort: string | null) => void;
  /** Ignore cached implementations in the next builds. */
  regenerate?: boolean;
  onRegenerate?: (value: boolean) => void;
  /** Composition names; which one Build and Test use. */
  compositions?: string[];
  buildComposition?: string;
  testComposition?: string;
  onBuildComposition?: (name: string) => void;
  onTestComposition?: (name: string) => void;
}

/** ⚙ button with a popover for build settings (provider, reasoning). */
export function SettingsMenu({
  providers,
  provider,
  reasoningEffort,
  disabled,
  onProvider,
  onReasoningEffort,
  regenerate = false,
  onRegenerate,
  compositions = [],
  buildComposition = "default",
  testComposition = "default",
  onBuildComposition,
  onTestComposition,
}: SettingsMenuProps) {
  const [open, setOpen] = useState(false);
  const rootRef = useRef<HTMLDivElement>(null);
  const panelId = useId();
  const active = providers?.providers.find((p) => p.name === provider) ?? null;
  const effortLabel = reasoningEffort ?? `default (${active?.reasoning_effort ?? "model default"})`;
  const summary = active
    ? `${active.label}${active.model ? ` (${active.model})` : ""}` +
      (active.reasoning_efforts.length > 0 ? `, reasoning: ${effortLabel}` : "")
    : "No provider";

  useEffect(() => {
    if (!open) return;
    const close = (e: MouseEvent) => {
      if (!rootRef.current?.contains(e.target as Node)) setOpen(false);
    };
    const escape = (e: KeyboardEvent) => {
      if (e.key === "Escape") setOpen(false);
    };
    document.addEventListener("mousedown", close);
    document.addEventListener("keydown", escape);
    return () => {
      document.removeEventListener("mousedown", close);
      document.removeEventListener("keydown", escape);
    };
  }, [open]);

  return (
    <div className="settings" ref={rootRef}>
      <button
        type="button"
        className="icon settings-button"
        aria-label="Settings"
        aria-expanded={open}
        aria-controls={panelId}
        title={`Settings: ${summary}`}
        onClick={() => setOpen((o) => !o)}
      >
        <svg width="20" height="20" viewBox="0 0 24 24" aria-hidden="true" fill="none"
          stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
          <circle cx="12" cy="12" r="3" />
          <path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 1 1-4 0v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06A1.65 1.65 0 0 0 4.68 15a1.65 1.65 0 0 0-1.51-1H3a2 2 0 1 1 0-4h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06A1.65 1.65 0 0 0 9 4.68a1.65 1.65 0 0 0 1-1.51V3a2 2 0 1 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06A1.65 1.65 0 0 0 19.4 9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 1 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z" />
        </svg>
      </button>
      {open && (
        <div className="settings-panel" id={panelId} role="dialog" aria-label="Settings">
          <h3>Build</h3>
          <label className="field">
            <span>Provider</span>
            {providers && providers.providers.length > 1 ? (
              <select
                aria-label="Implementation provider"
                value={provider ?? ""}
                disabled={disabled}
                onChange={(e) => onProvider(e.target.value)}
              >
                {providers.providers.map((p) => (
                  <option key={p.name} value={p.name}>
                    {p.label}
                    {p.model ? ` (${p.model})` : ""}
                  </option>
                ))}
              </select>
            ) : (
              <span className="settings-value">{summary}</span>
            )}
          </label>
          {active && active.reasoning_efforts.length > 0 && (
            <label className="field">
              <span>Reasoning</span>
              <select
                aria-label="Reasoning effort"
                value={reasoningEffort ?? ""}
                disabled={disabled}
                onChange={(e) => onReasoningEffort(e.target.value || null)}
              >
                <option value="">default ({active.reasoning_effort ?? "model default"})</option>
                {active.reasoning_efforts.map((effort) => (
                  <option key={effort} value={effort}>
                    {effort}
                  </option>
                ))}
              </select>
            </label>
          )}
          {compositions.length > 1 && onBuildComposition && onTestComposition && (
            <>
              <label className="field">
                <span>Build with</span>
                <select
                  aria-label="Build composition"
                  value={buildComposition}
                  disabled={disabled}
                  onChange={(e) => onBuildComposition(e.target.value)}
                >
                  {compositions.map((c) => (
                    <option key={c}>{c}</option>
                  ))}
                </select>
              </label>
              <label className="field">
                <span>Test with</span>
                <select
                  aria-label="Test composition"
                  value={testComposition}
                  disabled={disabled}
                  onChange={(e) => onTestComposition(e.target.value)}
                >
                  {compositions.map((c) => (
                    <option key={c}>{c}</option>
                  ))}
                </select>
              </label>
            </>
          )}
          {onRegenerate && (
            <label className="checkbox-field">
              <input
                type="checkbox"
                aria-label="Regenerate all methods"
                checked={regenerate}
                disabled={disabled}
                onChange={(e) => onRegenerate(e.target.checked)}
              />
              <span>
                Regenerate all methods
                <span className="muted"> (ignore the cache)</span>
              </span>
            </label>
          )}
        </div>
      )}
    </div>
  );
}
