//! What the program remembers: `settings.json` in `%APPDATA%\io.github.archangel-irk.sonosc`.

use std::{fs, path::PathBuf};

use serde::{Deserialize, Serialize};
use tauri::{AppHandle, Manager};

#[derive(Serialize, Deserialize)]
#[serde(default)] // a field that is missing in the file gets its default
pub struct Settings {
    /// The name of the controller on the network, or its IP address.
    pub controller: String,
    /// The controller gives it when a person allows this PC. Whoever has it can connect.
    pub token: Option<String>,
}

impl Default for Settings {
    fn default() -> Self {
        // ".local" names are answered by the device itself, no server has to know it.
        Settings { controller: "sonosc.local".into(), token: None }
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

    pub fn save(&self, app: &AppHandle) -> std::io::Result<()> {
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
