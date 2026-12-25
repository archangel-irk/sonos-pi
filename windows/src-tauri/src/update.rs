//! The program updates itself: it reads `latest.json` from GitHub, and when a newer version is
//! there, downloads its installer and runs it. The installer must be signed with our key; the
//! public half of that key is in `tauri.conf.json`, so nobody else can send us a program.

use std::sync::mpsc::SyncSender;
use std::thread;
use std::time::Duration;

use tauri::AppHandle;
use tauri_plugin_updater::{Result, UpdaterExt};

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
    let version = &app.package_info().version;
    tray.set_update("Checking for a new version");
    // The updater is written with `async`; a thread that has nothing else to do can simply wait.
    match tauri::async_runtime::block_on(install_newer(app, tray)) {
        Ok(()) => tray.set_update(&format!("Version {version}, the latest. Check again")),
        Err(error) => {
            tray.set_update(&format!("Version {version}, the check failed. Try again"));
            let _ = log.try_send(ToController::Log { text: format!("Update: {error}") });
        }
    }
}

/// When there is a newer version this does not return: the installer ends the program, replaces it
/// and starts it again.
async fn install_newer(app: &AppHandle, tray: &Tray) -> Result<()> {
    if let Some(update) = app.updater()?.check().await? {
        tray.set_update(&format!("Installing version {}", update.version));
        update.download_and_install(|_, _| {}, || {}).await?;
    }
    Ok(())
}
