import { controller, type Option } from "./controller";
import { OptionRow } from "./OptionRow";

/** What can be adjusted about the controller itself, for example its light at night. */
export function ControllerOptions({ options }: { options: Option[] }) {
  return (
    <section>
      <div className="heading"><h2>Controller</h2></div>
      {options.map((option) => (
        <OptionRow
          key={option.id}
          option={option}
          onChange={(value) => controller.setSavers({ controller: { [option.id]: value } })}
        />
      ))}
    </section>
  );
}
