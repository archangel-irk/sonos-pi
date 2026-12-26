//! The icon next to the clock and its menu.
//!
//! The menu has no memory of its own: `Look` says how it looks for a `View`, and `draw` puts that
//! on the screen. A click only passes the wish on, the answer comes back as another `View`.

use tauri::menu::{CheckMenuItem, Menu, MenuItem, PredefinedMenuItem};
use tauri::tray::{MouseButton, MouseButtonState, TrayIcon, TrayIconBuilder, TrayIconEvent};
use tauri::{App, AppHandle, Manager, Wry, include_image};

use crate::messages::Source;
use crate::view::{Link, Ui, Update, View};
use crate::{NAME, commands, window};

const ID: &str = "main";

/// The sources of music and their names inside the program.
const SOURCES: [(Source, &str); 3] = [(Source::Auto, "auto"), (Source::Pc, "pc"), (Source::Sonos, "sonos")];

pub struct Tray {
    icon: TrayIcon,
    /// One line for two things: the state of the connection, and a click to connect when it is lost.
    link: MenuItem<Wry>,
    sources: Vec<CheckMenuItem<Wry>>,
    autostart: CheckMenuItem<Wry>,
    version: MenuItem<Wry>,
    update: MenuItem<Wry>,
    drawn: Option<Look>,
}

impl Tray {
    /// Without texts: the first `draw` comes at once.
    pub fn new(app: &App) -> tauri::Result<Self> {
        let nothing = None::<&str>; // no keyboard shortcut
        let open = MenuItem::with_id(app, "open", format!("Open {NAME}"), true, nothing)?;
        let link = MenuItem::with_id(app, "connect", "", false, nothing)?;
        let shows = MenuItem::with_id(app, "shows", "Controller shows:", false, nothing)?;
        let mut sources = Vec::new();
        for (_, id) in SOURCES {
            sources.push(CheckMenuItem::with_id(app, id, "", false, false, nothing)?);
        }
        let autostart = CheckMenuItem::with_id(app, "autostart", "Start with Windows", true, false, nothing)?;
        let version = MenuItem::with_id(app, "version", "", false, nothing)?;
        let update = MenuItem::with_id(app, "update", "", true, nothing)?;
        let quit = MenuItem::with_id(app, "quit", "Quit", true, nothing)?;

        let line = || PredefinedMenuItem::separator(app);
        let menu = Menu::with_items(app, &[&open, &line()?, &link, &line()?, &shows])?;
        for item in &sources {
            menu.append(item)?;
        }
        menu.append_items(&[&line()?, &autostart, &line()?, &version, &update, &line()?, &quit])?;

        // Windows ticks an item when it is clicked. Take that back: a tick says what is true, and
        // that is known only when the answer comes, or when the `View` stays as it is.
        let mut with_tick = sources.clone();
        with_tick.push(autostart.clone());

        let icon = TrayIconBuilder::with_id(ID)
            .icon(include_image!("icons/tray-off.png"))
            .tooltip(NAME)
            .menu(&menu)
            .show_menu_on_left_click(false)
            .on_menu_event(move |app, event| {
                if let Some(item) = with_tick.iter().find(|item| *item.id() == event.id) {
                    let _ = item.set_checked(!item.is_checked().unwrap_or(false));
                }
                clicked(app, event.id.as_ref());
            })
            .on_tray_icon_event(|icon, event| {
                if let TrayIconEvent::Click {
                    button: MouseButton::Left,
                    button_state: MouseButtonState::Up,
                    ..
                } = event
                {
                    icon.app_handle().state::<window::Handle>().click();
                }
            })
            .build(app)?;
        Ok(Tray { icon, link, sources, autostart, version, update, drawn: None })
    }

    /// Only if something about the menu is new: the `View` also changes with every step of the
    /// volume, and Windows would redraw the icon each time.
    pub fn draw(&mut self, view: &View) {
        let look = Look::of(view);
        if self.drawn.as_ref() == Some(&look) {
            return;
        }
        // An error: the program is ending, or Windows has no taskbar at the moment, as after a crash of
        // the Explorer. Then the next change tries again.
        if self.put_on_screen(&look).is_ok() {
            self.drawn = Some(look);
        }
    }

