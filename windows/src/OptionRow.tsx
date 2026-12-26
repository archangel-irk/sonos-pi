import { type CSSProperties, useId } from "react";
import type { Option } from "./controller";
import { Check } from "./icons";
import { Segmented } from "./Segmented";
import { useAhead } from "./useAhead";
import { useThrottled } from "./useThrottled";
import "./OptionRow.css";

type Value = Option["value"];
/** The option of one kind, for example Of<"range">. */
type Of<Kind> = Extract<Option, { kind: Kind }>;
interface Props<Kind = Option["kind"]> {
  option: Of<Kind>;
  onChange: (value: Of<Kind>["value"]) => void;
}

/** One thing that can be adjusted. The controller says what it is, here is how it looks. */
export function OptionRow({ option, onChange }: { option: Option; onChange: (value: Value) => void }) {
  switch (option.kind) {
    case "color": return <Colors option={option} onChange={onChange} />;
    case "one": return <One option={option} onChange={onChange} />;
    case "many": return <Many option={option} onChange={onChange} />;
    case "range": return <Range option={option} onChange={onChange} />;
    case "switch": return <Switch option={option} onChange={onChange} />;
    default: return null; // a newer controller may have kinds that we do not know yet
  }
}

function Colors({ option, onChange }: Props<"color">) {
  const [chosen, choose] = useAhead(option.value);
  const name = useId();
  return (
    <div className="row">
      <span>{option.title}</span>
      <div className="colors" role="radiogroup" aria-label={option.title}>
        {option.choices.map(({ id, title, color }) => (
          <input
            key={id}
            type="radio"
            name={name}
            aria-label={title}
            title={title}
            style={{ "--color": color } as CSSProperties}
            checked={id === chosen}
            onChange={() => {
              choose(id);
              onChange(id);
            }}
          />
        ))}
      </div>
    </div>
  );
}

function One({ option, onChange }: Props<"one">) {
  const [chosen, choose] = useAhead(option.value);

  function pick(id: string) {
    choose(id);
    onChange(id);
  }

  const letters = option.choices.reduce((sum, choice) => sum + choice.title.length, 0);
  return (
    <div className="row">
      <span>{option.title}</span>
      {option.choices.length <= 4 && letters <= 28 ? (
        <Segmented label={option.title} items={option.choices} value={chosen} onChoose={pick} />
      ) : (
        <select aria-label={option.title} value={chosen} onChange={(event) => pick(event.target.value)}>
          {option.choices.map(({ id, title }) => <option key={id} value={id}>{title}</option>)}
        </select>
      )}
    </div>
  );
}

function Many({ option, onChange }: Props<"many">) {
  const [chosen, choose] = useAhead(option.value);

  function toggle(id: string) {
    const isChosen = (one: string) => (one === id ? !chosen.includes(id) : chosen.includes(one));
    const next = option.choices.map((choice) => choice.id).filter(isChosen);
    choose(next);
    onChange(next);
  }

  return (
    <div className="row is-tall">
      <span>{option.title}</span>
      <div className="chips" role="group" aria-label={option.title}>
        {option.choices.map(({ id, title }) => (
          <label key={id} className="chip">
            <input type="checkbox" className="hidden-input" checked={chosen.includes(id)} onChange={() => toggle(id)} />
            <Check />
            {title}
          </label>
        ))}
      </div>
    </div>
  );
}

function Range({ option, onChange }: Props<"range">) {
  const [value, choose] = useAhead(option.value);
  const sendSoon = useThrottled(onChange, 150);
  const { title, min, max, step, unit } = option;
  const text = unit ? `${value} ${unit}` : `${value}`;

  return (
    <label className="row">
      <span>{title}</span>
      <span className="range">
        <input
          type="range"
          min={min}
          max={max}
          step={step}
          value={value}
          aria-valuetext={text}
          style={{ "--part": (value - min) / (max - min) } as CSSProperties}
          onChange={(event) => {
            choose(event.target.valueAsNumber);
            sendSoon(event.target.valueAsNumber);
          }}
        />
        <output>{text}</output>
      </span>
    </label>
  );
}

function Switch({ option, onChange }: Props<"switch">) {
  const [isOn, choose] = useAhead(option.value);
  return (
    <label className="row">
      <span>{option.title}</span>
      <input
        type="checkbox"
        role="switch"
        checked={isOn}
        onChange={(event) => {
          choose(event.target.checked);
          onChange(event.target.checked);
        }}
      />
    </label>
  );
}
