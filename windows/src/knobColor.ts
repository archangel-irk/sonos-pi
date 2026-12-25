/**
 * The colour of the light in the knob for a volume, the same rule as in colors.py on the controller:
 * red is silence, from 1 to 100 it walks around the colour wheel from green over blue to violet.
 *
 * A light of pure blue shines, but the same blue on a screen is nearly black. So the style sheet
 * never uses this colour as it is, see --accent in base.css.
 */
export function knobColor(volume: number | null, isMuted = false) {
  if (volume === null) return "white";
  if (isMuted || volume <= 0) return "red";
  const share = (Math.min(volume, 100) - 1) / 99;
  return `hsl(${120 + share * 170} 100% 50%)`;
}
