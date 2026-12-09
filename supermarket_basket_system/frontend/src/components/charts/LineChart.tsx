import { useRef, useState } from "react";
import { useWidth } from "../../hooks/useWidth";
import { compact, niceMax } from "./ColumnChart";

type Props = {
  data: { label: string; value: number }[];
  valueName: string;
  height?: number;
  formatLabel?: (label: string) => string;
};

const PAD = { top: 12, right: 12, bottom: 28, left: 44 };

/** One series over time: 2px line, crosshair and tooltip that follow the pointer. */
export default function LineChart({ data, valueName, height = 240, formatLabel = (l) => l }: Props) {
  const [boxRef, W] = useWidth<HTMLDivElement>();
  const [hover, setHover] = useState<number | null>(null);
  const svgRef = useRef<SVGSVGElement>(null);
  const max = niceMax(Math.max(...data.map((d) => d.value), 1));
  const innerW = W - PAD.left - PAD.right;
  const innerH = height - PAD.top - PAD.bottom;
  const x = (i: number) => PAD.left + (data.length < 2 ? innerW / 2 : (i / (data.length - 1)) * innerW);
  const y = (v: number) => PAD.top + innerH - (v / max) * innerH;
  const path = data.map((d, i) => `${i ? "L" : "M"}${x(i)},${y(d.value)}`).join("");
  const area = data.length ? `${path}L${x(data.length - 1)},${y(0)}L${x(0)},${y(0)}Z` : "";
  const ticks = [0, max / 2, max];
  const labelEvery = Math.ceil(data.length / Math.max(Math.floor(innerW / 80), 1));

  const onMove = (e: React.PointerEvent) => {
    const box = svgRef.current!.getBoundingClientRect();
    const px = ((e.clientX - box.left) / box.width) * W;
    const i = Math.round(((px - PAD.left) / innerW) * (data.length - 1));
    setHover(Math.min(Math.max(i, 0), data.length - 1));
  };

  const h = hover !== null ? data[hover] : null;

  return (
    <div className="chart" ref={boxRef} onPointerLeave={() => setHover(null)}>
      <svg ref={svgRef} viewBox={`0 0 ${W} ${height}`} role="img" aria-label={`${valueName} over time`} onPointerMove={onMove}>
        {ticks.map((t) => (
          <g key={t}>
            <line className="chart-grid" x1={PAD.left} x2={W - PAD.right} y1={y(t)} y2={y(t)} />
            <text className="chart-axis" x={PAD.left - 8} y={y(t)} dy="0.32em" textAnchor="end">
              {compact(t)}
            </text>
          </g>
        ))}
        {data.map((d, i) =>
          i % labelEvery === 0 ? (
            <text key={d.label} className="chart-axis" x={x(i)} y={height - 8} textAnchor="middle">
              {formatLabel(d.label)}
            </text>
          ) : null,
        )}
        <path className="chart-area" d={area} />
        <path className="chart-line" d={path} />
        {h && hover !== null && (
          <g>
            <line className="chart-crosshair" x1={x(hover)} x2={x(hover)} y1={PAD.top} y2={PAD.top + innerH} />
            <circle className="chart-dot" cx={x(hover)} cy={y(h.value)} r={5} />
          </g>
        )}
        <rect x={PAD.left} y={PAD.top} width={innerW} height={innerH} fill="transparent" />
      </svg>
      {h && hover !== null && (
        <div className="chart-tip" style={{ left: `${(x(hover) / W) * 100}%`, top: `${(y(h.value) / height) * 100}%` }} role="status">
          <strong>{formatLabel(h.label)}</strong> {h.value.toLocaleString("en-GB")} {valueName}
        </div>
      )}
    </div>
  );
}
