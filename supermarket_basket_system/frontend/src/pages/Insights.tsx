import { useState } from "react";
import { api } from "../api/client";
import type { ItemPair } from "../api/types";
import BarList from "../components/charts/BarList";
import PairNetwork from "../components/charts/PairNetwork";
import { useApi } from "../hooks/useApi";
import { itemIcon } from "../itemIcons";
import { navigate } from "../router";
import { Loaded } from "./Overview";
import "../styles/charts.css";
import "../styles/insights.css";

const fmt = new Intl.NumberFormat("en-GB");
const pct2 = new Intl.NumberFormat("en-GB", { style: "percent", maximumFractionDigits: 2 });
const x2 = new Intl.NumberFormat("en-GB", { maximumFractionDigits: 2 });

type SortKey = "baskets" | "lift" | "excess";
const ranking = { baskets: "count", lift: "lift", excess: "excess" } as const;
const signed = new Intl.NumberFormat("en-GB", { maximumFractionDigits: 1, signDisplay: "always" });
const openItem = (item: string) => navigate("lab", { item });

export default function Insights() {
  const network = useApi(() => api.topPairs(30, 1, "excess"));
  const hubs = useApi(() => api.hubs(10));

  return (
    <div className="insights">
      <header className="insights-head">
        <h1 className="page-title">How items connect</h1>
        <p className="muted">
          Built from the co-occurrence graph: every item is a node, and two items are linked once for each basket they share.
        </p>
      </header>

      <div className="insights-top">
        <section className="panel">
          <h2 className="panel-title">The 30 strongest associations</h2>
          <p className="panel-note muted">
            Pairs bought together most above chance; thicker lines mean more extra baskets. The pairs with the most shared
            baskets are left out: they are mostly popular items that meet by chance. Point at an item to isolate it; select it to explore.
          </p>
          <Loaded state={network} what="the network">
            {(pairs) => <PairNetwork pairs={pairs} onSelect={openItem} />}
          </Loaded>
        </section>
        <section className="panel">
          <h2 className="panel-title">Hub items</h2>
          <p className="panel-note muted">Items linked to the most baskets of other items (weighted degree).</p>
          <Loaded state={hubs} what="hub items">
            {(rows) => (
              <BarList
                data={rows.map((h) => ({
                  key: h.item,
                  label: (
                    <>
                      <span aria-hidden="true">{itemIcon(h.item)}</span> {h.item}
                    </>
                  ),
                  value: h.weighted_degree,
                }))}
                onSelect={openItem}
              />
            )}
          </Loaded>
        </section>
      </div>

      <PairsTable />
      <div className="insights-split">
        <Clusters />
        <Itemsets />
      </div>
      <Benchmarks />
    </div>
  );
}

