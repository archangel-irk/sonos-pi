import { controller, type Screen } from "./controller";
import { useAhead } from "./useAhead";

/** Which of the Sonos speakers. With a single one there is nothing to choose, then it is not there. */
export function SpeakerChoice({ screen: { speakers, pinned } }: { screen: Screen }) {
  const [chosen, choose] = useAhead(pinned);
  if (speakers.length < 2 && chosen === null) return null;

  // An <option> knows only text, so "" stands for null. No speaker has an empty name.
  const names = chosen === null || speakers.includes(chosen) ? speakers : [chosen, ...speakers];
  return (
    <label className="row">
      <span>Sonos speaker</span>
      <select
        value={chosen ?? ""}
        onChange={(event) => {
          const speaker = event.target.value || null;
          choose(speaker);
          controller.pinSpeaker(speaker);
        }}
      >
        <option value="">Whichever plays</option>
        {names.map((name) => <option key={name} value={name}>{name}</option>)}
      </select>
    </label>
  );
}
