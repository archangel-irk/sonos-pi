# Sonosc for Windows

A small program that sits next to the clock. It tells the controller what Spotify plays on this PC
(the cover, the volume, playing or paused) and changes the volume of Spotify when the knob is
turned. It is written in Rust with [Tauri](https://tauri.app); a window comes later.

## Install

Download `Sonosc_..._x64-setup.exe` from the
[releases](https://github.com/archangel-irk/sonos-pi/releases) and run it. Windows does not know the
author and warns: "More info", then "Run anyway". It needs no administrator.

At the first start the name of the PC appears on the controller: turn the knob to the right. New
versions install themselves.

If the controller is not found, write its IP address into
`%APPDATA%\io.github.archangel-irk.sonosc\settings.json`: `{ "controller": "192.0.2.10" }`

## How the code is laid out

Everything is in `src-tauri/src`. Start with `main.rs`, then follow a message from Spotify to the
controller: `media.rs`, `spotify.rs`, `link.rs`.

| File | Job | Worth learning from it |
|---|---|---|
| `main.rs` | connects the parts | threads that talk through channels |
| `messages.rs` | what the program and the controller say to each other | enums with data, JSON written by the compiler |
| `spotify.rs` | the thread that owns everything about Spotify | `match`, one loop for all events |
| `media.rs` | track and cover, from the media controls of Windows | `Option`, `Result` and `?`, closures |
| `cover.rs` | waits for the cover of a new track | time: `Instant`, `Duration` |
| `volume.rs` | the volume of Spotify in the mixer of Windows | COM and `unsafe`, a trait (`Default`) |
| `link.rs` | the connection with the controller | errors as values, scoped threads that borrow |
| `settings.rs` | the settings file | reading JSON with defaults |
| `tray.rs` | the icon and the menu | shared handles, `Clone` |
| `update.rs` | the program updates itself | `async` next to threads |

## Change it

1. `./check.sh` finds errors without Windows, `./check.sh clippy` also gives advice.
2. Raise `version` in `src-tauri/Cargo.toml`, commit, push. GitHub builds the installer.
3. `WAIT_MINUTES=20 ./release.sh` signs it and offers it; the program takes it within six hours, or
   at once from its menu.
