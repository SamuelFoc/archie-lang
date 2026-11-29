import { fireEvent, render, screen } from "@testing-library/react";
import { useState } from "react";
import { beforeEach, describe, expect, it } from "vitest";

import { MAX_WIDTH, MIN_WIDTH, SidebarResizer, useSidebarWidth } from "./SidebarResizer";

function Harness() {
  const [width, setWidth] = useSidebarWidth();
  const [, force] = useState(0);
  return (
    <>
      <output aria-label="width">{width}</output>
      <SidebarResizer width={width} onResize={(w) => { setWidth(w); force((n) => n + 1); }} />
    </>
  );
}

describe("SidebarResizer", () => {
  beforeEach(() => localStorage.clear());

  it("resizes by dragging and with arrow keys, within limits, and remembers", () => {
    render(<Harness />);
    const handle = screen.getByRole("separator", { name: "Resize sidebar" });
    const width = () => Number(screen.getByLabelText("width").textContent);
    expect(width()).toBe(240);

    fireEvent.pointerDown(handle, { clientX: 240 });
    fireEvent.pointerMove(window, { clientX: 340 });
    fireEvent.pointerUp(window);
    expect(width()).toBe(340);

    fireEvent.keyDown(handle, { key: "ArrowLeft" });
    expect(width()).toBe(320);
    expect(localStorage.getItem("archie.sidebarWidth")).toBe("320");

    fireEvent.pointerDown(handle, { clientX: 0 });
    fireEvent.pointerMove(window, { clientX: 5000 });
    fireEvent.pointerUp(window);
    expect(width()).toBe(MAX_WIDTH);
    fireEvent.pointerDown(handle, { clientX: 5000 });
    fireEvent.pointerMove(window, { clientX: 0 });
    fireEvent.pointerUp(window);
    expect(width()).toBe(MIN_WIDTH);

    fireEvent.doubleClick(handle);
    expect(width()).toBe(240);
  });
});
