import { type ReactNode, useState } from "react";
import { type View, useMirror } from "./controller";
import { VolumeOverlay } from "./VolumeOverlay";
import type { Sound } from "./VolumeRing";
import "./Twin.css";

/** The round screen of the controller. The controller itself sends what is on it, see mirror.py. */
export function Twin({ view, sound }: { view: View; sound: Sound }) {
  const mirror = useMirror();
  const picture = view.link.state === "connected" ? mirror : null;

  // The last picture stays under the darkness, so the screen can go dark slowly like a lamp.
  const [last, setLast] = useState(picture);
  if (picture !== null && picture !== last) setLast(picture);

  return (
    <div className="twin">
      {/* "sync": a new picture replaces the old one without an empty moment between them. */}
      {last && (
        <img src={last} alt="What the controller shows now" decoding="sync" className={picture ? undefined : "is-dark"} />
      )}
      {picture && <VolumeOverlay sound={sound} source={view.screen?.source ?? "pc"} />}
      {!picture && <div className="twin-message" role="status">{message(view)}</div>}
      <div className="twin-glass" />
    </div>
  );
}

function message({ link, screen, savers }: View): ReactNode {
  switch (link.state) {
    case "looking":
      return <><Sweep name="search" /><p>Looking for the controller</p></>;
    case "permission":
      return <><Sweep name="turn-right" /><p>Turn the knob to the right to allow this PC</p></>;
    case "refused":
      return <p>The controller refused this PC</p>;
    case "lost":
      return <p>The controller does not answer</p>;
    case "connected":
      if (screen?.now === "dark") return <p>The controller is dark</p>;
      if (screen && !savers) return <p>This controller is too old to show its screen here</p>;
      return null; // the picture is on its way
  }
}

/** A light that moves along the edge of the glass: around while we search, to the right as a sign to turn the knob. */
function Sweep({ name }: { name: "search" | "turn-right" }) {
  return (
    <svg className={`twin-sweep is-${name}`} viewBox="-124 -124 248 248" aria-hidden="true">
      <path d="M -69 -82 A 107 107 0 0 1 69 -82" />
      {name === "turn-right" && <path d="M 71 -99 L 69 -82 L 52 -84" />}
    </svg>
  );
}
