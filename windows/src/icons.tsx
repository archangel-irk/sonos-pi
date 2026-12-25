// Drawn here instead of taken from a library: it is so few of them. currentColor is the colour of
// the text around, aria-hidden because every button has a name in words.
import type { ReactNode } from "react";

function Icon({ children }: { children: ReactNode }) {
  return <svg viewBox="0 0 24 24" width="24" height="24" aria-hidden="true">{children}</svg>;
}

const line = {
  fill: "none", stroke: "currentColor", strokeWidth: 1.75, strokeLinecap: "round", strokeLinejoin: "round",
} as const;
/** A thin line around a filled shape makes its corners round. */
const solid = { ...line, fill: "currentColor" };

export const Play = () => <Icon><path {...solid} d="M8.5 5.5v13l10-6.5z" /></Icon>;
export const Pause = () => <Icon><path {...solid} d="M7.5 6h2v12h-2zM14.5 6h2v12h-2z" /></Icon>;
export const Next = () => <Icon><path {...solid} d="M6 7v10l7.5-5z" /><path {...line} d="M17.5 7v10" /></Icon>;
export const Previous = () => <Icon><path {...solid} d="M18 7v10l-7.5-5z" /><path {...line} d="M6.5 7v10" /></Icon>;
export const Check = () => <Icon><path {...line} strokeWidth={2.5} d="M6 12.5l4 4 8-9" /></Icon>;
export const Back = () => <Icon><path {...line} d="M19 12H5.5M11.5 6l-6 6 6 6" /></Icon>;
export const Onward = () => <Icon><path {...line} d="M9.5 6.5l5.5 5.5-5.5 5.5" /></Icon>;
/** Checked and found good. */
export const Shield = () => (
  <Icon><path {...line} d="M12 3.5l7 2.5v5.5c0 4.3-2.9 7.6-7 9-4.1-1.4-7-4.7-7-9V6zM8.75 12l2.25 2.25 4.25-4.5" /></Icon>
);
export const Monitor = () => (
  <Icon><rect {...line} x="3" y="4" width="18" height="12.5" rx="1.5" /><path {...line} d="M12 16.5V20M8 20h8" /></Icon>
);
export const Speaker = () => (
  <Icon>
    <rect {...line} x="6" y="3.5" width="12" height="17" rx="2.5" />
    <circle {...line} cx="12" cy="14.5" r="2.75" />
    <circle fill="currentColor" cx="12" cy="7.5" r="1.25" />
  </Icon>
);