function PairsTable() {
  const [minBaskets, setMinBaskets] = useState(20);
  const [sort, setSort] = useState<SortKey>("excess");
  // Ask the API for the top 100 by the chosen ranking, so sorting is not limited to the 100 most common pairs.
  const pairs = useApi(() => api.topPairs(100, minBaskets, ranking[sort]), [minBaskets, sort]);

  const sorted = (rows: ItemPair[]) => [...rows].sort((a, b) => b[sort] - a[sort]).slice(0, 25);
  const header = (key: SortKey, label: string) => (
    <th scope="col" className="num" aria-sort={sort === key ? "descending" : "none"}>
      <button type="button" className="sort" onClick={() => setSort(key)}>
        {label}
        {sort === key && <span aria-hidden="true"> ▾</span>}
      </button>
    </th>
  );

  return (
    <section className="panel">
      <div className="panel-head">
        <h2 className="panel-title">Pairs bought together</h2>
        <label className="inline-field">
          At least
          <input type="number" min={1} max={500} value={minBaskets} onChange={(e) => setMinBaskets(Math.max(1, Number(e.target.value) || 1))} />
          shared baskets
        </label>
      </div>
      <p className="panel-note muted">
        Support is the share of all baskets holding both items. Lift compares that with chance: above 1, the pair turns up together more
        than expected. Above chance is the number of extra shared baskets, so it favours pairs that are both common and genuinely linked.
      </p>
      <Loaded state={pairs} what="pairs">
        {(rows) =>
          rows.length ? (
            <div className="table-scroll table-tall">
              <table>
                <thead>
                  <tr>
                    <th scope="col">Pair</th>
                    {header("baskets", "Shared baskets")}
                    <th scope="col" className="num">Support</th>
                    {header("lift", "Lift")}
                    {header("excess", "Above chance")}
                  </tr>
                </thead>
                <tbody>
                  {sorted(rows).map((p) => (
                    <tr key={`${p.item_a}|${p.item_b}`}>
                      <td>
                        <a href={`#/lab?item=${encodeURIComponent(p.item_a)}`}>{p.item_a}</a> +{" "}
                        <a href={`#/lab?item=${encodeURIComponent(p.item_b)}`}>{p.item_b}</a>
                      </td>
                      <td className="num">{fmt.format(p.baskets)}</td>
                      <td className="num">{pct2.format(p.support)}</td>
                      <td className={`num ${p.lift > 1 ? "lift-up" : ""}`}>{x2.format(p.lift)}</td>
                      <td className={`num ${p.excess > 0 ? "lift-up" : ""}`}>{signed.format(p.excess)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <p className="muted">No pair shares {minBaskets} baskets. Lower the number to see more.</p>
          )
        }
      </Loaded>
    </section>
  );
}

function Clusters() {
  const [minWeight, setMinWeight] = useState(40);
  const clusters = useApi(() => api.clusters(minWeight), [minWeight]);

  return (
    <section className="panel">
      <h2 className="panel-title">Groups of items</h2>
      <label className="range-field">
        <span>
          Keep links with at least <strong className="num">{minWeight}</strong> shared baskets
        </span>
        <input type="range" min={5} max={150} step={5} value={minWeight} onChange={(e) => setMinWeight(Number(e.target.value))} />
      </label>
      <p className="panel-note muted">Items that stay connected once weaker links are dropped (found with a depth-first search).</p>
      <Loaded state={clusters} what="groups">
        {(rows) =>
          rows.length ? (
            <ul className="clusters">
              {rows
                .filter((c) => c.size > 1)
                .map((c) => (
                  <li key={c.cluster}>
                    <p className="cluster-size">{c.size} items</p>
                    <ul className="chips">
                      {c.items.slice(0, 24).map((item) => (
                        <li key={item}>
                          <button type="button" className="chip" onClick={() => openItem(item)}>
                            <span aria-hidden="true">{itemIcon(item)}</span> {item}
                          </button>
                        </li>
                      ))}
                      {c.items.length > 24 && <li className="muted">and {c.items.length - 24} more</li>}
                    </ul>
                  </li>
                ))}
            </ul>
          ) : (
            <p className="muted">No links are that strong. Move the slider left.</p>
          )
        }
      </Loaded>
    </section>
  );
}

function Itemsets() {
  const [size, setSize] = useState(3);
  const sets = useApi(() => api.itemsets(3, size, 12), [size]);

  return (
    <section className="panel">
      <div className="panel-head">
        <h2 className="panel-title">Frequent itemsets</h2>
        <div className="segmented" role="group" aria-label="Largest set size">
          {[2, 3, 4].map((n) => (
            <button key={n} type="button" aria-pressed={n === size} onClick={() => setSize(n)}>
              Up to {n}
            </button>
          ))}
        </div>
      </div>
      <p className="panel-note muted">Sets of items found together in at least 3 baskets (Apriori).</p>
      <Loaded state={sets} what="itemsets">
        {(rows) => (
          <ol className="itemsets">
            {[...rows]
              .sort((a, b) => b.size - a.size || b.baskets - a.baskets)
              .map((s) => (
                <li key={s.itemset}>
                  <span className="itemset-icons" aria-hidden="true">
                    {s.itemset.split(" + ").map(itemIcon).join("")}
                  </span>
                  <span>{s.itemset}</span>
                  <span className="num muted">{fmt.format(s.baskets)}</span>
                </li>
              ))}
          </ol>
        )}
      </Loaded>
    </section>
  );
}

function Benchmarks() {
  const [run, setRun] = useState(0);
  const bench = useApi(() => (run ? api.benchmarks(3) : Promise.resolve(null)), [run]);

  return (
    <section className="panel">
      <div className="panel-head">
        <h2 className="panel-title">How fast each algorithm runs</h2>
        <button type="button" className="btn btn-small btn-ghost" onClick={() => setRun((r) => r + 1)}>
          {run ? "Run again" : "Run timings"}
        </button>
      </div>
      <p className="panel-note muted">Times are the fastest of 3 runs on this machine, so quote them with the data size shown.</p>
      {run === 0 ? (
        <p className="muted">Run the timings to measure each operation on the loaded data.</p>
      ) : (
        <Loaded state={bench} what="timings">
          {(b) =>
            b && (
              <>
                <p className="bench-meta">
                  {fmt.format(b.baskets)} baskets, {fmt.format(b.items)} items, {fmt.format(b.pairs)} pairs.{" "}
                  {b.graph_matches_sql
                    ? `Graph and SQL agree on all ${fmt.format(b.pairs_compared)} pair counts.`
                    : "Graph and SQL pair counts differ."}
                </p>
                <div className="table-scroll">
                  <table>
                    <thead>
                      <tr>
                        <th scope="col">Operation</th>
                        <th scope="col">Complexity</th>
                        <th scope="col" className="num">Best time</th>
                      </tr>
                    </thead>
                    <tbody>
                      {b.operations.map((o) => (
                        <tr key={o.operation}>
                          <td>{o.operation}</td>
                          <td className="muted">{o.complexity}</td>
                          <td className="num">{formatSeconds(o.best_seconds)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </>
            )
          }
        </Loaded>
      )}
    </section>
  );
}

function formatSeconds(s: number) {
  if (s < 1e-3) return `${x2.format(s * 1e6)} µs`;
  if (s < 1) return `${x2.format(s * 1e3)} ms`;
  return `${x2.format(s)} s`;
}
