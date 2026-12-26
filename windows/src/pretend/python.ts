// The savers of the pretend controller are drawn by the real program of the controller: its Python
// files run here in the browser, in Pyodide. https://pyodide.org
//
// It comes from the internet and takes some seconds to load.

import type { SaverChanges, Savers } from "../controller";

// VITE_PYODIDE: a folder next to the page, for a place that lets a page load only its own files.
const PYODIDE = new URL(import.meta.env.VITE_PYODIDE ?? "https://cdn.jsdelivr.net/pyodide/v0.29.5/full/", location.href).href;

// The controller's own files, two folders up. Pictures come as data: addresses.
const CODE = import.meta.glob<string>(["../../../savers/*.py", "!**/make_*.py", "../../../settings.py"], {
  query: "?raw", import: "default", eager: true,
});
const DATA = import.meta.glob<string>("../../../savers/*.{png,webp,npz}", { query: "?inline", import: "default", eager: true });

// Python works in a thread of its own, so the window never waits for a picture.
const WORKER = `
importScripts("${PYODIDE}pyodide.js");
let python;
onmessage = ({ data }) => answer(...data).catch((error) => postMessage(["error", String(error)]));

async function answer(call, ...args) {
  if (call === "start") {
    const pyodide = await loadPyodide({ indexURL: "${PYODIDE}" });
    await pyodide.loadPackage(["numpy", "pillow"]);
    pyodide.FS.mkdirTree("/controller/savers");
    for (const [name, content] of Object.entries(args[0])) pyodide.FS.writeFile("/controller/" + name, content);
    python = pyodide.runPython(args[1]);
    postMessage(["settings", JSON.parse(python.settings("{}"))]);
  } else if (call === "settings") {
    postMessage(["settings", JSON.parse(python.settings(JSON.stringify(args[0])))]);
  } else {
    const bytes = python.saver(...args);
    const pixels = new Uint8ClampedArray(bytes.toJs());
    bytes.destroy();
    postMessage(["picture", pixels], [pixels.buffer]);
  }
}`;

const PYTHON = `
import json, sys, types
sys.path.insert(0, "/controller")
import numpy
import savers, settings
from savers import air, pixels

air.put(23)  # the temperature of the room

chosen = settings.Settings()
running = None  # the name of the saver, its options and the saver itself

def change(values):
    global chosen
    chosen = chosen.changed(json.loads(values))
    return json.dumps(chosen.described())

def saver(name, seconds):
    global running
    options = chosen.options_of(name)
    brightness = options.pop("brightness")
    if running is None or running[:2] != (name, options):
        running = name, options, savers.find(name)(**options)
    # A real panel gets darker by its lamp. Here only the picture can.
    colors = pixels.unpack(running[2].frame(seconds)) * (brightness / 100)
    return numpy.dstack([colors.astype(numpy.uint8), numpy.full((240, 240), 255, numpy.uint8)]).tobytes()

types.SimpleNamespace(settings=change, saver=saver)
`;

interface Listener {
  onSettings: (savers: Savers) => void;
  onPicture: (pixels: ImageData) => void;
  onError: (why: string) => void;
}

/** Start it. It can be asked for pictures as soon as onSettings was called for the first time. */
export function startPython({ onSettings, onPicture, onError }: Listener) {
  const worker = new Worker(URL.createObjectURL(new Blob([WORKER], { type: "text/javascript" })));
  let isBusy = false; // one picture at a time: a slow computer shows fewer, it does not fall behind

  worker.onmessage = ({ data: [kind, content] }) => {
    if (kind === "settings") return onSettings(content);
    isBusy = false;
    if (kind === "error") return onError(content);
    onPicture(new ImageData(content, 240, 240));
  };
  worker.onerror = (event) => onError(event.message);
  files().then((all) => worker.postMessage(["start", all, PYTHON]));

  return {
    change: (values: SaverChanges) => worker.postMessage(["settings", values]),
    saver(name: string, seconds: number) {
      if (isBusy) return;
      isBusy = true;
      worker.postMessage(["saver", name, seconds]);
    },
  };
}

async function files() {
  const all: Record<string, string | Uint8Array> = {};
  for (const [path, text] of Object.entries(CODE)) all[path.replace("../../../", "")] = text;
  for (const [path, address] of Object.entries(DATA)) {
    all[path.replace("../../../", "")] = Uint8Array.from(atob(address.split(",")[1]!), (letter) => letter.charCodeAt(0));
  }
  return all;
}