    fn put_on_screen(&self, look: &Look) -> tauri::Result<()> {
        self.icon.set_icon(Some(if look.is_connected {
            include_image!("icons/tray-on.png")
        } else {
            include_image!("icons/tray-off.png")
        }))?;
        self.icon.set_tooltip(Some(format!("{NAME}: {}", look.link)))?;
        self.link.set_text(&look.link)?;
        self.link.set_enabled(look.can_connect)?;
        for (item, line) in self.sources.iter().zip(&look.sources) {
            item.set_text(&line.text)?;
            item.set_enabled(line.is_there)?;
            item.set_checked(line.is_chosen)?;
        }
        self.autostart.set_checked(look.autostart)?;
        self.version.set_text(&look.version)?;
        self.update.set_text(&look.update)
    }
}

/// An icon that is hidden comes back, one that is destroyed does not.
pub fn set_visible(app: &AppHandle, visible: bool) {
    if let Some(icon) = app.tray_by_id(ID) {
        let _ = icon.set_visible(visible);
    }
}

fn clicked(app: &AppHandle, id: &str) {
    match id {
        "open" => app.state::<window::Handle>().open(),
        "connect" => commands::connect_now(app.state()),
        "autostart" => {
            let ui = app.state::<Ui>();
            commands::set_autostart(!ui.view().autostart, app.clone(), ui);
        }
        "update" => {
            // Windows closes the menu with every click, so what happens now is seen in the window.
            app.state::<window::Handle>().open_updates();
            // To install needs a click on the button there. A version that waits needs no new check.
            if app.state::<Ui>().view().update.newer().is_none() {
                commands::check_for_updates(app.state());
            }
        }
        "quit" => app.exit(0),
        _ => {
            if let Some((source, _)) = SOURCES.iter().find(|(_, name)| *name == id) {
                commands::show(*source, app.state());
            }
        }
    }
}

/// Everything about the menu that can change.
#[derive(PartialEq)]
struct Look {
    is_connected: bool,
    link: String,
    can_connect: bool,
    /// In the order of `SOURCES`.
    sources: [SourceLine; 3],
    autostart: bool,
    version: String,
    update: String,
}

#[derive(PartialEq)]
struct SourceLine {
    text: String,
    is_there: bool,
    is_chosen: bool,
}

impl Look {
    fn of(view: &View) -> Self {
        let (link, can_connect) = match &view.link {
            Link::Looking => ("Looking for the controller".into(), false),
            Link::Permission => ("Turn the knob to the right to allow this PC".into(), false),
            Link::Connected => ("Connected to the controller".into(), false),
            Link::Refused => ("Not allowed by the controller. Connect now".into(), true),
            // The window says why. Here a long line would make the menu wide, and Windows leaves it so.
            Link::Lost { .. } => ("No controller. Connect now".into(), true),
        };
        let update = match &view.update {
            Update::Idle => String::new(),
            Update::Checking => ": looking for a newer one".into(),
            Update::Latest { checked_at } => format!(": the latest, checked at {checked_at}"),
            Update::Available { version, .. } => format!(": {version} is waiting"),
            Update::Downloading { version, percent, .. } => format!(": downloading {version}, {percent} %"),
            Update::Installing { version, .. } => format!(": installing {version}"),
            Update::Failed { version: Some(version), .. } => format!(": {version} was not installed"),
            Update::Failed { checked_at, .. } => format!(": the check at {checked_at} failed"),
        };
        Look {
            is_connected: view.link == Link::Connected,
            link,
            can_connect,
            sources: SOURCES.map(|(source, _)| SourceLine::of(source, view)),
            autostart: view.autostart,
            version: format!("Version {}{update}", view.version),
            update: match view.update.newer() {
                Some(version) => format!("Update to {version}"),
                None => "Check for updates".into(),
            },
        }
    }
}

impl SourceLine {
    /// The controller decides what is on its screen, the menu only repeats it.
    fn of(source: Source, view: &View) -> Self {
        let screen = view.screen.as_ref();
        let name = match source {
            Source::Auto => "Auto (what was started last)",
            Source::Pc => "Spotify on this PC",
            Source::Sonos => screen
                .map(|screen| screen.speaker.as_str())
                .filter(|name| !name.is_empty())
                .unwrap_or("Sonos"),
        };
        let is_there = screen.is_some_and(|screen| source == Source::Auto || screen.online.contains(&source));
        let is_chosen =
            screen.is_some_and(|screen| source == if screen.manual { screen.source } else { Source::Auto });
        // Without a controller nobody knows what is off.
        let text = if is_there || screen.is_none() { name.into() } else { format!("{name} (off)") };
        SourceLine { text, is_there, is_chosen }
    }
}
