"use client";

type Props = {
  label: string;
  value: string;
  hint?: string;
  context?: string;
  tone?: "up" | "down" | "warn" | "";
  primary?: boolean;
  title?: string;
};

export function MetricCard({ label, value, hint, context, tone = "", primary, title }: Props) {
  return (
    <div className={`kpi${primary ? " kpi-primary" : ""}`} title={title || ""}>
      <span>{label}</span>
      <strong className={tone}>{value}</strong>
      {hint ? <em className={tone}>{hint}</em> : null}
      {context ? <em>{context}</em> : null}
    </div>
  );
}
