//! The program starts here. This file only connects the parts:
//!
//! ```text
//!     Spotify  ->  spotify.rs  ->  link.rs  ->  the controller
//!     its sound -> sound.rs    ->  link.rs  ->  the controller
//!     the knob ->  link.rs     ->  spotify.rs  ->  Spotify
//!     a click  ->  tray.rs, commands.rs  ->  one of them
//!     the right Ctrl key, twice  ->  hotkey.rs  ->  window.rs
//!     anything new  ->  view.rs  ->  the window and the menu
//! ```
//!
//! Most arrows between two files are channels: one thread puts messages in, another takes them out.
//! So no two threads touch the same data. What more than one of them needs, `view.rs` guards.

// A program for Windows normally opens a black console window too. Not in the released version.
#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

mod announcement;
mod autostart;
mod commands;
mod cover;
mod films;
mod hotkey;
mod journal;
mod link;
mod media;
mod messages;
mod mirror;
mod settings;
mod sound;
mod spotify;
mod tray;
mod update;
mod view;
mod volume;
mod window;

use std::sync::mpsc;

use tauri::{App, Manager, RunEvent};

use crate::update::Start;

/// What people read. The files, the folder and the identifier keep the first name of the program, see
/// `installer.nsh`.
const NAME: &str = "Sonos Controller";

/// Messages that may wait for the controller. When it is away the rest is thrown away: after a new
/// connection everything is sent again.
const OUTBOX_SIZE: usize = 16;

fn main() {
    tauri::Builder::default()
        // Must be the first one: a second copy of the program ends here, and the first one hears of it.
        .plugin(tauri_plugin_single_instance::init(|app, arguments, _| {
            if !autostart::is_quiet(arguments.into_iter())
                && let Some(window) = app.try_state::<window::Handle>()
            {
                window.open();
            }
        }))
        .plugin(tauri_plugin_autostart::Builder::new().arg(autostart::QUIET).build())
        .plugin(tauri_plugin_updater::Builder::new().build())
        .invoke_handler(tauri::generate_handler![
            commands::get_view,
            commands::get_mirror,
            commands::get_films,
            commands::open_page,
            commands::show,
            commands::pin_speaker,
            commands::set_savers,
            commands::try_out,
            commands::set_volume,
            commands::play_pause,
            commands::next_track,
            commands::previous_track,
            commands::connect_now,
            commands::check_for_updates,
            commands::install_update,
            commands::set_autostart,
        ])
        .setup(|app| Ok(set_up(app)?))
        .build(tauri::generate_context!())
        .expect("Tauri did not start")
        .run(|app, event| match event {
            // The last window was closed. The program goes on next to the clock. "Quit" comes
            // here too, but with a code.
            RunEvent::ExitRequested { code: None, api, .. } => api.prevent_exit(),
            // Windows forgets the icon of a program that is gone only when the mouse goes there.
            RunEvent::Exit => tray::set_visible(app, false),
            _ => {}
        });
}

/// Makes the parts and gives each of them its ends of the channels.
fn set_up(app: &App) -> tauri::Result<()> {
    let handle = app.handle();
    let start = update::how_started(handle);
    autostart::repair(handle);

    let (to_controller, outbox) = mpsc::sync_channel(OUTBOX_SIZE);
    let (to_spotify, commands) = mpsc::channel();
    let (connect_now, asked_to_connect) = mpsc::channel();
    let (listen, asked_for_sound) = mpsc::channel();
    let (ui, to_draw) = view::Ui::new(app.package_info().version.to_string(), autostart::is_on(handle));
    let mirror = mirror::Mirror::new(handle.clone(), to_controller.clone());
    let cinema = films::Cinema::new(handle.clone());
    let window = window::Handle::new(handle.clone(), ui.clone(), mirror.clone());

    // For the clicks in the menu and in the window, see commands.rs.
    app.manage(to_controller.clone());
    app.manage(to_spotify.clone());
    app.manage(link::ConnectNow(connect_now));
    app.manage(ui.clone());
    app.manage(mirror.clone());
    app.manage(cinema.clone());
    app.manage(window.clone());
    app.manage(update::start(handle.clone(), ui.clone(), &start));

    view::draw(handle.clone(), to_draw, tray::Tray::new(app)?);
    spotify::start(ui.clone(), commands, to_controller.clone());
    sound::start(asked_for_sound, to_controller.clone());
    let parts = link::Parts {
        app: handle.clone(),
        ui,
        mirror,
        cinema,
        spotify: to_spotify,
        listen,
        controller: to_controller,
    };
    link::start(parts, outbox, asked_to_connect);
    hotkey::start(window.clone());

    let is_quiet = autostart::is_quiet(std::env::args());
    match start {
        // The window was closed for the update. Whoever clicked there wants to see how it ended.
        Start::Updated { window_was_open: true, .. } => window.open_updates(),
        Start::UpdateFailed { .. } if !is_quiet => window.open_updates(),
        Start::Normal if !is_quiet => window.open(),
        _ => {}
    }
    Ok(())
}
