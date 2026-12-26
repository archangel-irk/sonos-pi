//! The small films of the savers, for the window. The controller sends them after hello, so a new saver
//! needs no new version of this program.
//!
//! They are large and never change, so they are not a part of the `View`, which is sent again and again.

use std::collections::HashMap;
use std::sync::{Arc, Mutex};

use tauri::{AppHandle, Emitter};

/// By the id of the saver: a WebP in base64.
pub type Films = HashMap<String, String>;

/// Cloning it is cheap: all copies are about the same films.
#[derive(Clone)]
pub struct Cinema {
    app: AppHandle,
    films: Arc<Mutex<Films>>,
}

impl Cinema {
    pub fn new(app: AppHandle) -> Self {
        Cinema { app, films: Arc::default() }
    }

    pub fn set(&self, films: Films) {
        *self.films.lock().unwrap() = films.clone();
        let _ = self.app.emit("films", films);
    }

    pub fn films(&self) -> Films {
        self.films.lock().unwrap().clone()
    }
}
