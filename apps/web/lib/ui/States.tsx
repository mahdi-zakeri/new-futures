import type { ReactNode } from "react";

export function SectionHeader({ title, note }: { title: string; note?: string }) {
  return (
    <div className="page-head" style={{ marginBottom: 8 }}>
      <h2 style={{ margin: 0, fontSize: 13, letterSpacing: "0.08em", textTransform: "uppercase", color: "var(--muted)" }}>
        {title}
      </h2>
      {note ? <p className="page-kicker">{note}</p> : null}
    </div>
  );
}

export function EmptyState({ children }: { children: ReactNode }) {
  return <p className="page-kicker">{children}</p>;
}

export function ErrorState({ children }: { children: ReactNode }) {
  return <p className="err">{children}</p>;
}

export function LoadingSkeleton({ rows = 3 }: { rows?: number }) {
  return (
    <div aria-busy="true" aria-label="Loading">
      {Array.from({ length: rows }).map((_, i) => (
        <div className="skel" key={i} />
      ))}
    </div>
  );
}
