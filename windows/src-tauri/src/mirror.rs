//! The live picture of the controller's screen, for the window.
//!
//! It comes up to thirty times a second, so it goes its own way beside `view.rs`: nothing is
//! compared and no menu is drawn. The controller sends pictures only while somebody watches.

use std::sync::mpsc::SyncSender;
use std::sync::{Arc, Mutex};

use tauri::{AppHandle, Emitter};

use crate::messages::ToController;

/// A picture as an address that an `<img>` understands. `None`: the screen is dark.
type Picture = Option<String>;

/// Cloning it is cheap: all copies are about the same mirror.
#[derive(Clone)]
pub struct Mirror {
    app: AppHandle,
    state: Arc<Mutex<State>>,
    controller: SyncSender<ToController>,
}

#[derive(Default)]
struct State {
    is_watched: bool,
    picture: Picture,
}

impl Mirror {
    pub fn new(app: AppHandle, controller: SyncSender<ToController>) -> Self {
        Mirror { app, state: Arc::default(), controller }
    }

    /// The window was opened or closed.
    pub fn watch(&self, on: bool) {
        // Without the old picture: when the window opens again, it is from another time.
        *self.state.lock().unwrap() = State { is_watched: on, picture: None };
        let _ = self.controller.try_send(ToController::Watch { on });
    }

    pub fn is_watched(&self) -> bool {
        self.state.lock().unwrap().is_watched
    }

    /// From the controller: a JPEG in base64.
    pub fn show(&self, image: Option<String>) {
        let picture = image.map(|jpeg| format!("data:image/jpeg;base64,{jpeg}"));
        {
            // The lock ends with these braces: nobody waits for it while the window is told.
            let mut state = self.state.lock().unwrap();
            if !state.is_watched {
                return;
            }
            state.picture = picture.clone();
        }
        let _ = self.app.emit("mirror", picture);
    }

    pub fn picture(&self) -> Picture {
        self.state.lock().unwrap().picture.clone()
    }
}
