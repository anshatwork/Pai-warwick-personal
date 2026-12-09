import type { ReactNode } from "react";

export type BarDatum = { key: string; label: ReactNode; value: number; display?: string; note?: string };

type Props = {
  data: BarDatum[];
  /** Highest value on the scale; defaults to the largest datum. */
  max?: number;
  onSelect?: (key: string) => void;
};

/**
 * Ranked horizontal bars with the label on the left and the value at the end.
 * Every bar is labelled, so it needs no axis; the native title gives the hover
 * detail and the whole row is the hit target.
 */
export default function BarList({ data, max, onSelect }: Props) {
  const top = max ?? Math.max(...data.map((d) => d.value), 0);
  return (
    <ol className="barlist">
      {data.map((d) => {
        const width = top > 0 ? (d.value / top) * 100 : 0;
        const body = (
          <>
            <span className="barlist-label">{d.label}</span>
            <span className="barlist-track">
              <span className="barlist-bar" style={{ width: `${Math.max(width, 0.5)}%` }} />
            </span>
            <span className="barlist-value num">{d.display ?? d.value.toLocaleString("en-GB")}</span>
          </>
        );
        return (
          <li key={d.key} title={d.note}>
            {onSelect ? (
              <button type="button" className="barlist-row" onClick={() => onSelect(d.key)}>
                {body}
              </button>
            ) : (
              <div className="barlist-row">{body}</div>
            )}
          </li>
        );
      })}
    </ol>
  );
}
