type Props = {
  label: string;
  value?: string;
  hint?: string;
};

/** A headline number. Renders a skeleton while `value` is undefined. */
export default function KpiCard({ label, value, hint }: Props) {
  return (
    <div className="card kpi">
      <span className="kpi-label">{label}</span>
      {value === undefined ? (
        <span className="skeleton kpi-skeleton" aria-label="Loading" />
      ) : (
        <span className="kpi-value">{value}</span>
      )}
      {hint && <span className="kpi-hint">{hint}</span>}
    </div>
  );
}
