import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { SettingsMenu } from "./SettingsMenu";
import type { Providers } from "./api/types";

const providers: Providers = {
  default: "openai",
  providers: [
    { name: "demo", label: "Demo", model: null, reasoning_efforts: [], reasoning_effort: null },
    { name: "openai", label: "OpenAI", model: "gpt-6-luna",
      reasoning_efforts: ["low", "medium", "high"], reasoning_effort: "medium" },
  ],
};

describe("SettingsMenu", () => {
  it("opens a panel with provider and reasoning and closes on Escape", async () => {
    const user = userEvent.setup();
    const onProvider = vi.fn();
    const onReasoning = vi.fn();
    render(
      <SettingsMenu providers={providers} provider="openai" reasoningEffort={null}
        disabled={false} onProvider={onProvider} onReasoningEffort={onReasoning} />,
    );
    const button = screen.getByRole("button", { name: "Settings" });
    expect(button).toHaveAttribute("title", "Settings: OpenAI (gpt-6-luna), reasoning: default (medium)");
    expect(screen.queryByRole("dialog")).toBeNull();

    await user.click(button);
    await user.selectOptions(screen.getByLabelText("Reasoning effort"), "high");
    expect(onReasoning).toHaveBeenCalledWith("high");
    await user.selectOptions(screen.getByLabelText("Implementation provider"), "demo");
    expect(onProvider).toHaveBeenCalledWith("demo");

    await user.keyboard("{Escape}");
    expect(screen.queryByRole("dialog")).toBeNull();
  });

  it("shows a single provider as text, without reasoning for Demo", async () => {
    render(
      <SettingsMenu providers={{ default: "demo", providers: [providers.providers[0]!] }}
        provider="demo" reasoningEffort={null} disabled={false}
        onProvider={() => {}} onReasoningEffort={() => {}} />,
    );
    await userEvent.click(screen.getByRole("button", { name: "Settings" }));
    expect(screen.getByRole("dialog")).toHaveTextContent("Demo");
    expect(screen.queryByLabelText("Reasoning effort")).toBeNull();
  });
});
