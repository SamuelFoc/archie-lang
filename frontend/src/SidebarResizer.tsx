import { useEffect, useState } from "react";

const KEY = "archie.sidebarWidth";
export const MIN_WIDTH = 180;
export const MAX_WIDTH = 600;
const DEFAULT_WIDTH = 240;

const clamp = (w: number) => Math.min(MAX_WIDTH, Math.max(MIN_WIDTH, Math.round(w)));

/** Sidebar width, remembered in the browser. */
export function useSidebarWidth(): [number, (width: number) => void] {
  const [width, setWidth] = useState(() => {
    const stored = Number(localStorage.getItem(KEY));
    return stored ? clamp(stored) : DEFAULT_WIDTH;
  });
  useEffect(() => localStorage.setItem(KEY, String(width)), [width]);
  return [width, (w) => setWidth(clamp(w))];
}

interface SidebarResizerProps {
  width: number;
  onResize: (width: number) => void;
}

/** Drag handle on the sidebar's edge; arrow keys resize too. */
export function SidebarResizer({ width, onResize }: SidebarResizerProps) {
  const [dragging, setDragging] = useState(false);

  const start = (e: React.PointerEvent<HTMLDivElement>) => {
    e.preventDefault();
    const startX = e.clientX;
    const startWidth = width;
    setDragging(true);
    const move = (ev: PointerEvent) => onResize(startWidth + ev.clientX - startX);
    const end = () => {
      setDragging(false);
      window.removeEventListener("pointermove", move);
      window.removeEventListener("pointerup", end);
    };
    window.addEventListener("pointermove", move);
    window.addEventListener("pointerup", end);
  };

  return (
    <div
      className={`sidebar-resizer${dragging ? " dragging" : ""}`}
      role="separator"
      aria-orientation="vertical"
      aria-label="Resize sidebar"
      aria-valuenow={width}
      aria-valuemin={MIN_WIDTH}
      aria-valuemax={MAX_WIDTH}
      tabIndex={0}
      title="Drag to resize"
      onPointerDown={start}
      onDoubleClick={() => onResize(DEFAULT_WIDTH)}
      onKeyDown={(e) => {
        if (e.key === "ArrowLeft") onResize(width - 20);
        if (e.key === "ArrowRight") onResize(width + 20);
      }}
    />
  );
}
