//! The program updates itself: it reads `latest.json` from GitHub, and when a newer version is
//! there, downloads its installer and runs it. The installer must be signed with our key; the
//! public half of that key is in `tauri.conf.json`, so nobody else can send us a program.

use std::sync::mpsc::SyncSender;
use std::thread;
use std::time::Duration;

use tauri::AppHandle;
use tauri_plugin_updater::{Result, UpdaterExt};
use windows::Win32::System::SystemInformation::GetLocalTime;

use crate::messages::ToController;
use crate::tray::Tray;

const CHECK_EVERY: Duration = Duration::from_secs(6 * 60 * 60);

pub fn start(app: AppHandle, tray: Tray, log: SyncSender<ToController>) {
    thread::spawn(move || {
        loop {
            check(&app, &tray, &log);
            thread::sleep(CHECK_EVERY);
        }
    });
}

/// From the menu. A thread of its own: a click must not freeze the menu.
pub fn check_now(app: AppHandle, tray: Tray, log: SyncSender<ToController>) {
    thread::spawn(move || check(&app, &tray, &log));
}

fn check(app: &AppHandle, tray: &Tray, log: &SyncSender<ToController>) {
    tray.set_update("checking for a new one", true);
    // The updater is written with `async`; a thread that has nothing else to do can simply wait.
    match tauri::async_runtime::block_on(install_newer(app, tray)) {
        Ok(()) => tray.set_update(&format!("the latest, checked at {}", clock()), false),
        Err(error) => {
            tray.set_update(&format!("the check at {} failed", clock()), false);
            let _ = log.try_send(ToController::Log { text: format!("Update: {error}") });
        }
    }
}

/// When there is a newer version this does not return: the installer ends the program, replaces it
/// and starts it again.
async fn install_newer(app: &AppHandle, tray: &Tray) -> Result<()> {
    let Some(update) = app.updater()?.check().await? else {
        return Ok(());
    };
    let new = update.version.clone();
    let mut loaded = 0;
    let mut told = 0;
    let on_piece = |length: usize, whole: Option<u64>| {
        loaded += length as u64;
        let percent = loaded * 100 / whole.unwrap_or(u64::MAX).max(1);
        if percent > told {
            told = percent; // the pieces are small, the menu needs only the whole percents
            tray.set_update(&format!("downloading {new}, {percent} %"), true);
        }
    };
    update.download_and_install(on_piece, || tray.set_update(&format!("installing {new}"), true)).await
}

/// The time of day, "21:05".
fn clock() -> String {
    // SAFETY: Windows only fills in a structure and returns it.
    let now = unsafe { GetLocalTime() };
    format!("{:02}:{:02}", now.wHour, now.wMinute)
}
