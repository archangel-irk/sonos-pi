//! The icon next to the clock and its menu. For now this is the whole interface of the program.

use std::sync::mpsc::{Sender, SyncSender};

use tauri::menu::{CheckMenuItem, Menu, MenuItem, PredefinedMenuItem};
use tauri::tray::{TrayIcon, TrayIconBuilder};
use tauri::{App, AppHandle, Wry, include_image};
use tauri_plugin_autostart::ManagerExt;

use crate::messages::{Source, ToController};
use crate::update;

/// A source, its name inside the program, its text in the menu.
const SOURCES: [(Source, &str, &str); 3] = [
    (Source::Auto, "auto", "On the screen: what was started last"),
    (Source::Pc, "pc", "On the screen: Spotify on this PC"),
    (Source::Sonos, "sonos", "On the screen: Sonos"),
];

/// Cloning it is cheap: all copies are about the same icon.
#[derive(Clone)]
pub struct Tray {
    icon: TrayIcon,
    status: MenuItem<Wry>,
    connect: MenuItem<Wry>,
    update: MenuItem<Wry>,
    sources: Vec<(Source, CheckMenuItem<Wry>)>,
}

impl Tray {
    pub fn new(
        app: &App,
        controller: SyncSender<ToController>,
        connect_now: Sender<()>,
    ) -> tauri::Result<Self> {
        let nothing = None::<&str>; // no keyboard shortcut
        let status = MenuItem::with_id(app, "status", "Looking for the controller", false, nothing)?;
        let connect = MenuItem::with_id(app, "connect", "Connect now", true, nothing)?;
        let mut sources = Vec::new();
        for (source, id, text) in SOURCES {
            sources.push((source, CheckMenuItem::with_id(app, id, text, false, false, nothing)?));
        }
        let starts_with_windows = app.autolaunch().is_enabled().unwrap_or(false);
        let autostart = CheckMenuItem::with_id(
            app,
            "autostart",
            "Start with Windows",
            true,
            starts_with_windows,
            nothing,
        )?;
        let version = format!("Version {}. Check for a new one", app.package_info().version);
        let update = MenuItem::with_id(app, "update", version, true, nothing)?;
        let quit = MenuItem::with_id(app, "quit", "Quit", true, nothing)?;

        let line = PredefinedMenuItem::separator(app)?;
        let menu = Menu::with_items(app, &[&status, &connect, &line])?;
        for (_, item) in &sources {
            menu.append(item)?;
        }
        menu.append_items(&[&line, &autostart, &update, &quit])?;

        let icon = TrayIconBuilder::with_id("main")
            .icon(include_image!("icons/tray-off.png"))
            .tooltip("Sonosc")
            .menu(&menu)
            .show_menu_on_left_click(true)
            .build(app)?;

        let tray = Tray { icon, status, connect, update, sources };
        let for_clicks = tray.clone();
        tray.icon.on_menu_event(move |app, event| match event.id.as_ref() {
            "connect" => {
                let _ = connect_now.send(());
            }
            "autostart" => switch_autostart(app, &autostart),
            "update" => update::check_now(app.clone(), for_clicks.clone(), controller.clone()),
            "quit" => app.exit(0),
            id => {
                if let Some((source, _, _)) = SOURCES.iter().find(|(_, name, _)| *name == id) {
                    let _ = controller.try_send(ToController::Show { source: *source });
                }
            }
        });
        Ok(tray)
    }

    pub fn connected(&self) {
        self.set_status("Connected to the controller");
        let _ = self.connect.set_enabled(false);
        let _ = self.icon.set_icon(Some(include_image!("icons/tray-on.png")));
    }

    pub fn waiting_for_permission(&self) {
        self.set_status("Turn the knob to the right to allow this PC");
    }

    pub fn not_connected(&self, why: &str) {
        self.set_status(&format!("No controller: {why}"));
        let _ = self.connect.set_enabled(true);
        let _ = self.icon.set_icon(Some(include_image!("icons/tray-off.png")));
        for (_, item) in &self.sources {
            let _ = item.set_enabled(false);
        }
    }

    /// The controller decides what is on its screen, the menu only repeats it.
    pub fn screen(&self, shown: Source, manual: bool, online: &[Source]) {
        let chosen = if manual { shown } else { Source::Auto };
        for ((source, item), (_, _, text)) in self.sources.iter().zip(SOURCES) {
            let is_there = *source == Source::Auto || online.contains(source);
            let _ = item.set_checked(*source == chosen);
            let _ = item.set_enabled(is_there);
            let _ = item.set_text(if is_there { text.to_string() } else { format!("{text} (it is off)") });
        }
    }

    pub fn set_update(&self, text: &str) {
        let _ = self.update.set_text(text);
    }

    fn set_status(&self, text: &str) {
        let _ = self.status.set_text(text);
        let _ = self.icon.set_tooltip(Some(format!("Sonosc: {text}")));
    }
}

fn switch_autostart(app: &AppHandle, item: &CheckMenuItem<Wry>) {
    let autostart = app.autolaunch();
    let _ = if autostart.is_enabled().unwrap_or(false) { autostart.disable() } else { autostart.enable() };
    // Show what is true, not what was clicked.
    let _ = item.set_checked(autostart.is_enabled().unwrap_or(false));
}
