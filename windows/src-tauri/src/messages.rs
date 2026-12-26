//! What the program and the controller say to each other. The other end is `pc.py`.
//!
//! `serde` writes the code that turns these types into JSON and back: `ToController::Ping` becomes
//! `{"type": "ping"}`, and a field becomes a field.

use std::sync::Arc;

use serde::{Deserialize, Serialize};
use serde_json::{Map, Value};

use crate::films::Films;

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
    /// Show only this Sonos speaker, `None`: whichever plays.
    Pin {
        speaker: Option<String>,
    },
    /// Only what is new. A `Map` and not a type of ours, for two reasons: it keeps the difference
    /// between `"saver": null` (no saver) and no "saver" at all (leave it as it is), and the
    /// controller may get new settings without a new version of this program.
    Settings(Map<String, Value>),
    /// Run this saver for a minute, `None`: enough, back to the cover.
    TryOut {
        saver: Option<String>,
    },
    /// Whether somebody looks at the mirror: the window is open.
    Watch {
        on: bool,
    },
    /// What Spotify plays at this moment: 1024 samples in base64, see `sound.rs`.
    Sound {
        samples: String,
        /// Not sent. It goes away together with the message, and `sound.rs` notices.
        #[serde(skip)]
        ticket: Arc<()>,
    },
    /// A line for the journal of the controller: all logs are in one place.
    Log {
        text: String,
    },
    /// Send your journal.
    Journal,
    /// End, and start again.
    Restart,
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
    Screen(Screen),
    Settings(Savers),
    /// The picture that is on the screen now: a JPEG in base64, `None`: the screen is dark.
    Mirror {
        image: Option<String>,
    },
    Films {
        films: Films,
    },
    /// The last lines of its journal, because somebody asked for them.
    Journal {
        text: String,
    },
    /// Whether to send the sound of Spotify, until the connection ends.
    Listen {
        on: bool,
    },
    /// There is a new version of this program.
    LookForUpdate,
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

/// What the controller shows. It goes on to the window as it came.
#[derive(Serialize, Deserialize, Clone, PartialEq)]
pub struct Screen {
    pub source: Source,
    /// A person chose the source, otherwise the controller did.
    pub manual: bool,
    pub online: Vec<Source>,
    /// The name of the Sonos speaker that is shown or would be shown, as in the Sonos app.
    #[serde(default)]
    pub speaker: String,
    /// The names of all speakers that the controller has ever seen.
    #[serde(default)]
    pub speakers: Vec<String>,
    /// The only speaker to show, `None`: whichever plays.
    #[serde(default)]
    pub pinned: Option<String>,
    /// "cover", "saver" or "dark".
    #[serde(default = "cover")]
    pub now: String,
    /// The volume of the source that is shown, `None`: unknown.
    #[serde(default)]
    pub volume: Option<i32>,
    #[serde(default)]
    pub muted: bool,
}

/// A controller from the time before the savers does not say what is on its screen.
fn cover() -> String {
    "cover".into()
}

/// The savers that the controller has, and what is chosen. The times are minutes.
#[derive(Serialize, Deserialize, Clone, PartialEq)]
pub struct Savers {
    pub saver: Option<String>,
    pub saver_after: i32,
    /// 0: never.
    pub dark_after: i32,
    pub savers: Vec<Saver>,
    /// What can be adjusted about the controller itself, in the same form as the options of a saver.
    #[serde(default)]
    pub controller: Vec<Value>,
}

#[derive(Serialize, Deserialize, Clone, PartialEq)]
pub struct Saver {
    pub id: String,
    pub title: String,
    /// Colours, waves, speed: each saver has its own, and only the window knows how to draw them.
    /// `Value` is any JSON: here it only passes through.
    #[serde(default)]
    pub options: Vec<Value>,
}

#[derive(Serialize, Deserialize, Clone, Copy, PartialEq, Debug)]
#[serde(rename_all = "lowercase")]
pub enum Source {
    /// Not a source but "decide yourself".
    Auto,
    Pc,
    Sonos,
}
