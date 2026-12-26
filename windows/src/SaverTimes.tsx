import { controller, type Savers } from "./controller";
import { useAhead } from "./useAhead";

const NEVER = 0;
const SAVER_AFTER = [1, 2, 5, 10, 30];
const DARK_AFTER = [15, 30, 60, 120, NEVER];

/** How long the silence has to last. */
export function SaverTimes({ savers, hasSaver }: { savers: Savers; hasSaver: boolean }) {
  const { saver_after, dark_after } = savers;
  const isDarkFirst = dark_after !== NEVER && dark_after <= saver_after;

  return (
    <div className="saver-times">
      {hasSaver && (
        <Minutes title="Starts after" value={saver_after} choices={SAVER_AFTER}
          onChange={(minutes) => controller.setSavers({ saver_after: minutes })} />
      )}
      <Minutes title="Controller goes dark after" value={dark_after} choices={DARK_AFTER}
        onChange={(minutes) => controller.setSavers({ dark_after: minutes })} />
      {hasSaver && isDarkFirst && (
        <p className="caption">The controller goes dark first, so the saver never appears in silence.</p>
      )}
    </div>
  );
}

interface Props {
  title: string;
  value: number;
  choices: number[];
  onChange: (minutes: number) => void;
}

function Minutes({ title, value, choices, onChange }: Props) {
  const [chosen, choose] = useAhead(value);
  // Somebody may have set another time in the file of the controller, it has to be seen here too.
  const all = choices.includes(chosen) ? choices : [chosen, ...choices].sort(neverLast);

  return (
    <label className="row">
      <span>{title}</span>
      <select
        value={chosen}
        onChange={(event) => {
          choose(Number(event.target.value));
          onChange(Number(event.target.value));
        }}
      >
        {all.map((minutes) => <option key={minutes} value={minutes}>{inWords(minutes)}</option>)}
      </select>
    </label>
  );
}

function neverLast(a: number, b: number) {
  return (a || Infinity) - (b || Infinity);
}

function inWords(minutes: number) {
  if (minutes === NEVER) return "Never";
  const hours = Math.floor(minutes / 60);
  const rest = minutes % 60;
  const words = [hours > 0 && `${hours} h`, rest > 0 && `${rest} min`].filter(Boolean);
  return `${words.join(" ")} of silence`;
}
