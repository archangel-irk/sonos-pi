//! What the program and the controller say to each other. The other end is `pc.py`.
//!
//! `serde` writes the code that turns these types into JSON and back: `ToController::Ping` becomes
//! `{"type": "ping"}`, and a field becomes a field.

use serde::{Deserialize, Serialize};

#[derive(Serialize)]
#[serde(tag = "type", rename_all = "snake_case")]
pub enum ToController {
    Hello {
        name: String,
        token: Option<String>,
    },
    State(State),
    /// The picture file of the cover in base64, `None`: the track has no cover.
    Cover {
        image: Option<String>,
    },
    Show {
        source: Source,
    },
    /// A line for the journal of the controller: all logs are in one place.
    Log {
        text: String,
    },
    Ping,
}

#[derive(Deserialize)]
#[serde(tag = "type", rename_all = "snake_case")]
pub enum FromController {
    Welcome {
        token: Option<String>,
    },
    Waiting,
    Refused,
    Volume {
        steps: i32,
    },
    Screen {
        source: Source,
        manual: bool,
        online: Vec<Source>,
        /// The name of the Sonos speaker, as in the Sonos app.
        #[serde(default)]
        speaker: String,
    },
    Pong,
    /// A controller that is newer than this program may know more messages.
    #[serde(other)]
    Unknown,
}

/// What Spotify is doing. `PartialEq` allows `==`: only a real change is sent.
#[derive(Serialize, Clone, PartialEq, Default)]
pub struct State {
    pub running: bool,
    pub playing: bool,
    /// 0 to 100, `None`: Spotify made no sound yet, so Windows has no volume for it.
    pub volume: Option<i32>,
    pub muted: bool,
}

#[derive(Serialize, Deserialize, Clone, Copy, PartialEq, Debug)]
#[serde(rename_all = "lowercase")]
pub enum Source {
    /// Not a source but "decide yourself".
    Auto,
    Pc,
    Sonos,
}
