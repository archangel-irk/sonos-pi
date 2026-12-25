//! "Start with Windows": an entry in the registry, the same one that the Task Manager shows.

use tauri::AppHandle;
use tauri_plugin_autostart::ManagerExt;

/// Windows starts the program with this word, a person starts it without. So the window does not
/// jump at everybody who switches the PC on.
pub const QUIET: &str = "--quiet";

/// The words behind the name of the program, as in `sonosc.exe --quiet`.
pub fn is_quiet(mut arguments: impl Iterator<Item = String>) -> bool {
    arguments.any(|argument| argument == QUIET)
}

/// `false` also if it was switched off in the Task Manager.
pub fn is_on(app: &AppHandle) -> bool {
    app.autolaunch().is_enabled().unwrap_or(false)
}

/// Returns what is true afterwards, not what was wished.
pub fn set(app: &AppHandle, on: bool) -> bool {
    let autostart = app.autolaunch();
    let _ = if on { autostart.enable() } else { autostart.disable() };
    is_on(app)
}

/// Version 0.1 wrote its entry without `QUIET`. Switching it on once more writes a new one.
pub fn repair(app: &AppHandle) {
    // Not from the build folder of a developer: the installed program would lose its entry.
    if is_on(app) && !cfg!(debug_assertions) {
        set(app, true);
    }
}
