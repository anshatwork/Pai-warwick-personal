import { useEffect, useState } from "react";
import { api } from "../api/client";
import type { BasketLine } from "../api/types";
import Basket3D from "../components/Basket3D";
import ItemSearch from "../components/ItemSearch";
import { hasRole, useAuth } from "../auth";
import { useApi } from "../hooks/useApi";
import { itemIcon } from "../itemIcons";
import { href, navigate } from "../router";
import "../styles/basket3d.css";
import "../styles/landing.css";

const fmt = new Intl.NumberFormat("en-GB");
const SHOW_MS = 5200;

type Basket = { id: number; member: number; date: string; lines: BasketLine[] };

/** Picks a random page of records and groups the lines into baskets of 3+ items. */
async function loadBaskets(): Promise<Basket[]> {
  const { total } = await api.records({ min_size: 3, limit: 1 });
  const offset = Math.max(0, Math.floor(Math.random() * Math.max(total - 400, 0)));
  const page = await api.records({ min_size: 3, limit: 400, offset });
  const byId = new Map<number, Basket>();
  for (const line of page.items) {
    const b = byId.get(line.transaction_id) ?? {
      id: line.transaction_id,
      member: line.member_id,
      date: line.purchase_date,
      lines: [],
    };
    b.lines.push(line);
    byId.set(line.transaction_id, b);
  }
  return [...byId.values()].filter((b) => b.lines.length >= 3).sort(() => Math.random() - 0.5);
}

export default function Landing() {
  const auth = useAuth();
  // Real baskets are member data: only staff and managers see them here.
  const canSee = auth.status === "signed-in" && hasRole(auth.user.role, "staff");
  const signedIn = auth.status === "signed-in";
  const summary = useApi(() => (canSee ? api.summary() : Promise.resolve(null)), [canSee]);
  const baskets = useApi(() => (canSee ? loadBaskets() : Promise.resolve([] as Basket[])), [canSee]);
  const [index, setIndex] = useState(0);
  const [paused, setPaused] = useState(false);

  const list = baskets.status === "ready" ? baskets.data : [];
  const current = list.length ? list[index % list.length] : undefined;

  useEffect(() => {
    if (paused || list.length < 2) return;
    const timer = setInterval(() => setIndex((i) => i + 1), SHOW_MS);
    return () => clearInterval(timer);
  }, [paused, list.length]);

  const s = summary.status === "ready" && summary.data ? summary.data : undefined;

  return (
    <div className="landing">
      <header className="landing-bar">
        <a className="wordmark wordmark-light" href={href("home")}>
          Basket
        </a>
        {canSee && (
          <nav className="landing-links" aria-label="Pages">
            <a href={href("overview")}>Overview</a>
            <a href={href("lab")}>Basket Lab</a>
            <a href={href("insights")}>Insights</a>
            <a href={href("data")}>Data</a>
          </nav>
        )}
      </header>

      <section className="hero">
        <div className="hero-copy">
          <h1 className="hero-title">What goes in the basket together</h1>
          <p className="hero-lede">
            {s
              ? `${fmt.format(s.baskets)} real shopping baskets from ${fmt.format(s.unique_members)} members. Pick one item and see what usually comes with it.`
              : "Real shopping baskets, item by item. Pick one item and see what usually comes with it."}
          </p>
          {canSee && <ItemSearch className="hero-search" placeholder="Try whole milk" />}
          <div className="hero-actions">
            {signedIn ? (
              <a className="btn btn-primary" href={href(canSee ? "overview" : "me")}>
                {canSee ? "Open the dashboard" : "See my deals"}
              </a>
            ) : (
              <>
                <a className="btn btn-primary" href={href("login")}>
                  Log in
                </a>
                <a className="btn btn-ghost" href={href("signup")}>
                  Sign up
                </a>
              </>
            )}
            {current && (
              <button type="button" className="btn btn-ghost" onClick={() => navigate("lab", { item: current.lines[0].item_name })}>
                Explore {current.lines[0].item_name}
              </button>
            )}
          </div>
        </div>

        <div className="hero-stage">
          <Basket3D
            items={current ? current.lines.map((l) => l.item_name) : []}
            fillKey={current?.id}
            size={340}
            label={current ? `Basket ${current.id}: ${current.lines.map((l) => l.item_name).join(", ")}` : "Empty basket"}
          />
          {canSee ? (
            <Receipt basket={current} loading={baskets.status === "loading"} failed={baskets.status === "error"} />
          ) : (
            <div className="receipt">
              <p className="receipt-empty">Log in to see deals picked from what you buy. New? Sign up and pick your member number.</p>
            </div>
          )}
          {list.length > 1 && (
            <div className="stage-controls">
              <button type="button" className="btn btn-ghost btn-small" onClick={() => setPaused((p) => !p)} aria-pressed={paused}>
                {paused ? "Play" : "Pause"}
              </button>
              <button type="button" className="btn btn-ghost btn-small" onClick={() => setIndex((i) => i + 1)}>
                Next basket
              </button>
            </div>
          )}
        </div>
      </section>
    </div>
  );
}

function Receipt({ basket, loading, failed }: { basket?: Basket; loading: boolean; failed: boolean }) {
  return (
    <div className="receipt" aria-live="polite">
      {basket ? (
        <div key={basket.id} className="receipt-print">
          <p className="receipt-head">
            <span>Basket {basket.id}</span>
            <span>{new Date(basket.date).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" })}</span>
          </p>
          <p className="receipt-sub">Member {basket.member}</p>
          <ul>
            {basket.lines.map((line, i) => (
              <li key={`${line.item_name}-${i}`} style={{ animationDelay: `${i * 140}ms` }}>
                <span aria-hidden="true">{itemIcon(line.item_name)}</span>
                <span className="receipt-name">{line.item_name}</span>
                <span className="num">×{line.quantity}</span>
              </li>
            ))}
          </ul>
          <p className="receipt-foot">
            <span>Items</span>
            <span className="num">{basket.lines.reduce((n, l) => n + l.quantity, 0)}</span>
          </p>
        </div>
      ) : (
        <p className="receipt-empty">
          {loading ? "Fetching baskets…" : failed ? "Couldn't reach the API. Start it on port 8000 and reload." : "No baskets with 3 or more items yet. Import data from the Data page."}
        </p>
      )}
    </div>
  );
}
