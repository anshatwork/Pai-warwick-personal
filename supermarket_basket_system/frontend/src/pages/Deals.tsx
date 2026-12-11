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
      <HowDealsWork manager={manager} />
    </div>
  );
}

/** The algorithm in plain words, and how a manager should read the numbers (basket_system/deals.py). */
function HowDealsWork({ manager }: { manager: boolean }) {
  return (
    <details className="panel" open={manager}>
      <summary className="panel-title">How deals are chosen{manager ? " and how to use them" : ""}</summary>
      <h3>Where the deals come from</h3>
      <ul>
        <li>
          <strong>Bundles</strong> come from pairs of items bought together more often than chance (lift above 1.1, in at
          least 10 shared baskets), found with the item co-occurrence graph. Both directions are tried: "buy A, get B off"
          and "buy B, get A off".
        </li>
        <li>
          <strong>Slow movers</strong> are the quarter of items in the fewest baskets, each paired with the popular item
          it has the strongest link to.
        </li>
        <li>
          <strong>Win-back</strong> deals take the favourite item of members whose last basket is more than six months
          before the latest date in the data.
        </li>
      </ul>
      <h3>How big the discount is</h3>
      <p>
        discount = 25% × (1 − share of A baskets that already have B) × (lift, capped at 2) ÷ 2, rounded to 5% and kept
        between 5% and 25%. If most A buyers already take B, a deal just gives money away, so the discount is small. If the
        link is strong but few act on it yet, a nudge is likely to work, so the discount is larger.
      </p>
      <h3>How each shopper's deals are ranked</h3>
      <p>
        Share of their baskets with the trigger item, plus half the share with the discounted item (a saving on something
        they buy), plus 0.3 if the graph recommends the discounted item from their favourites (a new sale for the store).
        Lapsed members see win-back offers first. Shoppers with no history see the deals with the widest reach.
      </p>
      {manager && (
        <>
          <h3>Reading a suggestion</h3>
          <ul>
            <li>
              <strong>Reach</strong>: A baskets without B, the chances of an extra sale. Bigger is better for the store.
            </li>
            <li>
              <strong>Already buy both</strong>: high means shoppers save money (good for them) but the store gains little.
            </li>
            <li>
              <strong>Lift</strong>: how real the link is. Close to 1 is weak, so expect a small effect.
            </li>
            <li>
              <strong>Extra sales (est.)</strong>: reach × already-buy-both. A rough guide if the deal converts like
              current habits, not a forecast.
            </li>
          </ul>
          <h3>Using them for the store</h3>
          <ol>
            <li>Start with bundles that have high reach and low "already buy both": most room to grow.</li>
            <li>Use slow-mover deals to clear stock; keep the discount but check they still sell after it ends.</li>
            <li>Shelve the two items of a live bundle near each other (see Layout) so the deal is noticed.</li>
            <li>
              Run a few deals at a time and compare how often B is bought with A before and after. Pause the ones that
              don't change it.
            </li>
          </ol>
          <p className="muted">
            There are no prices or margins in the data, so the effect on takings isn't shown. Check margins before
            publishing.
          </p>
        </>
      )}
    </details>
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
