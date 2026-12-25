import { useId } from "react";
import { controller, type Savers, type Screen } from "./controller";
import { SaverOption } from "./SaverOption";
import { SaverPreview } from "./SaverPreview";
import { SaverTimes } from "./SaverTimes";
import { useAhead } from "./useAhead";
import "./SaverChoice.css";

const NONE = { id: null, title: "None" };

/** The screen savers. A click chooses one and shows it on the controller at once. */
export function SaverChoice({ savers, now }: { savers: Savers; now: Screen["now"] }) {
  const [chosenId, setChosenId] = useAhead(savers.saver);
  const [isRunning, setRunning] = useAhead(now === "saver");
  const chosen = savers.savers.find((saver) => saver.id === chosenId);
  const name = useId();

  function tryOut(id: string | null) {
    setRunning(id !== null);
    controller.tryOut(id);
  }

  function choose(id: string | null) {
    if (id !== chosenId) {
      setChosenId(id);
      controller.setSavers({ saver: id });
    }
    if (id !== null || isRunning) tryOut(id);
  }

  return (
    <section>
      <div className="heading">
        <h2>Screen saver</h2>
        {isRunning
          ? <button className="button is-small" onClick={() => tryOut(null)}>Back to the cover</button>
          : <span className="caption">click one to try it for a minute</span>}
      </div>

      <div className="savers" role="radiogroup" aria-label="Screen saver">
        {[...savers.savers, NONE].map(({ id, title }) => (
          <label key={id} className="saver" title={title}>
            <input
              type="radio"
              className="hidden-input"
              name={name}
              checked={id === chosenId}
              readOnly
              // Not onChange: a click on the chosen one changes nothing, but it should show it again.
              onClick={() => choose(id)}
            />
            <SaverPreview id={id} title={title} />
            <span>{title}</span>
          </label>
        ))}
      </div>

      {chosen && chosen.options.length > 0 && (
        <div className="saver-options" key={chosen.id} role="group" aria-label={`Options of ${chosen.title}`}>
          {chosen.options.map((option) => (
            <SaverOption
              key={option.id}
              option={option}
              onChange={(value) => {
                controller.setSavers({ options: { [chosen.id]: { [option.id]: value } } });
                if (!isRunning) tryOut(chosen.id);
              }}
            />
          ))}
        </div>
      )}

      <SaverTimes savers={savers} hasSaver={chosenId !== null} />
    </section>
  );
}
