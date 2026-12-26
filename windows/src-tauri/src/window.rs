//! The window: opens it, closes it, puts it into its corner.
//!
//! It exists only while somebody looks at it. A closed window is destroyed and not hidden, because
//! behind it is a whole browser (WebView2) that would keep some hundred megabytes for nothing.
//!
//! One thread does all of it, in the order in which the clicks came. It must not be the main thread,
//! where Tauri tells us about clicks and commands: a new window waits there for the browser, the
//! browser's answer has to come through the main thread too, and both would wait for ever.

use std::sync::mpsc::{self, Receiver, Sender, SyncSender};
use std::thread;
use std::time::{Duration, Instant};

use tauri::window::Color;
use tauri::{
    AppHandle, Manager, PhysicalPosition, PhysicalSize, Theme, WebviewUrl, WebviewWindow,
    WebviewWindowBuilder, WindowEvent,
};

use crate::NAME;
use crate::messages::ToController;
use crate::mirror::Mirror;
use crate::view::{Page, Ui};

/// The name of the window inside the program, also in `capabilities/main.json`.
const LABEL: &str = "main";

// In logical pixels: Windows makes them larger on a screen with 125 % or 150 %.
const SIZE: (f64, f64) = (400.0, 760.0);
const SMALLEST: (f64, f64) = (380.0, 400.0);
/// Between the window and the edges of the screen.
const MARGIN: f64 = 8.0;

/// `--ground` in `src/base.css`. Without it the window is white until the page is there.
const BACKGROUND: Color = Color(0x20, 0x20, 0x20, 0xff);

/// A click on the icon goes to the taskbar first and takes the focus away from the window. If the
/// window lost it only just now, it was in front when the person aimed at the icon. Long enough for
/// an icon that is behind the little arrow, too.
const JUST_NOW: Duration = Duration::from_secs(2);
/// Two clicks within this time are one double click, which many people do on an icon.
const DOUBLE_CLICK: Duration = Duration::from_millis(500);

enum Event {
    /// Somebody wants to see the window, on whatever page it is.
    Open,
    OpenUpdates,
    /// A click on the icon next to the clock.
    Click(Instant),
    /// See `hotkey.rs`.
    Hotkey(Instant),
    Focus(Instant, bool),
    Closed,
}

/// Cloning it is cheap: all copies are about the same window.
#[derive(Clone)]
pub struct Handle(Sender<Event>);

impl Handle {
    pub fn new(app: AppHandle, ui: Ui, mirror: Mirror) -> Self {
        let (events, received) = mpsc::channel();
        let handle = Handle(events);
        let keeper =
            Keeper { app, ui, mirror, handle: handle.clone(), lost_focus_at: None, clicked_at: None };
        thread::spawn(move || keeper.run(received));
        handle
    }

    pub fn open(&self) {
        let _ = self.0.send(Event::Open);
    }

    /// The same, on the page of the updates.
    pub fn open_updates(&self) {
        let _ = self.0.send(Event::OpenUpdates);
    }

    pub fn click(&self) {
        let _ = self.0.send(Event::Click(Instant::now()));
    }

    pub fn hotkey(&self) {
        let _ = self.0.send(Event::Hotkey(Instant::now()));
    }
}

pub fn is_open(app: &AppHandle) -> bool {
    app.get_webview_window(LABEL).is_some()
}

struct Keeper {
    app: AppHandle,
    ui: Ui,
    mirror: Mirror,
    handle: Handle,
    /// `None`: the window has the focus.
    lost_focus_at: Option<Instant>,
    clicked_at: Option<Instant>,
}

impl Keeper {
    fn run(mut self, events: Receiver<Event>) {
        for event in events {
            match event {
                Event::Open => self.open(),
                Event::OpenUpdates => {
                    self.ui.change(|view| view.page = Page::Updates);
                    self.open();
                }
                Event::Click(now) => self.click(now),
                Event::Hotkey(now) => self.open_or_close(now, Duration::ZERO),
                Event::Focus(_, true) => self.lost_focus_at = None,
                Event::Focus(now, false) => self.lost_focus_at = Some(now),
                Event::Closed => {
                    self.mirror.watch(false);
                    // The next time it is a fresh window.
                    self.ui.change(|view| {
                        view.page = Page::Main;
                        view.updated_from = None;
                    });
                }
            }
        }
    }

