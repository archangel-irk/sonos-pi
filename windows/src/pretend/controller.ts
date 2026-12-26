// Stands in for Rust and the round controller when the window is opened in an ordinary browser:
//
//     npm run dev     and then http://localhost:5173/#paused
//
// So the window can be worked on without a Raspberry Pi and without Windows. The name after "#" is one
// of those in STATES below. All buttons work: this file answers like the real ones, a moment later. The
// round screen is drawn by the controller's own code, see python.ts.

import type { Films, OtherSide, Page, SaverChanges, Source, Update, View } from "../controller";
import { addressOf, coverOf } from "./pictures";
import { startPython } from "./python";

const TRACKS = [
  { title: "Slow Tide", artist: "Harbour Lights" },
  { title: "Glass Orchard", artist: "Mira Vale" },
  { title: "Night Bus Home", artist: "The Lantern Club" },
];
const LONG = {
  title: "Symphony No. 9 in D Minor, Op. 125: IV. Presto, Allegro assai (Remastered)",
  artist: "Some Very Large Philharmonic Orchestra, Its Choir and Four Soloists",
};

// The controller's own films, as { "../../../savers/films/matrix.webp": address }.
const FILMS = import.meta.glob<string>("../../../savers/films/*.webp", { eager: true, query: "?inline", import: "default" });

const ANSWER_AFTER = 120; // milliseconds, about what the network needs
const TRY_OUT_FOR = 12; // seconds. The real one shows it for a minute, too long to wait for

const initial: View = {
  version: "0.2.0",
  page: "main",
  link: { state: "connected" },
  screen: {
    source: "pc", manual: false, online: ["pc", "sonos"], speaker: "Sonos PC", now: "cover",
    volume: 34, muted: false,
    speakers: ["Kitchen", "Move", "Sonos PC"], pinned: null,
  },
  savers: null, // python.ts knows them
  spotify: { playing: true, ...TRACKS[0]!, volume: 34, muted: false },
  update: { state: "latest", checked_at: "21:05" },
  updated_from: null,
  autostart: true,
};
let view = initial;

const NEWER = {
  version: "0.2.1",
  notes: "- The campfire burns down slowly and somebody puts new wood on it\n- A pinned speaker stays pinned after a power cut",
};

const NO_NETWORK = "GitHub did not answer as it should. Is this PC online?\nerror sending request for url (https://raw.githubusercontent.com/archangel-irk/sonos-pi/"
  + "main/windows/latest.json): client error (Connect): dns error: No such host is known. (os error 11001)";
const NOT_SIGNED = "What GitHub offers is not what was signed on your home server. It was refused.";

/** What is different from the View above in each state. */
const STATES: Record<string, () => Partial<View>> = {
  playing: () => ({}),
  paused: () => spotify({ playing: false }),
  longtitle: () => spotify(LONG),
  nothing: () => spotify({ playing: false, title: "", artist: "" }),
  nocover: () => ((hasCover = false), {}),
  muted: () => spotify({ muted: true }),
  novolume: () => spotify({ playing: false, volume: null }),
  closed: () => ({ spotify: null, ...screen({ online: ["sonos"], now: "dark" }) }),
  sonos: () => ({ ...spotify({ playing: false }), ...screen({ source: "sonos", volume: 22 }) }),
  saver: () => screen({ now: "saver" }),
  options: () => ({ ...screen({ now: "saver" }), savers: { ...view.savers!, saver: "scope" } }),
  dark: () => ({ ...spotify({ playing: false }), ...screen({ now: "dark" }) }),
  none: () => ({ savers: { ...view.savers!, saver: null, dark_after: 45 } }),
  oldcontroller: () => ({ savers: null }),
  looking: () => notConnected({ state: "looking" }),
  permission: () => notConnected({ state: "permission" }),
  refused: () => notConnected({ state: "refused" }),
  lost: () => notConnected({ state: "lost", why: "sonosc.local did not answer within 5 seconds" }),
  speakers: () => screen({ source: "sonos", speaker: "Move", speakers: ["Bath", "Kitchen", "Living room 🛋️ and the hall", "Move"] }),
  nospeaker: () => screen({ online: ["pc"], speaker: "Sonos", speakers: [] }),
  onespeaker: () => screen({ speaker: "Move", speakers: ["Move"] }),
  pinned: () => screen({ speaker: "Living room 🛋️ and the hall", pinned: "Living room 🛋️ and the hall" }),
  updates: () => updates({ state: "idle" }),
  checking: () => updates({ state: "checking" }),
  latest: () => updates({ state: "latest", checked_at: "21:05" }),
  available: () => updates({ state: "available", ...NEWER, checked_at: "21:05" }),
  downloading: () => updates({ state: "downloading", ...NEWER, percent: 40 }),
  installing: () => updates({ state: "installing", ...NEWER }),
  failed: () => updates({ state: "failed", checked_at: "21:05", why: NO_NETWORK, version: null }),
  notinstalled: () => updates({ state: "failed", checked_at: "21:05", why: NOT_SIGNED, version: NEWER.version }),
  updated: () => ({ ...updates({ state: "idle" }), updated_from: "0.1.3" }),
};

function updates(update: Update): Partial<View> {
  return { page: "updates", update };
}

function spotify(change: Partial<View["spotify"]>) {
  return { spotify: { ...view.spotify!, ...change } };
}

function screen(change: Partial<View["screen"]>) {
  return { screen: { ...view.screen!, ...change } };
}

function notConnected(link: View["link"]) {
  return { link, screen: null, savers: null };
}

