//! The icon next to the clock and its menu.

use std::sync::mpsc::{Sender, SyncSender};

use tauri::menu::{CheckMenuItem, Menu, MenuItem, PredefinedMenuItem};
use tauri::tray::{TrayIcon, TrayIconBuilder};
use tauri::{App, AppHandle, Wry, include_image};
use tauri_plugin_autostart::ManagerExt;

use crate::messages::{Source, ToController};
use crate::update;

/// The sources of music and their names inside the program.
const SOURCES: [(Source, &str); 3] = [(Source::Auto, "auto"), (Source::Pc, "pc"), (Source::Sonos, "sonos")];

/// Cloning it is cheap: all copies are about the same icon.
#[derive(Clone)]
pub struct Tray {
    icon: TrayIcon,
    /// One line for two things: the state of the connection, and a click to connect when it is lost.
    link: MenuItem<Wry>,
    sources: Vec<(Source, CheckMenuItem<Wry>)>,
    version: MenuItem<Wry>,
    update: MenuItem<Wry>,
}

impl Tray {
    pub fn new(
        app: &App,
        controller: SyncSender<ToController>,
        connect_now: Sender<()>,
    ) -> tauri::Result<Self> {
        let nothing = None::<&str>; // no keyboard shortcut
        let link = MenuItem::with_id(app, "connect", "Looking for the controller", false, nothing)?;

        let shows = MenuItem::with_id(app, "shows", "Controller shows:", false, nothing)?;
        let mut sources = Vec::new();
        for (source, id) in SOURCES {
            let text = text_of(source, "Sonos", true);
            sources.push((source, CheckMenuItem::with_id(app, id, text, false, false, nothing)?));
        }

        let with_windows = app.autolaunch().is_enabled().unwrap_or(false);
        let autostart =
            CheckMenuItem::with_id(app, "autostart", "Start with Windows", true, with_windows, nothing)?;
        let version = MenuItem::with_id(app, "version", "", false, nothing)?;
        let update = MenuItem::with_id(app, "update", "Check for updates", true, nothing)?;
        let quit = MenuItem::with_id(app, "quit", "Quit", true, nothing)?;

        let line = || PredefinedMenuItem::separator(app);
        let menu = Menu::with_items(app, &[&link, &line()?, &shows])?;
        for (_, item) in &sources {
            menu.append(item)?;
        }
        menu.append_items(&[&line()?, &autostart, &line()?, &version, &update, &line()?, &quit])?;

        let icon = TrayIconBuilder::with_id("main")
            .icon(include_image!("icons/tray-off.png"))
            .tooltip("Sonosc")
            .menu(&menu)
            .show_menu_on_left_click(true)
            .build(app)?;

        let tray = Tray { icon, link, sources, version, update };
        let for_clicks = tray.clone();
        tray.icon.on_menu_event(move |app, event| match event.id.as_ref() {
            "connect" => {
                let _ = connect_now.send(());
            }
            "autostart" => switch_autostart(app, &autostart),
            "update" => update::check_now(app.clone(), for_clicks.clone(), controller.clone()),
            "quit" => app.exit(0),
            id => {
                if let Some((source, _)) = SOURCES.iter().find(|(_, name)| *name == id) {
                    let _ = controller.try_send(ToController::Show { source: *source });
                }
            }
        });
        Ok(tray)
    }

    pub fn connected(&self) {
        self.set_link("Connected to the controller", false);
        let _ = self.icon.set_icon(Some(include_image!("icons/tray-on.png")));
    }

    pub fn waiting_for_permission(&self) {
        self.set_link("Turn the knob to the right to allow this PC", false);
    }

    pub fn not_connected(&self, why: &str) {
        self.set_link(&format!("No controller ({why}). Connect now"), true);
        let _ = self.icon.set_icon(Some(include_image!("icons/tray-off.png")));
        for (_, item) in &self.sources {
            let _ = item.set_enabled(false);
        }
    }

    /// The controller decides what is on its screen, the menu only repeats it.
    pub fn screen(&self, shown: Source, manual: bool, online: &[Source], speaker: &str) {
        let chosen = if manual { shown } else { Source::Auto };
        for (source, item) in &self.sources {
            let is_there = *source == Source::Auto || online.contains(source);
            let _ = item.set_text(text_of(*source, speaker, is_there));
            let _ = item.set_checked(*source == chosen);
            let _ = item.set_enabled(is_there);
        }
    }

    /// `state`: what is known about updates. `is_busy`: a check or an installation is running.
    pub fn set_update(&self, state: &str, is_busy: bool) {
        let version = &self.icon.app_handle().package_info().version;
        let _ = self.version.set_text(format!("Version {version}: {state}"));
        let _ = self.update.set_enabled(!is_busy);
    }

    fn set_link(&self, text: &str, is_a_button: bool) {
        let _ = self.link.set_text(text);
        let _ = self.link.set_enabled(is_a_button);
        let _ = self.icon.set_tooltip(Some(format!("Sonosc: {text}")));
    }
}

fn text_of(source: Source, speaker: &str, is_there: bool) -> String {
    let name = match source {
        Source::Auto => "Auto (what was started last)",
        Source::Pc => "Spotify on this PC",
        Source::Sonos => speaker,
    };
    if is_there { name.into() } else { format!("{name} (off)") }
}

fn switch_autostart(app: &AppHandle, item: &CheckMenuItem<Wry>) {
    let autostart = app.autolaunch();
    let _ = if autostart.is_enabled().unwrap_or(false) { autostart.disable() } else { autostart.enable() };
    // Show what is true, not what was clicked.
    let _ = item.set_checked(autostart.is_enabled().unwrap_or(false));
}
