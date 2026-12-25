import { controller, type Screen, type Source } from "./controller";
import { Segmented } from "./Segmented";
import { SpeakerChoice } from "./SpeakerChoice";
import { useAhead } from "./useAhead";

/** Whose music the controller shows and changes. */
export function SourceChoice({ screen }: { screen: Screen }) {
  const { source, manual, online, speaker } = screen;
  const [chosen, choose] = useAhead<Source | "auto">(manual ? source : "auto");

  return (
    <section>
      <div className="heading">
        <h2>Controller shows</h2>
        <span className="caption">{chosen === "auto" ? "what was started last" : "until other music starts"}</span>
      </div>
      <Segmented<Source | "auto">
        label="Controller shows"
        items={[
          { id: "auto", title: "Auto" },
          { id: "pc", title: "Spotify", isOff: !online.includes("pc") },
          { id: "sonos", title: speaker || "Sonos", isOff: !online.includes("sonos") },
        ]}
        value={chosen}
        onChoose={(id) => {
          choose(id);
          controller.show(id);
        }}
      />
      <SpeakerChoice screen={screen} />
    </section>
  );
}
