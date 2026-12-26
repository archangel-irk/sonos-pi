# Sonos Controller for Windows

A small program that sits next to the clock. It tells the controller what Spotify plays on this PC
(the cover, the volume, playing or paused) and changes the volume of Spotify when the knob is
turned. While a screen saver moves with the music, it also sends the sound of Spotify, and nothing
else that this PC plays or hears. Its window shows the controller's screen live, controls Spotify,
and sets up the screen savers. Written with [Tauri](https://tauri.app): Rust talks to Windows and to
the controller, React draws the window.

Its first name was Sonosc. The files, the folder and the registry keep it, so that an update never
puts a second program beside the first, see `src-tauri/installer.nsh`.

## Install

Download `Sonosc_..._x64-setup.exe` from the branch
[downloads](https://github.com/archangel-irk/sonos-pi/tree/downloads) and run it. Windows does not
know the author and warns: "More info", then "Run anyway". It needs no administrator.

At the first start the name of the PC appears on the controller: turn the knob to the right.

The program looks for new versions by itself and shows them in its window, on the page "Updates".
Nothing is installed without a click there.

A click on the icon next to the clock opens the window and closes it again; the right button shows
the menu. Closing the window does not end the program, "Quit" in the menu does. When Windows starts
the program ("Start with Windows"), the window stays closed.

If the controller is not found, write its IP address into
`%APPDATA%\io.github.archangel-irk.sonosc\settings.json`: `{ "controller": "192.0.2.10" }`

## How the code is laid out

Two halves that meet in one object, the `View`: everything the window shows. Rust owns it and sends
it to the window after every change; the window sends back only commands, such as "play" or "show
this saver". So each half can be read, and changed, without the other.

```text
    the controller  <->  link.rs     \                       /  the window (React)
    Spotify         <->  spotify.rs   ->  view.rs (View)  ->
    GitHub           ->  update.rs   /                       \  the menu (tray.rs)
```

### Rust: `src-tauri/src`

Start with `main.rs`, then follow a message from Spotify to the controller: `media.rs`,
`spotify.rs`, `link.rs`. Then a click in the window: `commands.rs`, `spotify.rs`, `view.rs`.

| File | Job | Worth learning from it |
|---|---|---|
| `main.rs` | connects the parts | threads that talk through channels |
| `messages.rs` | what the program and the controller say to each other | enums with data, JSON written by the compiler |
| `view.rs` | everything the window and the menu show, in one place | a lock (`Arc<Mutex>`) and how it could end in a deadlock |
| `commands.rs` | what the window can ask for | Rust functions that JavaScript calls |
| `mirror.rs` | the live picture of the controller's screen | a lock that is held as short as possible |
| `spotify.rs` | the thread that owns everything about Spotify | `match`, one loop for all events |
| `media.rs` | track, cover and buttons, from the media controls of Windows | `Option`, `Result` and `?`, closures |
| `cover.rs` | waits for the cover of a new track | time: `Instant`, `Duration` |
| `volume.rs` | the volume of Spotify in the mixer of Windows | COM and `unsafe`, a trait (`Default`) |
| `sound.rs` | sends the sound of Spotify while the controller listens | an object that Windows calls back, memory that belongs to somebody else |
| `link.rs` | the connection with the controller | errors as values, scoped threads that borrow |
| `hotkey.rs` | two taps on the right Ctrl key | telling a tap from a shortcut, without seeing what is typed |
| `films.rs` | the small films of the savers, on their way to the window | `Arc` and `Mutex` |
| `journal.rs` | shows the journal of the controller in Notepad | files, starting another program |
| `window.rs` | opens the window, closes it, puts it into its corner | one thread instead of a lock; events in the order in which they came |
| `tray.rs` | the icon and the menu | a pure function from data to looks, as in React |
| `autostart.rs` | "Start with Windows" | an iterator as a parameter |
| `settings.rs` | the settings file, also a message to the next version of the program | reading JSON with defaults |
| `update.rs` | looks for newer versions, installs one after a click | one thread that takes orders, `async` next to threads, `From` for errors |
| `announcement.rs` | what a new version says about itself, if it is signed | `?` on an `Option`: every step has to work out |

What the page may do in the window is written down in two places. `capabilities/main.json` lists the
functions of Tauri it may call, and `csp` in `tauri.conf.json` says from where it may load anything:
only from the program itself.

### The window: `src`

Start with `App.tsx`, then `controller.ts`. `npm run dev` opens the window in an ordinary browser with
a pretend controller, for example `http://localhost:5173/#options` or `#available`; the names
of all states are in `src/pretend/controller.ts`.

| File | Job | Worth learning from it |
|---|---|---|
| `main.tsx` | starts the page | |
| `App.tsx` | puts the parts together, gives the window the colour of the knob | CSS: sticky, an animation that follows the scrolling |
| `controller.ts` | the only file that talks to Rust: the View, the commands | union types, listen first and ask second |
| `store.ts` | a value outside of React | `useSyncExternalStore` |
| `useAhead.ts` | shows a choice before the controller has answered | optimistic updates without a library |
| `useThrottled.ts` | sends at most every so many milliseconds, never loses the last value | closures, a ref to the newest function |
| `useJustChanged.ts` | true for a moment after a change | state that follows with a delay |
| `VolumeOverlay.tsx` | the volume over the picture while it changes | a component that watches one value |
| `VolumeRing.tsx` | the ring: drag, wheel, keys | pointer capture, `useEffectEvent`, an accessible slider |
| `ring.ts` | the geometry of the ring | angles without a library |
| `knobColor.ts` | the colour for a volume, as in `colors.py` | relative colours in CSS (`base.css`) |
| `Twin.tsx` | the round glass: the live picture, or a message | a `switch` over all states |
| `NowPlaying.tsx` | the buttons of Spotify, title and artist | a text that walks only if it is too long, in pure CSS |
| `SourceChoice.tsx`, `SpeakerChoice.tsx` | whose music the controller shows, and which Sonos speaker | |
| `Segmented.tsx` | one of a few, side by side | a generic component, real radio buttons |
| `SaverChoice.tsx` | the savers, trying them out | |
| `SaverPreview.tsx` | the small film of a saver | a picture as an address (`data:`) |
| `ControllerOptions.tsx` | what can be adjusted about the controller itself | the shortest component: data in, rows out |
| `OptionRow.tsx` | a control for each kind of option | the interface comes from data, `Extract` |
| `SaverTimes.tsx` | after how much silence | a `<select>` drawn by CSS (`row.css`) |
| `Footer.tsx`, `VersionLine.tsx` | connection, start with Windows, version | |
| `Updates.tsx` | the page of the updates | `<dialog>`: Escape, focus and the page behind it for free |
| `UpdateState.tsx` | where the update is, and the one button that leads on | data for each state first, then one drawing for all of them |
| `Ruler.tsx` | the ticks between two versions, with the progress of the download | SVG that stretches without getting blurred |
| `releases.ts` | what was new in each version, from `CHANGELOG.md` | a text file compiled into the program (`?raw`) |
| `icons.tsx` | the icons | SVG by hand |
| `hideTheBrowser.ts` | no browser menu, no browser keys | |
| `pretend/` | answers instead of Rust in an ordinary browser | `import()` on demand, Python in a browser |

`CHANGELOG.md` is a part of the program, too: the page of the updates shows it. Every version needs a
few lines there about what can be seen or done now.

## How updates stay safe

Every installer is built on the server at home, from the code that was committed there, and signed
there. GitHub only carries the file and tries it on a real Windows. The key for signing never leaves
that server; the program contains the public half of it and accepts nothing without a signature that
fits. That goes for the text "what is new", too: nobody else can write into our window.

**What this protects from.** Somebody who takes over the GitHub account, or GitHub itself, can put
any file there: the program refuses it. The same with a file that was changed on its way, and with
an old version that is offered as a new one, because the version is signed too. What is left to them
is to hide a new version. And nothing is installed without a click.

The code goes one way only, from home to GitHub. Never pull: a stranger's commit could come home with
it, and then we would build and sign it ourselves. If GitHub refuses a push, because there is something
that we do not have, that is an alarm.

**What it does not protect from.**

- Somebody who controls the server at home. The key lies there.
- A bad library. What we compile in may do everything the program may do, and it is signed like our
  own code. We only make it less likely. The lock files name every library with its checksum. None
  that is younger than a week is chosen. Those for the window may not run scripts while they are
  installed; those of Rust may do it while they are compiled, so that happens in a cell without the
  key, the network and the files of the home (`sealed` in `container.sh`). `build.sh` stops at a
  known hole.
- The tools: Node.js, Rust, Tauri and the packages of Debian. We trust their makers.
- The first installation. There is no program yet that could check the signature, so that file is
  only as safe as GitHub. Whoever wants to be sure takes it from `build/` on the server.

## Change it

1. `./check.sh` finds errors in the Rust half without Windows, `./check.sh clippy` also gives
   advice. `./check.sh ui` does it for the window.
2. Raise `version` in `src-tauri/Cargo.toml`, write into `CHANGELOG.md` what is new, commit.
3. `./build.sh` makes the installer from this commit, which takes about six minutes, and hands it
   to GitHub. There a real Windows installs it as an update of the version
   before, starts it and presses the hotkey. Some minutes later the photograph
   of that screen lies in `build/window.png`: look at it.
4. `./release.sh` checks everything and shows what has changed since the last version: the commits,
   the libraries, the text for the window. Read it, because a signature cannot be taken back.
5. `./release.sh 0.2.0` signs the same file and offers it, and the controller tells the program to look
   at once. Without the controller it finds the new version within six hours. It installs it after a
   click.

| File | Job |
|---|---|
| `setup.sh` | makes one folder with Node.js, Rust and all their libraries; delete it and nothing is left |
| `.nvmrc`, `rust-toolchain.toml` | the versions of Node.js and Rust, for `setup.sh` and for any other computer |
| `.npmrc`, `src-tauri/.cargo/config.toml` | the rules for choosing libraries |
| `src-tauri/icons/` | the drawings (SVG), and what Windows wants of them; the small one is a drawing of its own |
| `src-tauri/installer.nsh` | what the installer does besides the usual: the name that people see |
| `container.sh` | where `check.sh` and `build.sh` work: a Linux container at home, and in it the cell for the code of others |
| `trial.sh` | waits for the trial on Windows and fetches the photograph |
| `candidate.json` | the installer that is being tried: address and SHA-256 |
| `latest.json` | the installer that is offered: address, what is new, and the two signatures; the program reads it |

The trial itself is written down in [try-installer.yml](../.github/workflows/try-installer.yml).

On another computer with Linux: `./setup.sh ~/sonosc-dev`, then `source ~/sonosc-dev/env`. On
Windows: Node.js in the version of `.nvmrc`, and [Rust](https://rustup.rs). Then `npm ci` and
`npx tauri dev`: the program starts, and a change in `src` is in the window at once.