    fn click(&mut self, now: Instant) {
        let before = self.clicked_at.replace(now);
        if before.is_some_and(|before| now - before < DOUBLE_CLICK) {
            return;
        }
        self.open_or_close(now, JUST_NOW);
    }

    /// Closes the window if it is in front, or was there until so long ago.
    fn open_or_close(&mut self, now: Instant, until: Duration) {
        match self.app.get_webview_window(LABEL) {
            Some(window) if self.was_in_front(&window, now, until) => {
                let _ = window.destroy();
            }
            _ => self.open(),
        }
    }

    fn was_in_front(&self, window: &WebviewWindow, now: Instant, until: Duration) -> bool {
        !window.is_minimized().unwrap_or(false)
            && self.lost_focus_at.is_none_or(|lost_at| now.saturating_duration_since(lost_at) < until)
    }

    /// Opens the window, or brings it to the front if it is open.
    fn open(&mut self) {
        if let Err(error) = self.try_to_open() {
            let text = format!("Window: {error}");
            let _ = self.app.state::<SyncSender<ToController>>().try_send(ToController::Log { text });
        }
    }

    fn try_to_open(&mut self) -> tauri::Result<()> {
        let window = match self.app.get_webview_window(LABEL) {
            Some(window) => window,
            None => self.create()?,
        };
        window.show()?;
        window.unminimize()?;
        window.set_focus()
    }

    fn create(&mut self) -> tauri::Result<WebviewWindow> {
        let window = WebviewWindowBuilder::new(&self.app, LABEL, WebviewUrl::default())
            .title(NAME)
            .theme(Some(Theme::Dark))
            .background_color(BACKGROUND)
            .inner_size(SIZE.0, SIZE.1)
            .min_inner_size(SMALLEST.0, SMALLEST.1)
            .position(0.0, 0.0) // always a point of the main screen, so its scale is used
            .visible(false) // until it is in its place
            .build()?;

        let events = self.handle.0.clone();
        window.on_window_event(move |event| {
            let _ = match event {
                WindowEvent::Focused(has_it) => events.send(Event::Focus(Instant::now(), *has_it)),
                WindowEvent::Destroyed => events.send(Event::Closed),
                _ => Ok(()),
            };
        });

        self.lost_focus_at = None;
        self.mirror.watch(true);
        let _ = put_into_corner(&window); // better in a wrong place than not at all
        Ok(window)
    }
}

/// The lower right corner of the main screen, above the taskbar: Windows 11 shows the icons of
/// programs only there. On a small screen the window gets lower, and its content scrolls.
fn put_into_corner(window: &WebviewWindow) -> tauri::Result<()> {
    let Some(screen) = window.primary_monitor()? else {
        return Ok(()); // no screen at all: Windows decides
    };
    // From here on in physical pixels, those that the screen really has.
    let scale = |length: f64| (length * screen.scale_factor()).round() as u32;
    let free = screen.work_area(); // the screen without the taskbar
    let (inner, outer) = (window.inner_size()?, window.outer_size()?);
    let (frame_width, frame_height) = (outer.width - inner.width, outer.height - inner.height);

    let width = scale(SIZE.0).min(free.size.width.saturating_sub(2 * scale(MARGIN) + frame_width));
    let height = scale(SIZE.1).min(free.size.height.saturating_sub(2 * scale(MARGIN) + frame_height));
    window.set_size(PhysicalSize::new(width, height))?;

    let right = free.position.x + (free.size.width - scale(MARGIN)) as i32;
    let bottom = free.position.y + (free.size.height - scale(MARGIN)) as i32;
    window.set_position(PhysicalPosition::new(
        right - (width + frame_width) as i32,
        bottom - (height + frame_height) as i32,
    ))
}
