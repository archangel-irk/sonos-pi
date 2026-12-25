//! The program starts here. This file only connects the parts:
//!
//! ```text
//!     Spotify  ->  spotify.rs  ->  link.rs  ->  the controller
//!     the knob ->  link.rs     ->  spotify.rs  ->  Spotify
//! ```
//!
//! Each arrow between two files is a channel: one thread puts messages in, another takes them out.
//! So no two threads ever touch the same data, and there is nothing to lock.

// A program for Windows normally opens a black console window too. Not in the released version.
#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

mod cover;
mod link;
mod media;
mod messages;
mod settings;
mod spotify;
mod tray;
mod update;
mod volume;

use std::sync::mpsc;

/// Messages that may wait for the controller. When it is away the rest is thrown away: after a new
/// connection everything is sent again.
const OUTBOX_SIZE: usize = 16;

fn main() {
    tauri::Builder::default()
        // Must be the first one: a second copy of the program ends here.
        .plugin(tauri_plugin_single_instance::init(|_, _, _| {}))
        .plugin(tauri_plugin_autostart::Builder::new().build())
        .plugin(tauri_plugin_updater::Builder::new().build())
        .setup(|app| {
            let (to_controller, outbox) = mpsc::sync_channel(OUTBOX_SIZE);
            let (to_spotify, commands) = mpsc::channel();
            let (connect_now, asked_to_connect) = mpsc::channel();

            let tray = tray::Tray::new(app, to_controller.clone(), connect_now)?;
            update::start(app.handle().clone(), tray.clone(), to_controller.clone());
            spotify::start(commands, to_spotify.clone(), to_controller);
            link::start(app.handle().clone(), tray, outbox, to_spotify, asked_to_connect);
            Ok(())
        })
        .run(tauri::generate_context!())
        .expect("Tauri did not start");
}
