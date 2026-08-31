"use client";

/** Semantic bar chart — colors from CSS variables only. */

export type BarItem = {
  label: string;
  value: number | null | undefined;
  note?: string;
  id?: string;
};

type Props = {
  items: BarItem[];
  format?: (v: number) => string;
  /** "signed" colors up/down; "magnitude" uses accent */
  mode?: "signed" | "magnitude" | "ratio";
  thresholds?: number[];
  title?: string;
  id?: string;
  onSelect?: (item: BarItem) => void;
};

function fmtDefault(v: number) {
  if (Math.abs(v) >= 100) return v.toFixed(0);
  if (Math.abs(v) >= 10) return v.toFixed(2);
  return v.toFixed(3);
}

export function AnalyticBars({ items, format = fmtDefault, mode = "magnitude", thresholds, title, id, onSelect }: Props) {
  const nums = items.map((i) => (i.value == null || !Number.isFinite(i.value) ? 0 : Math.abs(i.value)));
  const max = Math.max(...nums, ...(thresholds || []), 1e-9);

  return (
    <section className="card" id={id}>
      {title ? <h2>{title}</h2> : null}
      {items.length === 0 ? <p className="page-kicker">No series for this view.</p> : null}
      <div className="abars">
        {items.map((it) => {
          const v = it.value;
          const missing = v == null || !Number.isFinite(v);
          const abs = missing ? 0 : Math.abs(v);
          const pct = Math.min(100, (abs / max) * 100);
          let tone = "";
          if (mode === "signed" && !missing) tone = v >= 0 ? "up" : "down";
          if (mode === "ratio" && !missing) {
            if (v >= 2.5) tone = "down";
            else if (v >= 1.75) tone = "warn";
          }
          const row = (
            <>
              <span className="abar-label" title={it.label}>
                {it.label}
              </span>
              <div className="abar-track">
                {(thresholds || []).map((t) => (
                  <i
                    key={t}
                    title={`${t}`}
                    className="abar-threshold"
                    style={{ left: `${Math.min(100, (t / max) * 100)}%` }}
                  />
                ))}
                <i className={`abar-fill ${tone}`} style={{ width: `${pct}%` }} />
              </div>
              <span className={`abar-val num ${tone}`}>
                {missing ? "—" : format(v as number)}
                {it.note ? <span className="page-kicker"> {it.note}</span> : null}
              </span>
            </>
          );
          if (onSelect) {
            return (
              <button type="button" className="abar abar-btn" key={it.id || it.label} onClick={() => onSelect(it)}>
                {row}
              </button>
            );
          }
          return (
            <div className="abar" key={it.id || it.label}>
              {row}
            </div>
          );
        })}
      </div>
    </section>
  );
}

export function FreshnessBadge({ freshness, lastUpdate }: { freshness?: string; lastUpdate?: number | null }) {
  const label = freshness || "NO_DATA";
  const tone =
    label === "LIVE" ? "up" : label === "DELAYED" ? "warn" : label === "STALE" ? "down" : "";
  const when =
    lastUpdate != null
      ? new Date(lastUpdate).toISOString().replace("T", " ").replace(/\.\d+Z$/, " UTC")
      : "—";
  return (
    <span className={`chip ${tone}`} title={`Last update: ${when}`}>
      {label} · {when}
    </span>
  );
}
