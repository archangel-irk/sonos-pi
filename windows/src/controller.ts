// The only file that talks to the Rust half of the program (src-tauri/).
//
// Rust owns everything the window shows: one object, the View. It sends the whole View again after
// every change, so nothing here has to be merged or remembered, and the window can be closed and
// opened at any time. The other way go commands. They return nothing: what they change comes back
// as a new View.

import { invoke, isTauri } from "@tauri-apps/api/core";
import { listen } from "@tauri-apps/api/event";
import { createStore } from "./store";

export type Source = "pc" | "sonos";

export interface View {
  version: string;
  /** The menu next to the clock can open the window on the page of the updates. */
  page: Page;
  link: Link;
  /** What the controller shows, null: it is not connected. */
  screen: Screen | null;
  /** null: not connected, or the controller is too old to have savers. */
  savers: Savers | null;
  /** null: Spotify is closed. */
  spotify: Spotify | null;
  update: Update;
  /** The version before this one, right after an update. */
  updated_from: string | null;
  autostart: boolean;
}

export type Page = "main" | "updates";

export type Link =
  | { state: "looking" | "connected" | "permission" | "refused" }
  | { state: "lost"; why: string };

export interface Screen {
  source: Source;
  /** true: somebody chose the source by hand, false: the controller decides itself. */
  manual: boolean;
  online: Source[];
  /** The name of the Sonos speaker that is shown or would be shown, as in the Sonos app. */
  speaker: string;
  /** All speakers that the controller has ever seen. */
  speakers: string[];
  /** The only speaker to show, null: whichever plays. */
  pinned: string | null;
  now: "cover" | "saver" | "dark";
  /** Of the source that is shown, null: unknown. */
  volume: number | null;
  muted: boolean;
}

export interface Savers {
  saver: string | null;
  /** Minutes of silence. */
  saver_after: number;
  /** Minutes of silence, 0: never. */
  dark_after: number;
  savers: Saver[];
  /** What can be adjusted about the controller itself. Empty: it is too old for that. */
  controller: Option[];
}

export interface Saver {
  id: string;
  title: string;
  options: Option[];
}

/** The controller describes what can be adjusted. So a new saver needs no new window. */
export type Option = { id: string; title: string } & (
  | { kind: "color"; value: string; choices: (Choice & { color: string })[] }
  | { kind: "one"; value: string; choices: Choice[] }
  | { kind: "many"; value: string[]; choices: Choice[] }
  | { kind: "range"; value: number; min: number; max: number; step: number; unit: string }
  | { kind: "switch"; value: boolean }
);

export interface Choice {
  id: string;
  title: string;
}

export interface Spotify {
  playing: boolean;
  title: string;
  artist: string;
  /** 0 to 100, null: Spotify made no sound yet, so Windows has no volume for it. */
  volume: number | null;
  muted: boolean;
}

/** Nothing is installed without a click. The notes are signed like the installer, see announcement.rs. */
export type Update =
  | { state: "idle" | "checking" }
  | { state: "latest"; checked_at: string }
  | { state: "available"; version: string; notes: string; checked_at: string }
  | { state: "downloading"; version: string; notes: string; percent: number }
  | { state: "installing"; version: string; notes: string }
  /** why: a line in plain words, perhaps a second one with the details. version: what was to be
      installed, null: we only looked for something new. */
  | { state: "failed"; checked_at: string; why: string; version: string | null };

/** Only what changed, for example { options: { scope: { color: "green" } } }. */
export interface SaverChanges {
  saver?: string | null;
  saver_after?: number;
  dark_after?: number;
  options?: Record<string, Record<string, Option["value"]>>;
  controller?: Record<string, Option["value"]>;
}

/** By the id of the saver: its small film, a WebP in base64. */
export type Films = Record<string, string>;

/** Whoever answers the window: Rust, or the pretend controller in an ordinary browser. */
export interface OtherSide {
  start(
    tellView: (view: View) => void,
    tellMirror: (picture: string | null) => void,
    tellFilms: (films: Films) => void,
  ): Promise<void>;
  call(command: string, args?: Record<string, unknown>): Promise<unknown>;
}

const view = createStore<View | null>(null);
const mirror = createStore<string | null>(null);
const films = createStore<Films>({});

/** null: the first View is not here yet. */
export const useView = view.use;

/** What is on the round screen at this moment, as the address of a picture. null: it is dark. */
export const useMirror = mirror.use;

export const useFilms = films.use;

const rust: OtherSide = {
  async start(tellView, tellMirror, tellFilms) {
    await Promise.all([
      follow("view", "get_view", tellView),
      follow("mirror", "get_mirror", tellMirror),
      follow("films", "get_films", tellFilms),
    ]);
  },
  call: invoke,
};

/** Tell the present value, then every new one. */
async function follow<T>(event: string, command: string, tell: (value: T) => void) {
  let isKnown = false;
  // Listen first and ask second. The other way round a change between the two would be missed.
  await listen<T>(event, ({ payload }) => {
    isKnown = true;
    tell(payload);
  });
  const present = await invoke<T>(command);
  if (!isKnown) tell(present); // an event that came in the meantime is newer
}

// The pretend controller is not a part of the program: "production" is known when it is built, and
// then the bundler leaves the other way out.
const otherSide: Promise<OtherSide> = isTauri() || import.meta.env.MODE === "production"
  ? Promise.resolve(rust)
  : import("./pretend/controller").then((file) => file.pretend);

export async function start() {
  await (await otherSide).start(view.set, mirror.set, films.set);
}

function send(command: string, args?: Record<string, unknown>) {
  otherSide.then((side) => side.call(command, args)).catch(console.error);
}

export const controller = {
  openPage: (page: Page) => send("open_page", { page }),
  show: (source: Source | "auto") => send("show", { source }),
  /** null: whichever plays. */
  pinSpeaker: (speaker: string | null) => send("pin_speaker", { speaker }),
  setSavers: (values: SaverChanges) => send("set_savers", { values }),
  /** Run a saver on the controller for a minute, even while music plays. null: back to the cover. */
  tryOut: (saver: string | null) => send("try_out", { saver }),
  setVolume: (volume: number) => send("set_volume", { volume }),
  playPause: () => send("play_pause"),
  nextTrack: () => send("next_track"),
  previousTrack: () => send("previous_track"),
  connectNow: () => send("connect_now"),
  checkForUpdates: () => send("check_for_updates"),
  /** The version that is on the button. If there is another one by then, nothing is installed. */
  installUpdate: (version: string) => send("install_update", { version }),
  setAutostart: (on: boolean) => send("set_autostart", { on }),
};
