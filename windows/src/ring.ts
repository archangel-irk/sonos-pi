// The geometry of the volume ring. Angles are in degrees, 0 is at the top and right is positive.

/** The ring is open at the bottom: volume 0 is at -140 degrees, 100 at +140. */
const HALF = 140;

export function angleOf(volume: number) {
  return (volume / 100) * 2 * HALF - HALF;
}

export function volumeAt(angle: number) {
  const volume = Math.round(((angle + HALF) / (2 * HALF)) * 100);
  return Math.max(0, Math.min(100, volume));
}

/** The angle of a point, seen from the middle of an element. */
export function angleTo(point: { clientX: number; clientY: number }, element: Element) {
  const box = element.getBoundingClientRect();
  const right = point.clientX - (box.left + box.width / 2);
  const up = box.top + box.height / 2 - point.clientY;
  return (Math.atan2(right, up) * 180) / Math.PI;
}

/** From 179 to -179 degrees it is a step of 2, not a turn of 358. */
export function shortWay(from: number, to: number) {
  return ((((to - from + 180) % 360) + 360) % 360) - 180;
}

/** An arc of the given radius along the ring, a little longer at both ends. For <path d>. */
export function arc(radius: number, longer = 0) {
  const angle = ((HALF + longer) * Math.PI) / 180;
  const x = radius * Math.sin(angle);
  const y = -radius * Math.cos(angle);
  return `M ${-x} ${y} A ${radius} ${radius} 0 1 1 ${x} ${y}`;
}
