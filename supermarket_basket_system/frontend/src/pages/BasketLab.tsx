import { useState } from "react";
import { api } from "../api/client";
import Basket3D from "../components/Basket3D";
import BarList from "../components/charts/BarList";
import ItemSearch from "../components/ItemSearch";
import { useApi } from "../hooks/useApi";
import { itemIcon } from "../itemIcons";
import { navigate } from "../router";
import { Loaded } from "./Overview";
import "../styles/basket3d.css";
import "../styles/charts.css";
import "../styles/lab.css";

const fmt = new Intl.NumberFormat("en-GB");
const pct = new Intl.NumberFormat("en-GB", { style: "percent", maximumFractionDigits: 0 });
const x2 = new Intl.NumberFormat("en-GB", { maximumFractionDigits: 2 });
const pct1 = new Intl.NumberFormat("en-GB", { style: "percent", maximumFractionDigits: 1 });
const signed = new Intl.NumberFormat("en-GB", { maximumFractionDigits: 1, signDisplay: "always" });

/** Whole percentages, except below 10% where one decimal keeps 0.1% from showing as 0%. */
function share(v: number) {
  return v > 0 && v < 0.1 ? pct1.format(v) : pct.format(v);
}

const MIN_SHARED = 3;

export default function BasketLab({ item }: { item: string | null }) {
  const top = useApi(() => api.items(12));

  if (!item) {
    return (
      <div className="lab-empty">
        <h1 className="page-title">Pick an item to start</h1>
        <p className="muted">The Basket Lab shows what usually goes in the same basket as one item.</p>
        <ItemSearch className="lab-empty-search" />
        <Loaded state={top} what="popular items">
          {(rows) => (
            <ul className="chips" aria-label="Popular items">
              {rows.map((r) => (
                <li key={r.item_name}>
                  <button type="button" className="chip" onClick={() => navigate("lab", { item: r.item_name })}>
                    <span aria-hidden="true">{itemIcon(r.item_name)}</span> {r.item_name}
                  </button>
                </li>
              ))}
            </ul>
          )}
        </Loaded>
      </div>
    );
  }

  return <ItemLab key={item} item={item} />;
}

function ItemLab({ item }: { item: string }) {
  const summary = useApi(api.summary);
  const all = useApi(() => api.items(500));
  const repeat = useApi(() => api.repeatRate(500, 1));
  const also = useApi(() => api.alsoBought(item, 8), [item]);

  const s = summary.status === "ready" ? summary.data : undefined;
  const freq = all.status === "ready" ? all.data.find((r) => r.item_name === item) : undefined;
  const rep = repeat.status === "ready" ? repeat.data.find((r) => r.item_name === item) : undefined;
  const companions = also.status === "ready" ? also.data.map((a) => a.item) : [];

  return (
    <div className="lab">
      <section className="lab-item" aria-labelledby="lab-title">
        <span className="lab-icon" aria-hidden="true">
          {itemIcon(item)}
        </span>
        <h1 id="lab-title" className="page-title">
          {item}
        </h1>
        <dl className="lab-facts">
          <div>
            <dt>In baskets</dt>
            <dd className="num">{freq ? fmt.format(freq.baskets_containing) : "–"}</dd>
          </div>
          <div>
            <dt>Share of all baskets</dt>
            <dd className="num">{freq && s ? pct.format(freq.baskets_containing / s.baskets) : "–"}</dd>
          </div>
          <div>
            <dt>Units sold</dt>
            <dd className="num">{freq ? fmt.format(freq.units) : "–"}</dd>
          </div>
          <div>
            <dt>Bought again by the same member</dt>
            <dd className="num">{rep ? pct.format(rep.repeat_rate) : "–"}</dd>
          </div>
        </dl>
        <PairCheck item={item} />
      </section>

      <section className="lab-stage" aria-label={`${item} and what goes with it`}>
        <Basket3D items={[item, ...companions.slice(0, 6)]} fillKey={`${item}-${companions.length}`} size={360} />
        <p className="lab-caption muted">
          {companions.length
            ? `${item} with the ${Math.min(companions.length, 6)} items bought with it most above chance`
            : also.status === "loading"
              ? "Filling the basket…"
              : `Nothing is bought with ${item} often enough to show.`}
        </p>
      </section>

      <section className="panel lab-also">
        <h2 className="panel-title">Also in the basket</h2>
        <p className="panel-note muted">
          Ranked by shared baskets above chance: how many more baskets held both items than if they were bought
          independently. Ranking by raw count would just list the most popular items.
        </p>
        <Loaded state={also} what="also-bought items">
          {(rows) =>
            rows.length ? (
              <BarList
                data={rows.map((r) => ({
                  key: r.item,
                  label: (
                    <>
                      <span aria-hidden="true">{itemIcon(r.item)}</span> {r.item}
                    </>
                  ),
                  value: Math.max(r.excess, 0),
                  display: `${signed.format(r.excess)} baskets`,
                  note: `${fmt.format(r.co_baskets)} shared, ${pct.format(r.confidence)} of ${item} baskets, lift ${x2.format(r.lift)}`,
                }))}
                onSelect={(next) => navigate("lab", { item: next })}
              />
            ) : (
              <p className="muted">No other item shares enough baskets with {item}.</p>
            )
          }
        </Loaded>
      </section>

      <BasketBuilder start={item} />
    </div>
  );
}

