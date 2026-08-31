export function InsightCard({
  title,
  evidence,
  action,
  strength,
  sampleSize,
}: {
  title?: string;
  evidence?: string;
  action?: string;
  strength?: string;
  sampleSize?: number;
}) {
  return (
    <div className="insight-card">
      <b>{title}</b>{" "}
      {strength ? <span className="chip">{strength}</span> : null}{" "}
      {sampleSize != null ? <span className="chip">n={sampleSize}</span> : null}
      {evidence ? <p className="page-kicker" style={{ marginTop: 4 }}>{evidence}</p> : null}
      {action ? <p style={{ margin: "4px 0 0", fontSize: 13 }}>{action}</p> : null}
    </div>
  );
}
