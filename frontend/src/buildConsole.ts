import type { JobEvent } from "./api/types";

export type MethodStatus = "pending" | "generating" | "completed" | "cached" | "failed";

export interface MethodProgress {
  component: string;
  method: string;
  status: MethodStatus;
  attempts: number;
  repairs: string[][];
  reason: string | null;
}

export interface ConsoleState {
  provider: string | null;
  model: string | null;
  reasoningEffort: string | null;
  methods: MethodProgress[];
  messages: string[];
  finished: boolean;
  /** Totals reported when generation ends (Layer 8). */
  totals: { generated: number; cached: number; failed: number; providerCalls: number } | null;
}

export const emptyConsole: ConsoleState = {
  provider: null,
  model: null,
  reasoningEffort: null,
  methods: [],
  messages: [],
  finished: false,
  totals: null,
};

const str = (value: unknown): string => (typeof value === "string" ? value : "");

function isStringArray(value: unknown): value is string[] {
  return Array.isArray(value) && value.every((v) => typeof v === "string");
}

/** Fold one build event into the console state. */
export function applyEvent(state: ConsoleState, event: JobEvent): ConsoleState {
  const d = event.data;
  const update = (fn: (m: MethodProgress) => MethodProgress): ConsoleState => ({
    ...state,
    methods: state.methods.map((m) =>
      m.component === str(d.component) && m.method === str(d.method) ? fn(m) : m,
    ),
  });

  switch (event.type) {
    case "build_started":
      return {
        ...emptyConsole,
        provider: str(d.provider),
        model: str(d.model) || null,
        reasoningEffort: str(d.reasoning_effort) || null,
      };
    case "validation_failed":
      return { ...state, messages: [...state.messages, "Validation failed; nothing generated."] };
    case "generation_started": {
      const methods = Array.isArray(d.methods) ? (d.methods as Record<string, unknown>[]) : [];
      return {
        ...state,
        methods: methods.map((m) => ({
          component: str(m.component),
          method: str(m.method),
          status: "pending",
          attempts: 0,
          repairs: [],
          reason: null,
        })),
      };
    }
    case "method_started":
      return update((m) => ({ ...m, status: "generating", attempts: 1 }));
    case "method_repair":
      return update((m) => ({
        ...m,
        attempts: m.attempts + 1,
        repairs: [...m.repairs, isStringArray(d.problems) ? d.problems : []],
      }));
    case "method_completed":
      return update((m) => ({ ...m, status: "completed" }));
    case "method_cached":
      return update((m) => ({ ...m, status: "cached" }));
    case "generation_finished": {
      const n = (v: unknown) => (typeof v === "number" ? v : 0);
      return {
        ...state,
        totals: {
          generated: n(d.generated),
          cached: n(d.cached),
          failed: n(d.failed),
          providerCalls: n(d.provider_calls),
        },
      };
    }
    case "method_failed":
      return update((m) => ({ ...m, status: "failed", reason: str(d.reason) }));
    case "build_error":
      return { ...state, messages: [...state.messages, str(d.message)], finished: true };
    case "build_finished":
      return { ...state, finished: true };
    default:
      return state;
  }
}
