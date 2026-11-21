import { type CSSProperties, type ReactNode, useRef, useState } from "react";

export type SheetSnap = "peek" | "half" | "full";

const SNAP_FRACTION: Record<SheetSnap, number> = {
  peek: 0.24,
  half: 0.44,
  full: 0.78,
};

interface SheetProps {
  snap: SheetSnap;
  onSnapChange: (snap: SheetSnap) => void;
  label: string;
  kind: "work" | "layers";
  notice?: ReactNode;
  children: ReactNode;
}

const order: SheetSnap[] = ["peek", "half", "full"];

/**
 * Floating panel: a left sidebar on wide screens, a draggable bottom sheet on phones
 * (the grabber is hidden on desktop by CSS).
 */
export function Sheet({
  snap,
  onSnapChange,
  label,
  kind,
  notice,
  children,
}: SheetProps) {
  const [dragHeight, setDragHeight] = useState<number | null>(null);
  const drag = useRef<{
    startY: number;
    startHeight: number;
    moved: boolean;
  } | null>(null);

  const heightFor = (s: SheetSnap) => window.innerHeight * SNAP_FRACTION[s];

  const nearest = (height: number): SheetSnap =>
    order.reduce((best, s) =>
      Math.abs(heightFor(s) - height) < Math.abs(heightFor(best) - height)
        ? s
        : best,
    );

  return (
    <aside
      className="sheet"
      aria-label={label}
      data-kind={kind}
      data-snap={snap}
      data-dragging={dragHeight !== null}
      style={
        {
          "--sheet-height":
            dragHeight === null
              ? `${SNAP_FRACTION[snap] * 100}dvh`
              : `${dragHeight}px`,
        } as CSSProperties
      }
    >
      <button
        type="button"
        className="sheet-grabber"
        aria-label={snap === "full" ? "Zwiń panel" : "Rozwiń panel"}
        onClick={() => {
          if (drag.current?.moved) return;
          const next =
            order[(order.indexOf(snap) + 1) % order.length] ?? "half";
          onSnapChange(next);
        }}
        onPointerDown={(event) => {
          event.currentTarget.setPointerCapture(event.pointerId);
          drag.current = {
            startY: event.clientY,
            startHeight: heightFor(snap),
            moved: false,
          };
        }}
        onPointerMove={(event) => {
          const state = drag.current;
          if (!state) return;
          const dy = event.clientY - state.startY;
          if (Math.abs(dy) > 4) state.moved = true;
          if (!state.moved) return;
          const min = window.innerHeight * 0.18;
          const max = heightFor("full");
          setDragHeight(Math.min(max, Math.max(min, state.startHeight - dy)));
        }}
        onPointerUp={() => {
          if (dragHeight !== null) onSnapChange(nearest(dragHeight));
          setDragHeight(null);
          setTimeout(() => {
            drag.current = null;
          }, 0);
        }}
        onPointerCancel={() => {
          setDragHeight(null);
          drag.current = null;
        }}
      >
        <span className="grabber-bar" />
      </button>
      {notice}
      <div className="sheet-content">{children}</div>
    </aside>
  );
}
