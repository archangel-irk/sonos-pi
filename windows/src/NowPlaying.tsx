import type { ReactNode } from "react";
import { controller, type Spotify } from "./controller";
import { Next, Pause, Play, Previous, Speaker } from "./icons";
import "./NowPlaying.css";

interface Props {
  spotify: Spotify | null;
  /** The name of the speaker while the controller shows it. */
  speaker: string | null;
}

/** The buttons of Spotify in the gap of the ring, and below them what plays. */
export function NowPlaying({ spotify, speaker }: Props) {
  const isClosed = spotify === null;
  const isPlaying = spotify?.playing ?? false;
  const [title, details] = describe(spotify, speaker);

  return (
    <section className="now-playing" aria-label="Now playing">
      <div className="transport">
        <Button label="Previous track" isOff={isClosed} onClick={controller.previousTrack}><Previous /></Button>
        <Button label={isPlaying ? "Pause Spotify" : "Play Spotify"} isOff={isClosed} isLarge onClick={controller.playPause}>
          {isPlaying ? <Pause /> : <Play />}
        </Button>
        <Button label="Next track" isOff={isClosed} onClick={controller.nextTrack}><Next /></Button>
      </div>
      {/* key: a new title starts its walk from the beginning */}
      <div className="track-title" key={title} title={title}>
        <span>{speaker !== null && <Speaker />}{title}</span>
      </div>
      <div className="track-details" title={details}>{details}</div>
    </section>
  );
}

interface ButtonProps {
  label: string;
  isOff: boolean;
  isLarge?: boolean;
  onClick: () => void;
  children: ReactNode;
}

function Button({ label, isOff, isLarge, onClick, children }: ButtonProps) {
  return (
    <button
      className={isLarge ? "transport-button is-large" : "transport-button"}
      aria-label={label}
      title={label}
      disabled={isOff}
      onClick={onClick}
    >
      {children}
    </button>
  );
}

function describe(spotify: Spotify | null, speaker: string | null): [title: string, details: string] {
  if (speaker !== null) {
    const here = spotify === null ? "closed" : spotify.playing ? "playing too" : "paused";
    return [speaker || "Sonos", `Spotify on this PC is ${here}`];
  }
  if (spotify === null) return ["Spotify is closed", "Open it, and its music appears here"];
  if (!spotify.title) return ["Nothing is playing", "Start something in Spotify"];
  return [spotify.title, spotify.artist];
}
