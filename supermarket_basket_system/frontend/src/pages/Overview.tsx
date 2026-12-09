import { api } from "../api/client";
import ErrorNotice from "../components/ErrorNotice";
import { useApi } from "../hooks/useApi";

const fmt = new Intl.NumberFormat("en-GB");
const fmt1 = new Intl.NumberFormat("en-GB", { maximumFractionDigits: 1 });

export default function Overview() {
  const summary = useApi(api.summary);

  if (summary.status === "error") return <ErrorNotice what="the summary" error={summary.error} />;
  const s = summary.status === "ready" ? summary.data : undefined;

  return (
    <section className="tally" aria-label="Headline numbers">
      <Figure value={s && fmt.format(s.baskets)} label="baskets" />
      <Figure value={s && fmt.format(s.unique_members)} label="members" />
      <Figure value={s && fmt.format(s.unique_items)} label="different items" />
      <Figure
        value={s && fmt1.format(s.avg_items_per_basket)}
        label={s ? `items in an average basket (median ${fmt1.format(s.median_items_per_basket)}, largest ${s.largest_basket})` : "items per basket"}
      />
    </section>
  );
}

function Figure({ value, label }: { value?: string; label: string }) {
  return (
    <div className="figure">
      {value === undefined ? <span className="skeleton figure-skeleton" /> : <span className="figure-value num">{value}</span>}
      <span className="figure-label">{label}</span>
    </div>
  );
}
