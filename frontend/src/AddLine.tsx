import { useState } from "react";

import { SuggestInput } from "./ComponentPicker";

export interface AddOption {
  keyword: string;
  hint: string;
}

interface AddLineProps {
  options: AddOption[];
  onPick: (keyword: string) => void;
}

/**
 * The single `+ add…` line at the end of a card: type a keyword (with
 * suggestions) to start a new declaration of that kind.
 */
export function AddLine({ options, onPick }: AddLineProps) {
  // Remount the input after each pick so it is empty again.
  const [round, setRound] = useState(0);
  return (
    <div className="decl add-line">
      <span className="add-plus" aria-hidden="true">
        +
      </span>
      <SuggestInput
        key={round}
        label="Add declaration"
        className="add-input"
        minSize={6}
        value=""
        placeholder={`add ${options.map((o) => o.keyword).join(", ")}…`}
        options={options.map((o) => ({ value: o.keyword, label: o.keyword, detail: o.hint }))}
        onChange={(keyword) => {
          setRound((r) => r + 1);
          onPick(keyword);
        }}
      />
    </div>
  );
}

/** Ends a draft when focus leaves its row without anything committed. */
export function draftBlur(onEnd: () => void) {
  return (e: React.FocusEvent<HTMLElement>) => {
    const next = e.relatedTarget as Node | null;
    if (next && e.currentTarget.contains(next)) return;
    // Let a commit (Enter or blur commit) run first.
    requestAnimationFrame(onEnd);
  };
}
