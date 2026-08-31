"use client";

export function AlertRow({
  severity,
  title,
  explanation,
  value,
  threshold,
  sampleSize,
  action,
}: {
  severity?: string;
  title?: string;
  explanation?: string;
  value?: unknown;
  threshold?: unknown;
  sampleSize?: number;
  action?: string;
}) {
  const sev = (severity || "INFO").toUpperCase();
  const tone = sev === "CRITICAL" || sev === "HIGH" ? "down" : sev === "WARNING" ? "warn" : "";
  return (
    <div className={`alert-row${tone === "down" ? " is-high" : tone === "warn" ? " is-warn" : ""}`}>
      <div>
        <span className={`chip ${tone}`}>{sev}</span>
      </div>
      <div>
        <b>{title}</b>
        {explanation ? <p className="page-kicker" style={{ marginTop: 4 }}>{explanation}</p> : null}
        <p className="page-kicker" style={{ marginTop: 4 }}>
          {value != null ? `Current: ${String(value)}` : null}
          {threshold != null ? ` · Threshold: ${String(threshold)}` : null}
          {sampleSize != null ? ` · n=${sampleSize}` : null}
        </p>
        {action ? <p style={{ margin: "4px 0 0", fontSize: 13 }}>{action}</p> : null}
      </div>
    </div>
  );
}
