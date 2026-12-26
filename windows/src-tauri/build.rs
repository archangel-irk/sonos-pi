//! Runs before the program is compiled: Tauri puts the icon, the version and the name into the .exe.

fn main() {
    // The name in the Task Manager and among the programs that start with Windows. Tauri would take
    // `productName`, which has to stay "Sonosc", see `installer.nsh`. This changes it only here.
    // SAFETY: there is no other thread yet that could read the environment at the same time.
    unsafe { std::env::set_var("TAURI_CONFIG", r#"{ "productName": "Sonos Controller" }"#) };
    tauri_build::build()
}
