import { useState } from "react";
import { api } from "../api/client";
import type { LayoutLink } from "../api/types";
import ErrorNotice from "../components/ErrorNotice";
import { useApi } from "../hooks/useApi";
import { itemIcon } from "../itemIcons";
import { href } from "../router";
import "../styles/account.css";
import "../styles/data.css";

const pct = (x: number) => `${Math.round(x * 100)}%`;
const fmt = new Intl.NumberFormat("en-GB");

/** Manager page: where to put items so the shelves follow how people actually shop.
 *  Every number comes from GET /api/insights/layout (basket_system/placement.py). */
export default function Layout() {
  const [minCo, setMinCo] = useState(20);
  const [minLift, setMinLift] = useState(1.1);
  const [zoneSize, setZoneSize] = useState(6);
  const report = useApi(
    () => api.layout({ min_co_baskets: minCo, min_lift: minLift, max_zone_size: zoneSize, k: 15 }),
    [minCo, minLift, zoneSize],
  );

  const select = (label: string, value: number, set: (n: number) => void, options: number[], hint: string) => (
    <label className="field">
      <span>{label}</span>
      <select value={value} onChange={(e) => set(Number(e.target.value))} aria-describedby={`${label}-hint`}>
        {options.map((o) => (
          <option key={o} value={o}>
            {o}
          </option>
        ))}
      </select>
      <small id={`${label}-hint`} className="muted">
        {hint}
      </small>
    </label>
  );

  return (
    <div className="stack">
      <header>
        <h1 className="page-title">Layout insights</h1>
        <p className="muted">
          Which items to shelve together, worked out from what shoppers put in the same basket. Use it to plan moves, then
          check the effect before changing the whole store.
        </p>
      </header>

      <section className="panel">
        <form className="inline-form" onSubmit={(e) => e.preventDefault()} aria-label="Layout settings">
          {select("Shared baskets at least", minCo, setMinCo, [10, 20, 30, 50], "Fewer than this is too little evidence.")}
          {select("Lift at least", minLift, setMinLift, [1.0, 1.1, 1.2, 1.3, 1.5], "1 means no link; higher is stronger.")}
          {select("Items per zone at most", zoneSize, setZoneSize, [3, 4, 6, 8, 10], "About one bay or aisle end.")}
        </form>
      </section>

      {report.status === "loading" && <p className="muted">Working out zones…</p>}
      {report.status === "error" && <ErrorNotice what="layout insights" error={report.error} />}
      {report.status === "ready" && (
        <>
          <p className="muted">
            {fmt.format(report.data.candidate_links)} strong pairs among {fmt.format(report.data.items)} items, grouped into{" "}
            {report.data.zones.length} zones covering {report.data.items_in_zones} items. Based on{" "}
            {fmt.format(report.data.baskets)} baskets.
          </p>

          <section className="panel" aria-labelledby="anchors-title">
            <h2 id="anchors-title" className="panel-title">
              Anchor items
            </h2>
            <p className="panel-note muted">
              People come in for these anyway, so where they sit decides which aisles shoppers walk past. Putting anchors far
              apart sends shoppers past more shelves; putting them together makes a quick shop quicker. The basket data
              can't tell you which works better here: trial one change and compare.
            </p>
            <ul className="plain-list">
              {report.data.anchors.map((a) => (
                <li key={a.item}>
                  <span aria-hidden="true">{itemIcon(a.item)} </span>
                  <strong>{a.item}</strong> <span className="muted">· in {pct(a.share)} of baskets</span>
                </li>
              ))}
            </ul>
          </section>

          <section aria-labelledby="zones-title">
            <h2 id="zones-title" className="panel-title">
              Suggested zones
            </h2>
            <p className="muted">
              Items in a zone are bought together more often than chance. Shelving them near each other saves shoppers a
              search and reminds them of the item they'd forget.
            </p>
            {report.data.zones.length === 0 ? (
              <p className="panel">No zones at these settings. Lower the shared baskets or the lift.</p>
            ) : (
              <div className="cards">
                {report.data.zones.map((z) => (
                  <article key={z.zone} className="panel deal-card">
                    <h3 className="deal-title">Zone {z.zone}</h3>
                    <p className="muted">
                      {z.items.length} items · average lift {z.mean_lift.toFixed(2)} · in at least {fmt.format(z.reach_at_least)}{" "}
                      baskets
                    </p>
                    <ul className="plain-list">
                      {z.items.map((i) => (
                        <li key={i}>
                          <span aria-hidden="true">{itemIcon(i)} </span>
                          <a href={href("lab", { item: i })}>{i}</a>
                        </li>
                      ))}
                    </ul>
                    <details>
                      <summary>Why these belong together</summary>
                      <ul className="plain-list">
                        {z.links.map((l) => (
                          <li key={`${l.item_a}|${l.item_b}`} className="muted">
                            {explain(l)}
                          </li>
                        ))}
                      </ul>
                    </details>
                  </article>
                ))}
              </div>
            )}
          </section>

          <section className="panel" aria-labelledby="pairs-title">
            <h2 id="pairs-title" className="panel-title">
              Strongest pairs
            </h2>
            <p className="panel-note muted">
              Ranked by lift, not by how often they're bought: a popular item like whole milk is in so many baskets that it
              shows up with everything. Each pair is also a candidate for a bundle deal on the{" "}
              <a href={href("deals")}>Deals</a> page.
            </p>
            <div className="table-scroll">
              <table>
                <thead>
                  <tr>
                    <th scope="col">Pair</th>
                    <th scope="col" className="num">Shared baskets</th>
                    <th scope="col" className="num">Lift</th>
                    <th scope="col" className="num">A buyers who take B</th>
                    <th scope="col" className="num">B buyers who take A</th>
                  </tr>
                </thead>
                <tbody>
                  {report.data.pairs.map((l) => (
                    <tr key={`${l.item_a}|${l.item_b}`}>
                      <td>
                        {l.item_a} + {l.item_b}
                      </td>
                      <td className="num">{fmt.format(l.co_baskets)}</td>
                      <td className="num">{l.lift.toFixed(2)}</td>
                      <td className="num">{pct(l.confidence_a_to_b)}</td>
                      <td className="num">{pct(l.confidence_b_to_a)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>

          <Method />
        </>
      )}
    </div>
  );
}

function explain(l: LayoutLink): string {
  return `${l.item_a} + ${l.item_b}: ${l.co_baskets} baskets, ${l.lift.toFixed(2)}× more often than chance; ${pct(
    l.confidence_a_to_b,
  )} of ${l.item_a} baskets also have ${l.item_b}.`;
}

function Method() {
  return (
    <details className="panel">
      <summary className="panel-title">How this is worked out</summary>
      <ol>
        <li>
          <strong>Market basket analysis.</strong> Every basket adds 1 to the link between each pair of items in it (the
          co-occurrence graph). Store layout is one of the uses of association rules named by Agrawal and Srikant (1994).
        </li>
        <li>
          <strong>Lift, not count.</strong> Lift = (share of A baskets that also hold B) ÷ (share of all baskets that hold
          B). Above 1, the pair is bought together more often than chance. Pairs need enough shared baskets to count.
        </li>
        <li>
          <strong>Zones.</strong> Pairs are taken strongest first and their items joined into one zone, unless that would
          make the zone too big (Kruskal's algorithm with a size cap, tracking zones with a union-find structure).
        </li>
        <li>
          <strong>What it can't tell you.</strong> These are associations in past baskets, not proof that moving a shelf
          changes what people buy. There are no prices, so the effect on takings isn't shown. Move one zone, then compare
          how often the pair is bought together before and after.
        </li>
      </ol>
    </details>
  );
}
