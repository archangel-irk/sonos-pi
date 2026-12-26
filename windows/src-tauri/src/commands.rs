//! What the window can ask for: each function here is called from React with `invoke("show", ...)`.
//!
//! Tauri runs them on the main thread, the one that also draws the window. So they only put a
//! message into a channel and return at once; the answer comes later as a new `View`.
//!
//! `State` is not the state of React: it is a value that `main.rs` gave to Tauri with `manage`, and
//! Tauri finds it by its type. The menu calls the same functions.

use std::sync::mpsc::{Sender, SyncSender};

use serde_json::{Map, Value};
use tauri::{AppHandle, State};

use crate::autostart;
use crate::films::{Cinema, Films};
use crate::link::ConnectNow;
use crate::messages::{Source, ToController};
use crate::mirror::Mirror;
use crate::spotify::{Button, Command};
use crate::update::Updates;
use crate::view::{Page, Ui, View};

type Controller<'a> = State<'a, SyncSender<ToController>>;
type Spotify<'a> = State<'a, Sender<Command>>;

// Nobody looks at the errors of `try_send` and `send`: the program is ending, or too much waits already.
// Without a connection a message waits in vain, `link.rs` throws it away at the next one. The window
// already shows that there is no controller.

#[tauri::command]
pub fn get_view(ui: State<Ui>) -> View {
    ui.view()
}

#[tauri::command]
pub fn get_mirror(mirror: State<Mirror>) -> Option<String> {
    mirror.picture()
}

#[tauri::command]
pub fn get_films(cinema: State<Cinema>) -> Films {
    cinema.films()
}

#[tauri::command]
pub fn open_page(page: Page, ui: State<Ui>) {
    ui.change(|view| view.page = page);
}

#[tauri::command]
pub fn show(source: Source, controller: Controller) {
    let _ = controller.try_send(ToController::Show { source });
}

#[tauri::command]
pub fn pin_speaker(speaker: Option<String>, controller: Controller) {
    let _ = controller.try_send(ToController::Pin { speaker });
}

#[tauri::command]
pub fn set_savers(values: Map<String, Value>, controller: Controller) {
    let _ = controller.try_send(ToController::Settings(values));
}

#[tauri::command]
pub fn try_out(saver: Option<String>, controller: Controller) {
    let _ = controller.try_send(ToController::TryOut { saver });
}

/// JavaScript has only one kind of number, so it may come with a fraction.
#[tauri::command]
pub fn set_volume(volume: f64, spotify: Spotify) {
    let _ = spotify.send(Command::SetVolume(volume.round() as i32));
}

#[tauri::command]
pub fn play_pause(spotify: Spotify) {
    let _ = spotify.send(Command::Press(Button::PlayPause));
}

#[tauri::command]
pub fn next_track(spotify: Spotify) {
    let _ = spotify.send(Command::Press(Button::Next));
}

#[tauri::command]
pub fn previous_track(spotify: Spotify) {
    let _ = spotify.send(Command::Press(Button::Previous));
}

/// Only the menu has these two.
pub fn show_journal(controller: Controller) {
    let _ = controller.try_send(ToController::Journal);
}

pub fn restart_controller(controller: Controller) {
    let _ = controller.try_send(ToController::Restart);
}

#[tauri::command]
pub fn connect_now(link: State<ConnectNow>) {
    link.ask();
}

#[tauri::command]
pub fn check_for_updates(updates: State<Updates>) {
    updates.check();
}

/// `version` is the one that was on the button.
#[tauri::command]
pub fn install_update(version: String, updates: State<Updates>) {
    updates.install(version);
}

#[tauri::command]
pub fn set_autostart(on: bool, app: AppHandle, ui: State<Ui>) {
    // The registry answers at once, there is no need for a thread.
    let is_on = autostart::set(&app, on);
    ui.change(|view| view.autostart = is_on);
}
