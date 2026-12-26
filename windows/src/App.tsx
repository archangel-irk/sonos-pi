import type { CSSProperties } from "react";
import { controller, useView, type View } from "./controller";
import { ControllerOptions } from "./ControllerOptions";
import { Footer } from "./Footer";
import { knobColor } from "./knobColor";
import { NowPlaying } from "./NowPlaying";
import { SaverChoice } from "./SaverChoice";
import { SourceChoice } from "./SourceChoice";
import { Twin } from "./Twin";
import { Updates } from "./Updates";
import { useAhead } from "./useAhead";
import { useJustChanged } from "./useJustChanged";
import { useThrottled } from "./useThrottled";
import { type Sound, VolumeRing } from "./VolumeRing";
import "./App.css";

export function App() {
  const view = useView();
  return view && <Window view={view} />;
}

/** From top to bottom: the controller, what plays, and what can be chosen. */
function Window({ view }: { view: View }) {
  const { screen, spotify, savers } = view;

  // The ring belongs to Spotify. While the controller shows the speaker, its picture has another
  // number on it, so the ring stays quiet.
  const showsSonos = screen?.source === "sonos";
  const [sound, showSound] = useAhead<Sound>({
    volume: showsSonos ? null : (spotify?.volume ?? null),
    isMuted: spotify?.muted ?? false,
  }, 800);
  const sendVolume = useThrottled(controller.setVolume, 50);
  const onScreen = showsSonos ? { volume: screen.volume, isMuted: screen.muted } : sound;

  function changeVolume(volume: number) {
    showSound({ volume, isMuted: false });
    sendVolume(volume);
  }

  // Like the knob: its light is bright while the volume changes and dim the rest of the time.
  const isTurning = useJustChanged(sound.volume, 900);

  // The colour of the knob is the only colour of the whole window.
  const color = { "--knob": knobColor(sound.volume, sound.isMuted) } as CSSProperties;

  return (
    <main style={color} className={sound.volume === null ? "is-unlit" : undefined}>
      <div className={isTurning ? "desk is-bright" : "desk"} />
      <div className="stage">
        <div className="stage-twin">
          <VolumeRing sound={sound} onChange={changeVolume}>
            <Twin view={view} sound={onScreen} />
          </VolumeRing>
        </div>
      </div>
      <NowPlaying spotify={spotify} speaker={showsSonos ? screen.speaker : null} />
      <div className="choices">
        {screen && <SourceChoice screen={screen} />}
        {screen && savers && <SaverChoice savers={savers} now={screen.now} />}
        {screen && savers && savers.controller.length > 0 && <ControllerOptions options={savers.controller} />}
        {screen && !savers && <p className="notice">Screen savers need newer software on the controller.</p>}
      </div>
      <Footer view={view} />
      {view.page === "updates" && <Updates view={view} />}
    </main>
  );
}
