import { screen } from "@testing-library/react";
import type { UserEvent } from "@testing-library/user-event";

/** Pick a keyword in the card's "+ add…" line (e.g. "method"). */
export async function startAdding(user: UserEvent, keyword: string) {
  await user.type(await screen.findByRole("combobox", { name: "Add declaration" }), keyword);
  await user.keyboard("{Enter}");
}
