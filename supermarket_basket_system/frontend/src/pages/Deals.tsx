import { useState } from "react";
import { api } from "../api/client";
import type { Deal, DealKind, DealStatus, DealSuggestion } from "../api/types";
import { useUser } from "../auth";
import ErrorNotice from "../components/ErrorNotice";
import { useApi } from "../hooks/useApi";
import { itemIcon } from "../itemIcons";
import "../styles/account.css";

const KINDS: { id: DealKind; label: string; note: string }[] = [
  { id: "bundle", label: "Bundles", note: "Buy A, get B off. Ranked by extra sales of B we'd expect if the deal converts like current habits." },
  { id: "slow_mover", label: "Slow movers", note: "Rarely bought items, paired with the popular item they sell best next to." },
  { id: "winback", label: "Win-back", note: "Money off the favourite item of members who haven't shopped for six months." },
];
const STATUS: DealStatus[] = ["active", "paused", "ended"];
const pct = (x: number) => `${(x * 100).toFixed(1)}%`;

/** Staff see the live deals (to mention at the till). Managers also get suggestions and can publish, pause or end deals. */
export default function Deals() {
  const user = useUser();
  const manager = user.role === "manager";
  const [status, setStatus] = useState<DealStatus>("active");
  const [reload, setReload] = useState(0);
  const deals = useApi(() => api.deals(status), [status, reload]);
  const refresh = () => setReload((r) => r + 1);

  return (
    <div className="stack">
      <header>
        <h1 className="page-title">Deals</h1>
        <p className="muted">
          Discounts are percentages: the data has no prices, so value is estimated in baskets, not money.
        </p>
      </header>

      <section className="panel">
        <div className="panel-head">
          <h2 className="panel-title">Published deals</h2>
          {manager && (
            <div className="segmented" role="group" aria-label="Deal status">
              {STATUS.map((s) => (
                <button key={s} type="button" aria-pressed={s === status} onClick={() => setStatus(s)}>
                  {s}
                </button>
              ))}
            </div>
          )}
        </div>
        {deals.status === "error" && <ErrorNotice what="deals" error={deals.error} />}
        {deals.status === "ready" &&
          (deals.data.length === 0 ? (
            <p className="muted">No {status} deals.{manager && status === "active" ? " Publish one from the suggestions below." : ""}</p>
          ) : (
            <DealTable deals={deals.data} manager={manager} onChange={refresh} />
          ))}
      </section>

      {manager && <Suggestions onPublished={refresh} />}
    </div>
  );
}

function DealTable({ deals, manager, onChange }: { deals: Deal[]; manager: boolean; onChange: () => void }) {
  const [error, setError] = useState<Error | null>(null);
  const set = (id: number, status: DealStatus) => {
    setError(null);
    api.updateDeal(id, { status }).then(onChange, (e: Error) => setError(e));
  };
  return (
    <div className="table-scroll">
      {error && <ErrorNotice what="that change" error={error} />}
      <table>
        <thead>
          <tr>
            <th scope="col">Deal</th>
            <th scope="col">Type</th>
            <th scope="col" className="num">Off</th>
            <th scope="col" className="num">Reach (baskets)</th>
            {manager && <th scope="col">Change</th>}
          </tr>
        </thead>
        <tbody>
          {deals.map((d) => (
            <tr key={d.deal_id}>
              <td>
                <span aria-hidden="true">{itemIcon(d.target_item)} </span>
                {d.title}
              </td>
              <td>{d.kind.replace("_", " ")}</td>
              <td className="num">{d.discount_pct}%</td>
              <td className="num">{d.est_reach.toLocaleString("en-GB")}</td>
              {manager && (
                <td>
                  <div className="row-actions">
                    {d.status !== "active" && (
                      <button type="button" className="btn btn-ghost btn-small" onClick={() => set(d.deal_id, "active")}>
                        Resume
                      </button>
                    )}
                    {d.status === "active" && (
                      <button type="button" className="btn btn-ghost btn-small" onClick={() => set(d.deal_id, "paused")}>
                        Pause
                      </button>
                    )}
                    {d.status !== "ended" && (
                      <button type="button" className="btn btn-ghost btn-small" onClick={() => set(d.deal_id, "ended")}>
                        End
                      </button>
                    )}
                  </div>
                </td>
              )}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function Suggestions({ onPublished }: { onPublished: () => void }) {
  const [kind, setKind] = useState<DealKind>("bundle");
  const [published, setPublished] = useState<Set<string>>(new Set());
  const [error, setError] = useState<Error | null>(null);
  const suggestions = useApi(() => api.dealSuggestions(kind, 9), [kind]);
  const key = (d: DealSuggestion) => `${d.kind}|${d.trigger_item}|${d.target_item}`;

  const publish = (d: DealSuggestion) => {
    setError(null);
    api.publishDeal(d).then(
      () => {
        setPublished((p) => new Set(p).add(key(d)));
        onPublished();
      },
      (e: Error) => setError(e),
    );
  };

  return (
    <section className="panel" aria-labelledby="suggest-title">
      <div className="panel-head">
        <h2 id="suggest-title" className="panel-title">
          Suggested deals
        </h2>
        <div className="segmented" role="group" aria-label="Deal type">
          {KINDS.map((k) => (
            <button key={k.id} type="button" aria-pressed={k.id === kind} onClick={() => setKind(k.id)}>
              {k.label}
            </button>
          ))}
        </div>
      </div>
      <p className="panel-note muted">{KINDS.find((k) => k.id === kind)?.note}</p>
      {error && <ErrorNotice what="that deal" error={error} />}
      {suggestions.status === "loading" && <p className="muted">Working out deals…</p>}
      {suggestions.status === "error" && <ErrorNotice what="suggestions" error={suggestions.error} />}
      {suggestions.status === "ready" &&
        (suggestions.data.length === 0 ? (
          <p className="muted">No suggestions of this type for the current data.</p>
        ) : (
          <div className="cards">
            {suggestions.data.map((d) => (
              <article key={key(d)} className="deal-card panel">
                <span className="deal-pct">{d.discount_pct}% off</span>
                <h3 className="deal-title">{d.title}</h3>
                <p className="muted">{d.why}</p>
                <dl className="deal-meta">
                  <div>
                    <dt className="muted">Reach</dt>
                    <dd className="num">{d.est_reach.toLocaleString("en-GB")}</dd>
                  </div>
                  {d.kind !== "winback" && (
                    <>
                      <div>
                        <dt className="muted">Already buy both</dt>
                        <dd className="num">{pct(d.confidence)}</dd>
                      </div>
                      <div>
                        <dt className="muted">Lift</dt>
                        <dd className="num">{d.lift.toFixed(2)}</dd>
                      </div>
                      <div>
                        <dt className="muted">Extra sales (est.)</dt>
                        <dd className="num">{d.est_extra_sales}</dd>
                      </div>
                    </>
                  )}
                </dl>
                <button
                  type="button"
                  className="btn btn-primary btn-small"
                  disabled={published.has(key(d))}
                  onClick={() => publish(d)}
                >
                  {published.has(key(d)) ? "Published" : "Publish deal"}
                </button>
              </article>
            ))}
          </div>
        ))}
    </section>
  );
}
