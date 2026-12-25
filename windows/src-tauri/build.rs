//! Runs before the program is compiled: Tauri puts the icon and the version into the .exe.

fn main() {
    tauri_build::build()
}
