import {
  type CSSProperties, type KeyboardEvent, type PointerEvent, type ReactNode, useEffect, useEffectEvent, useRef,
} from "react";
import { knobColor } from "./knobColor";
import { angleOf, angleTo, arc, shortWay, volumeAt } from "./ring";
import "./VolumeRing.css";

export interface Sound {
  /** null: unknown, then the ring only decorates. */
  volume: number | null;
  isMuted: boolean;
}

interface Props {
  sound: Sound;
  onChange: (volume: number) => void;
  /** What the ring goes around. */
  children: ReactNode;
}

/** One for each volume from 0 to 100. */
const TICKS = Array.from({ length: 101 }, (_, volume) => volume);

const NOTCH = 120; // what a mouse reports for one notch of its wheel
const PER_NOTCH = 2;

/** The volume of Spotify, as a ring of ticks. Drag the ring, or pull the screen in it, or use the wheel or the keys. */
export function VolumeRing({ sound, onChange, children }: Props) {
  const { volume, isMuted } = sound;
  const area = useRef<HTMLDivElement>(null);
  const scrolled = useRef(0);

  // While the ring is dragged: where the hand is, and how far around it has come. The second one goes
  // on counting beyond the ends. So nobody gets from 0 to 100 through the gap at the bottom, a jump
  // that hurts the ears: the hand has to come back the way it went.
  const hand = useRef({ at: 0, turnedTo: 0 });

  function grab(event: PointerEvent<SVGPathElement>) {
    if (event.button !== 0) return;
    event.currentTarget.setPointerCapture(event.pointerId);
    const angle = angleTo(event, event.currentTarget.ownerSVGElement!);
    hand.current = { at: angle, turnedTo: angle };
    onChange(volumeAt(angle));
  }

  function drag(event: PointerEvent<SVGPathElement>) {
    if (!event.currentTarget.hasPointerCapture(event.pointerId)) return;
    const angle = angleTo(event, event.currentTarget.ownerSVGElement!);
    const { at, turnedTo } = hand.current;
    hand.current = { at: angle, turnedTo: turnedTo + shortWay(at, angle) };
    onChange(volumeAt(hand.current.turnedTo));
  }

  // The other way: grab the round screen anywhere and pull, to the right or up for louder. The volume
  // goes on from where it is, and the way from one edge of the screen to the other is all of it.
  const pull = useRef({ x: 0, y: 0, volume: 0 });

  function grabScreen(event: PointerEvent) {
    if (event.button !== 0 || volume === null) return;
    event.currentTarget.setPointerCapture(event.pointerId);
    pull.current = { x: event.clientX, y: event.clientY, volume };
  }

  function pullScreen(event: PointerEvent) {
    if (!event.currentTarget.hasPointerCapture(event.pointerId) || volume === null) return;
    const { x, y, volume: exact } = pull.current;
    // While the hand rested, the knob itself may have been turned: go on from what is shown.
    const before = Math.round(exact) === volume ? exact : volume;
    const way = event.clientX - x + (y - event.clientY);
    const next = limited(before + (way / event.currentTarget.getBoundingClientRect().width) * 100);
    pull.current = { x: event.clientX, y: event.clientY, volume: next };
    if (Math.round(next) !== Math.round(before)) onChange(Math.round(next));
  }

  function press(event: KeyboardEvent) {
    const next = volume === null ? undefined : afterKey(event.key, volume);
    if (next === undefined) return;
    event.preventDefault(); // or the page scrolls
    onChange(limited(next));
  }

  const roll = useEffectEvent((event: WheelEvent) => {
    if (volume === null || event.ctrlKey) return;
    event.preventDefault();
    // A touchpad reports many small pieces of a notch, they are collected until it is enough.
    scrolled.current += wheelDelta(event);
    const steps = Math.trunc((scrolled.current / NOTCH) * PER_NOTCH);
    if (steps === 0) return;
    scrolled.current -= (steps / PER_NOTCH) * NOTCH;
    onChange(limited(volume + steps));
  });

  useEffect(() => {
    const element = area.current!;
    // Not onWheel: React listens in a way that does not allow to stop the page from scrolling.
    element.addEventListener("wheel", roll, { passive: false });
    return () => element.removeEventListener("wheel", roll);
  }, []);

  const isQuiet = volume === null || isMuted;
  const place = { "--angle": `${angleOf(volume ?? 0)}deg` } as CSSProperties;
  return (
    <div className={isQuiet ? "ring is-quiet" : "ring"} ref={area} style={place}>
      <div
        className={volume === null ? "ring-screen" : "ring-screen has-grip"}
        onPointerDown={grabScreen}
        onPointerMove={pullScreen}
      >
        {children}
      </div>
      <svg
        viewBox="-176 -176 352 352"
        role="slider"
        tabIndex={volume === null ? -1 : 0}
        aria-label="Spotify volume"
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={volume ?? undefined}
        aria-valuetext={volume === null ? "unknown" : isMuted ? `${volume}, muted` : `${volume}`}
        aria-disabled={volume === null}
        onKeyDown={press}
      >
        <path className="ring-focus" d={arc(152, 3)} />
        {TICKS.map((tick) => (
          <line
            key={tick}
            className={!isQuiet && tick < volume ? "tick is-lit" : "tick"}
            y1={-132}
            y2={-141}
            transform={`rotate(${angleOf(tick)})`}
            style={{ "--knob": knobColor(Math.max(tick, 1)), "--tick": tick } as CSSProperties}
          />
        ))}
        {volume !== null && (
          <>
            <line className="ring-hand" y1={-130} y2={-146} />
            <text className="ring-number">{isMuted ? "muted" : volume}</text>
            <path className="ring-grip" d={arc(144, 6)} onPointerDown={grab} onPointerMove={drag} />
          </>
        )}
      </svg>
    </div>
  );
}

function limited(volume: number) {
  return Math.max(0, Math.min(100, volume));
}

function afterKey(key: string, volume: number) {
  switch (key) {
    case "ArrowUp":
    case "ArrowRight":
      return volume + 1;
    case "ArrowDown":
    case "ArrowLeft":
      return volume - 1;
    case "PageUp":
      return volume + 10;
    case "PageDown":
      return volume - 10;
    case "Home":
      return 0;
    case "End":
      return 100;
  }
}

/**
 * How far the wheel was turned, up is positive. The modern deltaY is in pixels and depends on the
 * settings of Windows. The old wheelDelta is not in the standard, but Chromium still has it, and there
 * a notch is always 120.
 */
function wheelDelta(event: WheelEvent) {
  return (event as WheelEvent & { wheelDelta: number }).wheelDelta;
}
