import { describe, expect, it } from "vitest";

import type { JobEvent } from "./api/types";
import { applyEvent, emptyConsole } from "./buildConsole";

const ev = (type: string, data: Record<string, unknown>, id = 0): JobEvent => ({ id, type, data });
const where = { component_id: "word-counter", component: "WordCounter", method: "count" };

describe("applyEvent", () => {
  it("tracks method generation, repairs and failures", () => {
    const events = [
      ev("build_started", { provider: "OpenAI", model: "m", reasoning_effort: "low" }),
      ev("generation_started", {
        methods: [where, { component_id: "application", component: "Application", method: "run" }],
      }),
      ev("method_started", where),
      ev("method_repair", { ...where, attempt: 1, problems: ["eval is not allowed."] }),
      ev("method_completed", { ...where, attempts: 2 }),
      ev("method_started", { component: "Application", method: "run" }),
      ev("method_failed", { component: "Application", method: "run", reason: "Provider error: quota" }),
      ev("build_finished", { success: false, build_id: null }),
    ];

    const state = events.reduce(applyEvent, emptyConsole);

    expect(state.provider).toBe("OpenAI");
    expect(state.model).toBe("m");
    expect(state.reasoningEffort).toBe("low");
    expect(state.finished).toBe(true);
    expect(state.methods).toEqual([
      { component: "WordCounter", method: "count", status: "completed", attempts: 2,
        repairs: [["eval is not allowed."]], reason: null },
      { component: "Application", method: "run", status: "failed", attempts: 1,
        repairs: [], reason: "Provider error: quota" },
    ]);
  });

  it("resets on a new build and ignores unknown events", () => {
    const started = applyEvent(
      { ...emptyConsole, messages: ["old"] },
      ev("build_started", { provider: "Demo", model: null }),
    );
    expect(started).toEqual({ ...emptyConsole, provider: "Demo" });
    expect(applyEvent(started, ev("something_new", {}))).toBe(started);
  });
});

describe("Layer 8 console", () => {
  it("marks cached methods and records totals", () => {
    const where = { component: "Greeter", method: "greet" };
    const state = [
      ev("build_started", { provider: "Demo", model: null }),
      ev("generation_started", { methods: [where] }),
      ev("method_cached", where),
      ev("generation_finished", { generated: 0, cached: 1, failed: 0, provider_calls: 0 }),
    ].reduce(applyEvent, emptyConsole);
    expect(state.methods[0]?.status).toBe("cached");
    expect(state.totals).toEqual({ generated: 0, cached: 1, failed: 0, providerCalls: 0 });
  });
});
