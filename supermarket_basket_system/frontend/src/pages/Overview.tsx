import { api } from "../api/client";
import KpiCard from "../components/KpiCard";
import { useApi } from "../hooks/useApi";

const fmt = new Intl.NumberFormat("en-GB");
const fmt1 = new Intl.NumberFormat("en-GB", { maximumFractionDigits: 1 });

export default function Overview() {
  const summary = useApi(api.summary);

  if (summary.status === "error") {
    return (
      <div className="card notice" role="alert">
        <strong>Couldn't load the summary.</strong> {summary.error.message} Check that the API is running on
        port 8000, then reload.
      </div>
    );
  }

  const s = summary.status === "ready" ? summary.data : undefined;

  return (
    <section className="kpi-grid" aria-label="Headline numbers">
      <KpiCard label="Baskets" value={s && fmt.format(s.baskets)} />
      <KpiCard label="Members" value={s && fmt.format(s.unique_members)} />
      <KpiCard label="Distinct items" value={s && fmt.format(s.unique_items)} />
      <KpiCard
        label="Items per basket"
        value={s && fmt1.format(s.avg_items_per_basket)}
        hint={s && `median ${fmt1.format(s.median_items_per_basket)} · largest ${s.largest_basket}`}
      />
    </section>
  );
}
