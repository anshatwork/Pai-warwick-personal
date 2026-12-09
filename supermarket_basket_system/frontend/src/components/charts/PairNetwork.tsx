import { useMemo, useState } from "react";
import type { ItemPair } from "../../api/types";
import { useWidth } from "../../hooks/useWidth";
import { itemIcon } from "../../itemIcons";

type Props = { pairs: ItemPair[]; onSelect?: (item: string) => void };

/**
 * Items on a circle, linked when they share baskets; line width follows the
 * number of shared baskets. A circle layout needs no force simulation, and
 * keeps every label readable. Hover or focus an item to isolate its links.
 */
export default function PairNetwork({ pairs, onSelect }: Props) {
  const [boxRef, width] = useWidth<HTMLDivElement>();
  const [focus, setFocus] = useState<string | null>(null);
  const size = Math.min(width, 620);
  const c = size / 2;
  // Below ~480px there is no room for text labels round the ring; drop them
  // and keep the name in each node's title and accessible label.
  const compact = size < 480;
  const r = compact ? c - 22 : c - 92;

  const { nodes, maxBaskets } = useMemo(() => {
    const degree = new Map<string, number>();
    for (const p of pairs) {
      degree.set(p.item_a, (degree.get(p.item_a) ?? 0) + p.baskets);
      degree.set(p.item_b, (degree.get(p.item_b) ?? 0) + p.baskets);
    }
    const names = [...degree.keys()].sort((a, b) => (degree.get(b) ?? 0) - (degree.get(a) ?? 0));
    const pos = new Map(
      names.map((n, i) => {
        const a = (i / names.length) * Math.PI * 2 - Math.PI / 2;
        return [n, { a, x: Math.cos(a), y: Math.sin(a) }];
      }),
    );
    return { nodes: pos, maxBaskets: Math.max(...pairs.map((p) => p.baskets), 1) };
  }, [pairs]);

  const linked = (p: ItemPair) => !focus || p.item_a === focus || p.item_b === focus;
  const neighbours = new Set(pairs.filter((p) => focus && linked(p)).flatMap((p) => [p.item_a, p.item_b]));

  return (
    <div className="network" ref={boxRef}>
      <svg viewBox={`0 0 ${size} ${size}`} width={size} height={size} role="img" aria-label={`Network of ${nodes.size} items linked by shared baskets`}>
        {pairs.map((p) => {
          const a = nodes.get(p.item_a)!;
          const b = nodes.get(p.item_b)!;
          const on = linked(p);
          return (
            <path
              key={`${p.item_a}|${p.item_b}`}
              d={`M${c + a.x * r},${c + a.y * r} Q${c},${c} ${c + b.x * r},${c + b.y * r}`}
              className={`net-edge${on ? (focus ? " net-edge-on" : "") : " net-edge-off"}`}
              strokeWidth={1 + (p.baskets / maxBaskets) * 7}
            >
              <title>
                {p.item_a} and {p.item_b}: {p.baskets.toLocaleString("en-GB")} shared baskets, lift {p.lift}
              </title>
            </path>
          );
        })}
        {[...nodes].map(([name, n]) => {
          const x = c + n.x * r;
          const y = c + n.y * r;
          const right = n.x >= 0;
          const dim = focus && !neighbours.has(name) && focus !== name;
          return (
            <g
              key={name}
              className={`net-node${dim ? " net-node-off" : ""}`}
              tabIndex={0}
              role="button"
              aria-label={`${name}, open in Basket Lab`}
              onMouseEnter={() => setFocus(name)}
              onMouseLeave={() => setFocus(null)}
              onFocus={() => setFocus(name)}
              onBlur={() => setFocus(null)}
              onClick={() => onSelect?.(name)}
              onKeyDown={(e) => e.key === "Enter" && onSelect?.(name)}
            >
              <title>{name}</title>
              <circle cx={x} cy={y} r={14} />
              <text x={x} y={y} dy="0.35em" textAnchor="middle" fontSize="15">
                {itemIcon(name)}
              </text>
              {!compact && (
              <text
                className="net-label"
                x={x + (right ? 20 : -20) * Math.abs(n.x) + (Math.abs(n.x) < 0.3 ? 0 : 0)}
                y={y + (Math.abs(n.x) < 0.3 ? (n.y < 0 ? -22 : 26) : 0)}
                dy="0.35em"
                textAnchor={Math.abs(n.x) < 0.3 ? "middle" : right ? "start" : "end"}
              >
                {name}
              </text>
              )}
            </g>
          );
        })}
      </svg>
    </div>
  );
}
