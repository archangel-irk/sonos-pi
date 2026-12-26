//! The journal of the controller: what its program has printed lately. Notepad shows it, there one can
//! search and copy.

use std::fs;
use std::io::{ErrorKind, Result};
use std::process::Command;

use tauri::{AppHandle, Manager};

pub fn show(app: &AppHandle, text: &str) -> Result<()> {
    let folder = app.path().app_log_dir().map_err(|_| ErrorKind::NotFound)?;
    fs::create_dir_all(&folder)?;
    let file = folder.join("controller.txt");
    fs::write(&file, text)?;
    Command::new("notepad.exe").arg(file).spawn()?;
    Ok(())
}