let hasCover = true;
let track = 0;
let end: ReturnType<typeof setTimeout> | undefined; // of a saver that is tried out
let drawn = "fire"; // by lot, when "Random" is chosen
let cover: { seed: number | null; pixels: ImageData } | null = null;
let shown: ImageData | null = null; // the picture that the window has
let tellView: (view: View) => void;
let tellMirror: (picture: string | null) => void;

function change(next: Partial<View>) {
  view = { ...view, ...next };
  tellView(view);
}

let python: ReturnType<typeof startPython>;

export const pretend: OtherSide = {
  async start(toView, toMirror, tellFilms) {
    [tellView, tellMirror] = [toView, toMirror];
    tellFilms(films());
    change(notConnected({ state: "looking" })); // until Python is loaded there is no controller
    python = startPython({
      onSettings(savers) {
        if (initial.savers) {
          const options = { savers: savers.savers, controller: savers.controller };
          initial.savers = { ...initial.savers, ...options }; // Python keeps it for the next state too
          return change({ savers: view.savers && { ...view.savers, ...options } });
        }
        initial.savers = savers;
        openState();
        addEventListener("hashchange", openState);
        setInterval(mirrorTheScreen, 1000 / 30);
        parent.postMessage("ready", "*"); // for a page that shows this window
      },
      onPicture(pixels) {
        if (view.screen?.now === "saver") show(pixels); // or the saver has ended while this was drawn
      },
      onError(why) {
        console.error(why);
        change(notConnected({ state: "lost", why }));
        parent.postMessage(why, "*");
      },
    });
  },
  async call(command, args) {
    setTimeout(() => COMMANDS[command]?.(args as never), ANSWER_AFTER);
  },
};

function films(): Films {
  return Object.fromEntries(Object.entries(FILMS).map(([path, address]) =>
    [path.replace(/.*\/|\.webp$/g, ""), address.split(",")[1]!]));
}

function openState() {
  clearTimeout(end);
  hasCover = true;
  track = 0;
  view = initial;
  change(STATES[location.hash.slice(1)]?.() ?? {});
}

const COMMANDS: Record<string, (args: never) => void> = {
  open_page: ({ page }: { page: Page }) => change({ page }),
  show({ source }: { source: Source | "auto" }) {
    const shown = source !== "auto" ? source : view.spotify ? "pc" : "sonos";
    change(screen({ manual: source !== "auto", source: shown, volume: shown === "sonos" ? 22 : view.spotify!.volume }));
  },
  pin_speaker({ speaker }: { speaker: string | null }) {
    change(screen({ pinned: speaker, speaker: speaker ?? "Sonos PC" }));
  },
  set_savers({ values }: { values: SaverChanges }) {
    const { options: _options, controller: _controller, ...others } = values;
    change({ savers: { ...view.savers!, ...others } });
    python.change(values); // it answers with the new options
  },
  try_out({ saver }: { saver: string | null }) {
    clearTimeout(end);
    if (saver === "random") drawn = another(drawn);
    change(screen({ now: saver ? "saver" : "cover" }));
    if (saver) end = setTimeout(() => change(screen({ now: "cover" })), TRY_OUT_FOR * 1000);
  },
  set_volume({ volume }: { volume: number }) {
    change({ ...spotify({ volume, muted: false }), ...(view.screen && screen({ now: "cover" })) });
  },
  play_pause: () => change(spotify({ playing: !view.spotify!.playing })),
  next_track: () => play(track + 1),
  previous_track: () => play(track - 1 + TRACKS.length),
  connect_now() {
    change({ link: { state: "looking" } });
    setTimeout(() => change({ link: { state: "lost", why: "sonosc.local did not answer within 5 seconds" } }), 2500);
  },
  check_for_updates() {
    const checked_at = new Date().toTimeString().slice(0, 5);
    change({ update: { state: "checking" }, updated_from: null });
    later(1200, { update: { state: "available", ...NEWER, checked_at } });
  },
  install_update() {
    change({ updated_from: null });
    for (let percent = 0; percent <= 100; percent++) {
      later(percent * 30, { update: { state: "downloading", ...NEWER, percent } });
    }
    later(3200, { update: { state: "installing", ...NEWER } });
    later(6000, { update: { state: "idle" }, version: NEWER.version, updated_from: view.version });
  },
  set_autostart: ({ on }: { on: boolean }) => change({ autostart: on }),
};

function another(saver: string) {
  const others = view.savers!.savers.map(({ id }) => id).filter((id) => id !== "random" && id !== saver);
  return others[Math.floor(Math.random() * others.length)]!;
}

function later(milliseconds: number, next: Partial<View>) {
  setTimeout(() => change(next), milliseconds);
}

function play(number: number) {
  track = number % TRACKS.length;
  change(spotify({ ...TRACKS[track]!, playing: true }));
}

/** Show what the round screen would show now. Its ring of the volume is missing: the window has its own. */
function mirrorTheScreen() {
  if (document.hidden) return; // nobody looks
  const { screen, savers, link } = view;
  if (link.state !== "connected" || !savers || !screen || screen.now === "dark") return show(null);
  if (screen.now === "saver" && savers.saver) {
    return python.saver(savers.saver === "random" ? drawn : savers.saver, performance.now() / 1000);
  }

  const seed = !hasCover ? null : screen.source === "sonos" ? 7 : track + 1;
  if (cover?.seed !== seed) {
    cover = { seed, pixels: seed === null ? new ImageData(240, 240) : new ImageData(coverOf(seed), 240, 240) };
  }
  show(cover!.pixels);
}

function show(pixels: ImageData | null) {
  if (pixels === shown) return; // like the real controller: only what is new
  shown = pixels;
  tellMirror(pixels && addressOf(pixels));
}
