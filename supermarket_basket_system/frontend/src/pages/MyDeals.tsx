import { api } from "../api/client";
import type { BasketLine } from "../api/types";
import { useUser } from "../auth";
import ErrorNotice from "../components/ErrorNotice";
import { useApi } from "../hooks/useApi";
import { itemIcon } from "../itemIcons";
import "../styles/account.css";

const fmtDate = (iso: string) => new Date(iso).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" });

/** A customer's own page: deals ranked for them, their favourite items and recent baskets. */
export default function MyDeals() {
  const user = useUser();
  const deals = useApi(() => api.myDeals(6));
  const profile = useApi(api.myProfile);
  const baskets = useApi(() => api.myBaskets(60));

  return (
    <div className="stack">
      <header>
        <h1 className="page-title">Your deals</h1>
        <p className="muted">
          Member {user.member_id}. Picked from what you usually buy, so the money off is on things you're likely to want.
        </p>
      </header>

      <section aria-labelledby="deals-title">
        <h2 id="deals-title" className="panel-title">
          For you
        </h2>
        {deals.status === "loading" && <p className="muted">Finding deals…</p>}
        {deals.status === "error" && <ErrorNotice what="your deals" error={deals.error} />}
        {deals.status === "ready" &&
          (deals.data.length === 0 ? (
            <p className="panel muted">No deals match your shopping right now. New deals appear here when the store publishes them.</p>
          ) : (
            <div className="cards">
              {deals.data.map((d) => (
                <article key={d.deal_id} className="panel deal-card">
                  <span className="deal-pct">{d.discount_pct}% off</span>
                  <h3 className="deal-title">
                    <span aria-hidden="true">{itemIcon(d.target_item)} </span>
                    {d.title}
                  </h3>
                  <p className="muted">{d.reason}</p>
                </article>
              ))}
            </div>
          ))}
      </section>

      <div className="overview-grid">
        <section className="panel">
          <h2 className="panel-title">What you buy most</h2>
          {profile.status === "error" && <ErrorNotice what="your profile" error={profile.error} />}
          {profile.status === "ready" &&
            (profile.data.baskets === 0 ? (
              <p className="muted">No shopping recorded yet.</p>
            ) : (
              <>
                <p className="muted">
                  {profile.data.baskets} {profile.data.baskets === 1 ? "basket" : "baskets"} so far.
                </p>
                <ul className="plain-list">
                  {profile.data.favourites.map((f) => (
                    <li key={f.item_name}>
                      <span aria-hidden="true">{itemIcon(f.item_name)} </span>
                      {f.item_name}{" "}
                      <span className="muted">
                        · in {f.baskets_containing} {f.baskets_containing === 1 ? "basket" : "baskets"}
                      </span>
                    </li>
                  ))}
                </ul>
              </>
            ))}
        </section>

        <section className="panel span-2">
          <h2 className="panel-title">Recent baskets</h2>
          {baskets.status === "error" && <ErrorNotice what="your baskets" error={baskets.error} />}
          {baskets.status === "ready" && <RecentBaskets lines={baskets.data} />}
        </section>
      </div>
    </div>
  );
}

function RecentBaskets({ lines }: { lines: BasketLine[] }) {
  if (lines.length === 0) return <p className="muted">No baskets yet.</p>;
  const byBasket = new Map<number, BasketLine[]>();
  for (const line of lines) byBasket.set(line.transaction_id, [...(byBasket.get(line.transaction_id) ?? []), line]);
  return (
    <ul className="plain-list">
      {[...byBasket.values()].slice(0, 8).map((basket) => (
        <li key={basket[0].transaction_id}>
          <strong>{fmtDate(basket[0].purchase_date)}</strong>{" "}
          <span className="muted">{basket.map((l) => l.item_name).join(", ")}</span>
        </li>
      ))}
    </ul>
  );
}
