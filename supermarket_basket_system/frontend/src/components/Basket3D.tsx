import type { CSSProperties } from "react";
import { itemIcon } from "../itemIcons";

type Props = {
  /** Item names to show inside the basket (the first ~8 are drawn). */
  items: string[];
  /** Changing this replays the drop-in animation. */
  fillKey?: string | number;
  size?: number;
  label?: string;
};

const SLATS = 28;

// Where each item rests inside the basket: x, y as a fraction of the basket
// width, z in px towards the viewer. Later items sit higher so the pile grows.
const SPOTS = [
  [-0.18, 0.06, -20], [0.16, 0.04, 10], [0, -0.02, 30], [-0.3, -0.1, 15],
  [0.3, -0.1, -15], [-0.08, -0.2, -30], [0.12, -0.22, 25], [-0.22, -0.28, 5],
];

/**
 * A woven basket drawn with CSS 3D transforms: vertical slats placed around a
 * circle, a rim and a handle, all spinning together. Items are flat emoji that
 * stay facing the viewer; because they share the 3D scene, the front slats
 * hide their lower half, so they read as sitting inside.
 */
export default function Basket3D({ items, fillKey, size = 320, label }: Props) {
  const shown = items.slice(0, SPOTS.length);

  return (
    <figure
      className="basket3d"
      style={{ "--size": `${size}px` } as CSSProperties}
      aria-label={label ?? `Basket with ${items.join(", ")}`}
      role="img"
    >
      <div className="b3-scene">
        <div className="b3-spin">
          {Array.from({ length: SLATS }, (_, i) => (
            <div key={i} className="b3-slat" style={{ "--a": `${(360 / SLATS) * i}deg` } as CSSProperties} />
          ))}
          <div className="b3-rim" />
          <div className="b3-base" />
          <div className="b3-handle" />
        </div>
        <div className="b3-items" key={fillKey}>
          {shown.map((item, i) => {
            const [x, y, z] = SPOTS[i];
            return (
              <span
                key={`${item}-${i}`}
                className="b3-item"
                style={
                  {
                    "--x": x,
                    "--y": y,
                    "--z": `${z}px`,
                    "--delay": `${i * 140}ms`,
                  } as CSSProperties
                }
                title={item}
              >
                {itemIcon(item)}
              </span>
            );
          })}
        </div>
      </div>
      <div className="b3-shadow" />
    </figure>
  );
}
