//! Everything the window and the menu show, in one place.
//!
//! ```text
//!     link.rs, spotify.rs, update.rs  ->  View  ->  the window (React) and the menu
//! ```
//!
//! The parts of the program only say what is new. Nobody has to remember to tell the window and the
//! menu too: both are drawn from the whole `View`, again and again. React works in the same way.
//!
//! Several threads change the `View`, so there is a lock around it, with one rule: whoever holds it
//! does not wait for anything. Drawing does wait, for the main thread, where Windows wants all
//! windows and menus to be. So `change` only puts the new `View` into a channel, and a thread of its
//! own draws it. Drawing under the lock would end in a deadlock: we wait for the main thread, and
//! the main thread, busy with a question from the window, waits for the lock.

use std::sync::mpsc::{self, Receiver, Sender};
use std::sync::{Arc, Mutex};
use std::thread;

use serde::{Deserialize, Serialize};
use tauri::{AppHandle, Emitter};

use crate::messages::{Savers, Screen};
use crate::tray::Tray;

/// The window gets it as JSON. `src/controller.ts` has the same in TypeScript.
#[derive(Serialize, Clone, PartialEq)]
pub struct View {
    pub version: String,
    /// It is here and not in React because the menu opens the page of the updates too.
    pub page: Page,
    pub link: Link,
    /// `None`: not connected.
    pub screen: Option<Screen>,
    /// `None`: not connected, or a controller from the time before the savers.
    pub savers: Option<Savers>,
    /// `None`: Spotify is closed.
    pub spotify: Option<Spotify>,
    pub update: Update,
    /// The version before this one, right after an update, until the window is closed.
    pub updated_from: Option<String>,
    /// "Start with Windows".
    pub autostart: bool,
}

/// What the window is open on.
#[derive(Serialize, Deserialize, Clone, Copy, PartialEq)]
#[serde(rename_all = "snake_case")]
pub enum Page {
    Main,
    Updates,
}

/// The connection with the controller: `{"state": "lost", "why": "..."}`.
#[derive(Serialize, Clone, PartialEq)]
#[serde(tag = "state", rename_all = "snake_case")]
pub enum Link {
    Looking,
    /// Somebody has to turn the knob.
    Permission,
    Connected,
    Refused,
    Lost {
        why: String,
    },
}

#[derive(Serialize, Clone, PartialEq)]
pub struct Spotify {
    pub playing: bool,
    pub title: String,
    pub artist: String,
    /// `None`: it made no sound yet.
    pub volume: Option<i32>,
    pub muted: bool,
}

#[derive(Serialize, Clone, PartialEq)]
#[serde(tag = "state", rename_all = "snake_case")]
pub enum Update {
    Idle,
    /// Somebody asked for it. What the program does by itself is not shown, only what it finds.
    Checking,
    /// The times are the time of day, "21:05".
    Latest {
        checked_at: String,
    },
    /// It waits for a click. `notes` says what is new in it, one line for each thing.
    Available {
        version: String,
        notes: String,
        checked_at: String,
    },
    Downloading {
        version: String,
        notes: String,
        percent: u64,
    },
    Installing {
        version: String,
        notes: String,
    },
    Failed {
        checked_at: String,
        /// The first line is in plain words, a second one with the details may follow.
        why: String,
        /// What was to be installed, `None`: we only looked for something new.
        version: Option<String>,
    },
}

impl Update {
    /// While this is true, no click on a button about updates counts.
    pub fn is_busy(&self) -> bool {
        matches!(self, Update::Checking | Update::Downloading { .. } | Update::Installing { .. })
    }

    /// The version that is newer than ours, if we know of one.
    pub fn newer(&self) -> Option<&str> {
        match self {
            Update::Available { version, .. }
            | Update::Downloading { version, .. }
            | Update::Installing { version, .. } => Some(version),
            Update::Failed { version, .. } => version.as_deref(),
            Update::Idle | Update::Checking | Update::Latest { .. } => None,
        }
    }
}

/// Cloning it is cheap: all copies are about the same `View`.
#[derive(Clone)]
pub struct Ui {
    view: Arc<Mutex<View>>,
    news: Sender<View>,
}

impl Ui {
    /// Also returns the other end of the channel, for `draw`.
    pub fn new(version: String, autostart: bool) -> (Self, Receiver<View>) {
        let view = View {
            version,
            page: Page::Main,
            link: Link::Looking,
            screen: None,
            savers: None,
            spotify: None,
            update: Update::Idle,
            updated_from: None,
            autostart,
        };
        let (news, to_draw) = mpsc::channel();
        let _ = news.send(view.clone()); // the first picture
        (Ui { view: Arc::new(Mutex::new(view)), news }, to_draw)
    }

    /// The only way to change something: `ui.change(|view| view.link = Link::Connected)`.
    /// Returns what `edit` returns, for a change that depends on what is true at that moment.
    pub fn change<T>(&self, edit: impl FnOnce(&mut View) -> T) -> T {
        // `lock` fails only if another thread panicked while it held the lock.
        let mut view = self.view.lock().unwrap();
        let before = view.clone();
        let answer = edit(&mut view);
        if *view != before {
            // Still under the lock: so the order in the channel is the order of the changes.
            let _ = self.news.send(view.clone());
        }
        answer
    }

    pub fn view(&self) -> View {
        self.view.lock().unwrap().clone()
    }
}

/// Draws the menu and tells the window, after every change.
pub fn draw(app: AppHandle, to_draw: Receiver<View>, mut tray: Tray) {
    thread::spawn(move || {
        for view in &to_draw {
            // While we drew, more may have changed. Only the last one is worth drawing.
            let view = to_draw.try_iter().last().unwrap_or(view);
            let _ = app.emit("view", &view); // nobody hears it while the window is closed
            tray.draw(&view);
        }
    });
}