function PairCheck({ item }: { item: string }) {
  const [other, setOther] = useState<string | null>(null);
  const check = useApi(() => (other ? api.pairCheck(item, other, MIN_SHARED) : Promise.resolve(null)), [item, other]);

  return (
    <div className="pair">
      <h2 className="panel-title">Do they go together?</h2>
      <ItemSearch placeholder="Compare with another item" onPick={setOther} />
      {other && (
        <Loaded state={check} what="the pair">
          {(p) =>
            p && (
              <div className="pair-result">
                <p className="pair-verdict">{verdict(p.often_bought_together, p.co_baskets, p.lift)}</p>
                <p>
                  <strong className="num">{share(p.confidence_a_to_b)}</strong> of baskets with {p.item_a} also have {p.item_b}.
                </p>
                <p>
                  <strong className="num">{share(p.confidence_b_to_a)}</strong> of baskets with {p.item_b} also have {p.item_a}.
                </p>
                <p className="muted">
                  {fmt.format(p.co_baskets)} shared {p.co_baskets === 1 ? "basket" : "baskets"} where chance predicts{" "}
                  {x2.format(p.expected_co_baskets)}, lift {x2.format(p.lift)}. A pair counts as
                  often bought together when it shares at least {MIN_SHARED} baskets and its lift is above 1.
                </p>
              </div>
            )
          }
        </Loaded>
      )}
    </div>
  );
}

/** States the verdict and which rule decided it, so a lift above 1 with
 *  too few baskets does not read as a contradiction. */
function verdict(often: boolean, shared: number, lift: number) {
  if (often) return "Often bought together";
  if (shared === 0) return "Never bought together";
  if (shared < MIN_SHARED) return `Too few shared baskets to tell (${shared} of the ${MIN_SHARED} needed)`;
  return lift === 1 ? "Bought together only as often as chance" : "Bought together less often than chance";
}

function BasketBuilder({ start }: { start: string }) {
  const [basket, setBasket] = useState<string[]>([start]);
  const recs = useApi(() => api.recommendations(basket, 6), [basket.join("|")]);

  return (
    <section className="panel lab-builder">
      <h2 className="panel-title">Build a basket</h2>
      <p className="panel-note muted">
        Add items and the suggestions change to fit the whole basket. Suggestions are the items bought with this basket
        most above chance.
      </p>
      <ul className="chips" aria-label="Your basket">
        {basket.map((b) => (
          <li key={b}>
            <span className="chip chip-on">
              <span aria-hidden="true">{itemIcon(b)}</span> {b}
              {basket.length > 1 && (
                <button type="button" className="chip-x" aria-label={`Remove ${b}`} onClick={() => setBasket(basket.filter((x) => x !== b))}>
                  ×
                </button>
              )}
            </span>
          </li>
        ))}
      </ul>
      <h3 className="builder-sub">Suggested next</h3>
      <Loaded state={recs} what="suggestions">
        {(rows) =>
          rows.length ? (
            <ul className="recs">
              {rows.map((r) => (
                <li key={r.item}>
                  <span aria-hidden="true">{itemIcon(r.item)}</span>
                  <span className="recs-text">
                    <span className="recs-name">{r.item}</span>
                    <span className="recs-lift muted num" title={`${fmt.format(r.co_baskets)} shared baskets`}>
                      {signed.format(r.excess)} vs chance · lift {x2.format(r.lift)}
                    </span>
                  </span>
                  <button type="button" className="btn btn-small btn-add" onClick={() => setBasket([...basket, r.item])}>
                    Add
                  </button>
                </li>
              ))}
            </ul>
          ) : (
            <p className="muted">No suggestions for this combination.</p>
          )
        }
      </Loaded>
    </section>
  );
}
