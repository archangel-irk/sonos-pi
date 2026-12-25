import type { Source } from "./controller";
import { Monitor, Speaker } from "./icons";
import { useJustChanged } from "./useJustChanged";
import type { Sound } from "./VolumeRing";
import "./VolumeOverlay.css";

/**
 * The volume over the picture while it changes, as on the controller (volume_ring.py). Its ring of
 * ticks is missing here, because the ring of the window is around it already.
 */
export function VolumeOverlay({ sound, source }: { sound: Sound; source: Source }) {
  const isChanging = useJustChanged(`${source} ${sound.volume} ${sound.isMuted}`, 2000);
  if (sound.volume === null) return null;
  return (
    <div className={isChanging ? "volume-overlay is-shown" : "volume-overlay"} aria-hidden="true">
      <span className={sound.isMuted ? "is-muted" : undefined}>{sound.volume}</span>
      <i>{source === "pc" ? <Monitor /> : <Speaker />}</i>
    </div>
  );
}
