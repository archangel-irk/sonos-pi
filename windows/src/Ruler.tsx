import type { CSSProperties } from "react";
import { knobColor } from "./knobColor";
import "./Ruler.css";

/** What the ticks do. A number: they are lit up to this percentage. */
export type Reading = number | "off" | "searching" | "finishing";

/** One tick for each two percent. */
const TICKS = Array.from({ length: 51 }, (_, tick) => tick * 2);

/** The ring of the volume, cut open and laid flat: the way from one version to the next. */
export function Ruler({ reading }: { reading: Reading }) {
  const percent = typeof reading === "number" ? reading : null;
  const isUnderWay = percent !== null && percent > 0 && percent < 100;
  return (
    <div
      className={percent === null ? `ruler is-${reading}` : "ruler"}
      {...(isUnderWay && { role: "progressbar", "aria-label": "Download", "aria-valuenow": percent })}
    >
      <svg aria-hidden="true">
        {TICKS.map((tick) => (
          <line
            key={tick}
            className={percent !== null && tick <= percent ? "ruler-tick is-lit" : "ruler-tick"}
            x1={`${tick}%`}
            x2={`${tick}%`}
            y1={4}
            y2={13}
            style={{ "--knob": knobColor(Math.max(tick, 1)), "--tick": tick } as CSSProperties}
          />
        ))}
      </svg>
      {isUnderWay && (
        <div className="ruler-hand" style={{ "--knob": knobColor(percent), left: `${percent}%` } as CSSProperties}>
          <span>{percent} %</span>
        </div>
      )}
    </div>
  );
}
