//! What the program remembers: `settings.json` in `%APPDATA%\io.github.archangel-irk.sonosc`.

use std::sync::Mutex;
use std::{fs, path::PathBuf};

use serde::{Deserialize, Serialize};
use tauri::{AppHandle, Manager};

/// Two threads may change the file. Without this one of them could write back what the other one
/// has just replaced.
static ONE_AT_A_TIME: Mutex<()> = Mutex::new(());

#[derive(Serialize, Deserialize)]
#[serde(default)] // a field that is missing in the file gets its default
pub struct Settings {
    /// The name of the controller on the network, or its IP address.
    pub controller: String,
    /// The controller gives it when a person allows this PC. Whoever has it can connect.
    pub token: Option<String>,
    /// Only there while an update is being installed: a message from this program to the next one.
    pub installing: Option<Installing>,
}

/// Two versions of the program share it: one writes it, the next one reads it. So a field that one of
/// them does not know must not make the whole file unreadable, the token is in there too.
#[derive(Serialize, Deserialize, Default)]
#[serde(default)]
pub struct Installing {
    pub version: String,
    /// The version that wrote this.
    pub from: String,
    /// Somebody looked at the window, so the new program opens it again.
    pub window_was_open: bool,
}

impl Default for Settings {
    fn default() -> Self {
        // ".local" names are answered by the device itself, no server has to know it.
        Settings { controller: "sonosc.local".into(), token: None, installing: None }
    }
}

impl Settings {
    /// The first start has no file yet, and a broken file is no reason not to start.
    pub fn load(app: &AppHandle) -> Self {
        file(app)
            .and_then(|path| fs::read_to_string(path).ok())
            .and_then(|text| serde_json::from_str(&text).ok())
            .unwrap_or_default()
    }

    /// `Settings::change(app, |settings| settings.token = None)`
    pub fn change(app: &AppHandle, edit: impl FnOnce(&mut Settings)) -> std::io::Result<()> {
        let _guard = ONE_AT_A_TIME.lock().unwrap(); // until the end of this function
        let mut settings = Settings::load(app);
        edit(&mut settings);
        settings.save(app)
    }

    fn save(&self, app: &AppHandle) -> std::io::Result<()> {
        let path = file(app).ok_or(std::io::ErrorKind::NotFound)?;
        if let Some(folder) = path.parent() {
            fs::create_dir_all(folder)?;
        }
        fs::write(path, serde_json::to_string_pretty(self)?)
    }
}

fn file(app: &AppHandle) -> Option<PathBuf> {
    Some(app.path().app_config_dir().ok()?.join("settings.json"))
}
