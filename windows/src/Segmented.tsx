import { type CSSProperties, useId } from "react";
import "./Segmented.css";

interface Item<Id> {
  id: Id;
  title: string;
  /** It cannot be chosen now. */
  isOff?: boolean;
}

interface Props<Id> {
  /** For those who hear the window instead of seeing it. */
  label: string;
  items: Item<Id>[];
  value: Id;
  onChoose: (id: Id) => void;
}

/** One of a few, side by side. Radio buttons inside, so the arrow keys work by themselves. */
export function Segmented<Id extends string>({ label, items, value, onChoose }: Props<Id>) {
  const name = useId();
  const chosen = items.findIndex((item) => item.id === value);
  const place = { "--count": items.length, "--chosen": chosen } as CSSProperties;

  return (
    <div className="segmented" role="radiogroup" aria-label={label} style={place}>
      {chosen >= 0 && <div className="segmented-mark" />}
      {items.map(({ id, title, isOff }) => (
        <label key={id} className="segment" title={title}>
          <input
            type="radio"
            className="hidden-input"
            name={name}
            checked={id === value}
            disabled={isOff}
            onChange={() => onChoose(id)}
          />
          <span>{title}</span>
          {isOff && <small>off</small>}
        </label>
      ))}
    </div>
  );
}
