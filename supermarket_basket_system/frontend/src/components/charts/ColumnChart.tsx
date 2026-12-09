import { useState } from "react";
import { useWidth } from "../../hooks/useWidth";

type Props = {
  data: { label: string; value: number }[];
  valueName: string;
  height?: number;
  formatLabel?: (label: string) => string;
};

const PAD = { top: 12, right: 8, bottom: 28, left: 44 };

/** Vertical bars on a zero baseline, for a distribution (e.g. basket sizes). */
export default function ColumnChart({ data, valueName, height = 240, formatLabel = (l) => l }: Props) {
  const [boxRef, W] = useWidth<HTMLDivElement>();
  const [tip, setTip] = useState<{ left: number; top: number; label: string; value: number } | null>(null);
  const max = niceMax(Math.max(...data.map((d) => d.value), 1));
  const innerW = W - PAD.left - PAD.right;
  const innerH = height - PAD.top - PAD.bottom;
  const step = innerW / Math.max(data.length, 1);
  const barW = Math.max(step - 2, 1); // 2px surface gap between bars
  const y = (v: number) => PAD.top + innerH - (v / max) * innerH;
  const ticks = [0, max / 2, max];
  const labelEvery = Math.ceil(data.length / Math.max(Math.floor(innerW / 28), 1));

  return (
    <div className="chart" ref={boxRef} onMouseLeave={() => setTip(null)}>
      <svg viewBox={`0 0 ${W} ${height}`} role="img" aria-label={`${valueName} by ${data.length} groups`}>
        {ticks.map((t) => (
          <g key={t}>
            <line className="chart-grid" x1={PAD.left} x2={W - PAD.right} y1={y(t)} y2={y(t)} />
            <text className="chart-axis" x={PAD.left - 8} y={y(t)} dy="0.32em" textAnchor="end">
              {compact(t)}
            </text>
          </g>
        ))}
        {data.map((d, i) => {
          const x = PAD.left + i * step + 1;
          const top = y(d.value);
          const h = PAD.top + innerH - top;
          return (
            <g key={d.label}>
              <path className="chart-mark" d={roundedTop(x, top, barW, h, Math.min(4, barW / 2))} />
              {i % labelEvery === 0 && (
                <text className="chart-axis" x={x + barW / 2} y={height - 8} textAnchor="middle">
                  {formatLabel(d.label)}
                </text>
              )}
              {/* hit target: the full column height, wider than the bar */}
              <rect
                x={PAD.left + i * step}
                y={PAD.top}
                width={step}
                height={innerH}
                fill="transparent"
                onMouseEnter={() => setTip({ left: ((x + barW / 2) / W) * 100, top, label: d.label, value: d.value })}
              />
            </g>
          );
        })}
      </svg>
      {tip && (
        <div className="chart-tip" style={{ left: `${tip.left}%`, top: `${(tip.top / height) * 100}%` }} role="status">
          <strong>{formatLabel(tip.label)}</strong> {tip.value.toLocaleString("en-GB")} {valueName}
        </div>
      )}
    </div>
  );
}

/** Bar path with 4px rounding on the data end only; the baseline end stays square. */
export function roundedTop(x: number, y: number, w: number, h: number, r: number) {
  if (h <= 0) return "";
  const rr = Math.min(r, h);
  return `M${x},${y + h}V${y + rr}Q${x},${y} ${x + rr},${y}H${x + w - rr}Q${x + w},${y} ${x + w},${y + rr}V${y + h}Z`;
}

export function niceMax(v: number) {
  const mag = 10 ** Math.floor(Math.log10(v));
  const n = v / mag;
  return (n <= 1 ? 1 : n <= 2 ? 2 : n <= 5 ? 5 : 10) * mag;
}

export function compact(v: number) {
  return new Intl.NumberFormat("en-GB", { notation: "compact", maximumFractionDigits: 1 }).format(v);
}
