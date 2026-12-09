import { useState } from "react";
import { api } from "../api/client";
import type { Period } from "../api/types";
import BarList from "../components/charts/BarList";
import ColumnChart from "../components/charts/ColumnChart";
import DataTable from "../components/charts/DataTable";
import LineChart from "../components/charts/LineChart";
import ErrorNotice from "../components/ErrorNotice";
import { useApi, type ApiState } from "../hooks/useApi";
import { itemIcon } from "../itemIcons";
import { navigate } from "../router";
import "../styles/charts.css";

const fmt = new Intl.NumberFormat("en-GB");
const fmt1 = new Intl.NumberFormat("en-GB", { maximumFractionDigits: 1 });
const pct = new Intl.NumberFormat("en-GB", { style: "percent", maximumFractionDigits: 0 });

function periodLabel(period: Period) {
  return (label: string) => {
    if (period === "year") return label;
    const d = new Date(period === "month" ? `${label}-01` : label);
    return Number.isNaN(d.getTime())
      ? label
      : d.toLocaleDateString("en-GB", period === "month" ? { month: "short", year: "2-digit" } : { day: "numeric", month: "short" });
  };
}

export default function Overview() {
  const summary = useApi(api.summary);
  const [period, setPeriod] = useState<Period>("month");
  const activity = useApi(() => api.activity(period), [period]);
  const sizes = useApi(api.basketSizes);
  const items = useApi(() => api.items(12));
  const repeat = useApi(() => api.repeatRate(8, 20));
  const members = useApi(() => api.topMembers(8));

  if (summary.status === "error") return <ErrorNotice what="the summary" error={summary.error} />;
  const s = summary.status === "ready" ? summary.data : undefined;

  return (
    <div className="overview">
      <section className="tally" aria-label="Headline numbers">
        <Figure value={s && fmt.format(s.baskets)} label="baskets" />
        <Figure value={s && fmt.format(s.unique_members)} label="members" />
        <Figure value={s && fmt.format(s.unique_items)} label="different items" />
        <Figure
          value={s && fmt1.format(s.avg_items_per_basket)}
          label={s ? `items in an average basket (median ${fmt1.format(s.median_items_per_basket)}, largest ${s.largest_basket})` : "items per basket"}
        />
      </section>

      <div className="overview-grid">
        <section className="panel span-2">
          <div className="panel-head">
            <h2 className="panel-title">Baskets over time</h2>
            <div className="segmented" role="group" aria-label="Group by">
              {(["day", "month", "year"] as Period[]).map((p) => (
                <button key={p} type="button" aria-pressed={p === period} onClick={() => setPeriod(p)}>
                  {p[0].toUpperCase() + p.slice(1)}
                </button>
              ))}
            </div>
          </div>
          <Loaded state={activity} what="activity">
            {(rows) => (
              <>
                <LineChart
                  data={rows.map((r) => ({ label: r.period, value: r.baskets }))}
                  valueName="baskets"
                  formatLabel={periodLabel(period)}
                />
                <DataTable caption="Baskets per period" columns={[period, "Baskets"]} rows={rows.map((r) => [r.period, r.baskets])} />
              </>
            )}
          </Loaded>
        </section>

        <section className="panel">
          <h2 className="panel-title">Basket sizes</h2>
          <p className="panel-note muted">How many different items each basket holds.</p>
          <Loaded state={sizes} what="basket sizes">
            {(rows) => (
              <>
                <ColumnChart
                  data={rows.map((r) => ({ label: String(r.basket_size), value: r.baskets }))}
                  valueName="baskets"
                  height={220}
                  formatLabel={(l) => l}
                />
                <DataTable caption="Baskets by size" columns={["Items", "Baskets"]} rows={rows.map((r) => [r.basket_size, r.baskets])} />
              </>
            )}
          </Loaded>
        </section>

        <section className="panel span-2">
          <h2 className="panel-title">Most bought items</h2>
          <p className="panel-note muted">Share of all baskets that contain the item. Select one to explore it.</p>
          <Loaded state={items} what="items">
            {(rows) => (
              <BarList
                data={rows.map((r) => ({
                  key: r.item_name,
                  label: (
                    <>
                      <span aria-hidden="true">{itemIcon(r.item_name)}</span> {r.item_name}
                    </>
                  ),
                  value: r.baskets_containing,
                  display: s ? pct.format(r.baskets_containing / s.baskets) : fmt.format(r.baskets_containing),
                  note: `${fmt.format(r.baskets_containing)} baskets, ${fmt.format(r.units)} units`,
                }))}
                onSelect={(item) => navigate("lab", { item })}
              />
            )}
          </Loaded>
        </section>

        <section className="panel">
          <h2 className="panel-title">Bought again</h2>
          <p className="panel-note muted">Members who bought the item more than once, among items with 20+ buyers.</p>
          <Loaded state={repeat} what="repeat rates">
            {(rows) => (
              <BarList
                max={1}
                data={rows.map((r) => ({
                  key: r.item_name,
                  label: r.item_name,
                  value: r.repeat_rate,
                  display: pct.format(r.repeat_rate),
                  note: `${fmt.format(r.repeat_buyers)} of ${fmt.format(r.buyers)} buyers`,
                }))}
                onSelect={(item) => navigate("lab", { item })}
              />
            )}
          </Loaded>
        </section>

        <section className="panel span-3">
          <h2 className="panel-title">Most active members</h2>
          <Loaded state={members} what="members">
            {(rows) => (
              <div className="table-scroll">
                <table>
                  <thead>
                    <tr>
                      <th scope="col">Member</th>
                      <th scope="col" className="num">Baskets</th>
                      <th scope="col" className="num">Items bought</th>
                      <th scope="col" className="num">Items per basket</th>
                    </tr>
                  </thead>
                  <tbody>
                    {rows.map((m) => (
                      <tr key={m.member_id}>
                        <td>
                          <a href={`#/data?member=${m.member_id}`}>{m.member_id}</a>
                        </td>
                        <td className="num">{fmt.format(m.baskets)}</td>
                        <td className="num">{fmt.format(m.items_purchased)}</td>
                        <td className="num">{fmt1.format(m.items_purchased / m.baskets)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </Loaded>
        </section>
      </div>
    </div>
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

/** Renders a skeleton, an error, or the children with the loaded data. */
export function Loaded<T>({ state, what, children }: { state: ApiState<T>; what: string; children: (data: T) => React.ReactNode }) {
  if (state.status === "loading") return <span className="skeleton" style={{ height: 180 }} aria-label={`Loading ${what}`} />;
  if (state.status === "error") return <ErrorNotice what={what} error={state.error} />;
  return <>{children(state.data)}</>;
}
