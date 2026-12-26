//! One thread that owns everything about Spotify: it reports changes to the controller and to the
//! window, and does what the knob and the buttons say.

use std::sync::mpsc::{Receiver, RecvTimeoutError, SyncSender};
use std::thread;
use std::time::{Duration, Instant};

use windows::Win32::System::Com::{COINIT_MULTITHREADED, CoInitializeEx};
use windows::core::Result;

use crate::cover::Cover;
use crate::media::{Players, Track};
use crate::messages::{State, ToController};
use crate::view::{self, Ui};
use crate::volume::SpotifyVolume;

/// Also the longest delay between a click in Spotify and the screen of the controller.
const LOOK_EVERY: Duration = Duration::from_millis(250);
/// After a button, because Spotify needs a moment to do what it said, and whoever clicked is watching.
/// And while the volume changes: somebody pulls the slider, and the controller should follow smoothly.
const LOOK_CLOSELY_EVERY: Duration = Duration::from_millis(50);
const LOOK_CLOSELY_FOR: Duration = Duration::from_millis(1500);

pub enum Command {
    /// The knob was turned: that many steps more or less.
    Turn(i32),
    /// From the window, 0 to 100.
    SetVolume(i32),
    Press(Button),
    /// A new connection: the controller knows nothing yet.
    ReportAgain,
}

/// The buttons in the window.
#[derive(Clone, Copy, Debug)]
pub enum Button {
    PlayPause,
    Next,
    Previous,
}

pub fn start(ui: Ui, commands: Receiver<Command>, controller: SyncSender<ToController>) {
    thread::spawn(move || {
        loop {
            // An error here is Windows failing somewhere. Say it and start from the beginning.
            match run(&ui, &commands, &controller) {
                Ok(()) => return,
                Err(error) => log(&controller, format!("Spotify: {error}")),
            }
            thread::sleep(Duration::from_secs(5));
            // What the knob said meanwhile would come late and all at once.
            commands.try_iter().for_each(drop);
        }
    });
}

/// Returns `Ok` when the program ends.
fn run(ui: &Ui, commands: &Receiver<Command>, controller: &SyncSender<ToController>) -> Result<()> {
    // SAFETY: each thread that uses COM says so first. A second time on one thread is harmless.
    unsafe { CoInitializeEx(None, COINIT_MULTITHREADED) }.ok()?;
    let mut players = Players::new()?;
    let mut volume = SpotifyVolume::default();
    let mut state = State::default();
    let mut reported: Option<State> = None;
    let mut track = Track::default();
    let mut cover = Cover::new();
    let mut look_closely_until = Instant::now();

    loop {
        let pause = if Instant::now() < look_closely_until {
            LOOK_CLOSELY_EVERY
        } else {
            cover.look_again_after().unwrap_or(LOOK_EVERY)
        };
        // Sleep until it is time to look, or until a command comes, whichever is first.
        let first = match commands.recv_timeout(pause) {
            Ok(command) => Some(command),
            Err(RecvTimeoutError::Timeout) => None,
            Err(RecvTimeoutError::Disconnected) => return Ok(()),
        };
        // A ring that is dragged sends many commands. Do all that wait, and only then look.
        for command in first.into_iter().chain(commands.try_iter()) {
            match command {
                Command::Turn(steps) => {
                    volume.change(steps)?;
                    // The controller waits for an answer to every turn, also where nothing gets louder.
                    reported = None;
                }
                Command::SetVolume(level) => volume.set(level)?,
                Command::Press(button) => {
                    press(button, &mut players, controller);
                    look_closely_until = Instant::now() + LOOK_CLOSELY_FOR;
                }
                Command::ReportAgain => {
                    reported = None;
                    cover.report_again();
                }
            }
        }

        let spotify = players.spotify()?;
        state.running = spotify.is_some();
        match &spotify {
            Some(spotify) => state.playing = spotify.is_playing()?.unwrap_or(state.playing),
            None => state.playing = false,
        }
        let (level, muted) = volume.read()?.unzip();
        if level != state.volume {
            look_closely_until = Instant::now() + LOOK_CLOSELY_FOR;
        }
        state.volume = level;
        state.muted = muted.unwrap_or(false);
        // When the outbox is full, `reported` stays old and the next look tries again.
        if reported.as_ref() != Some(&state)
            && controller.try_send(ToController::State(state.clone())).is_ok()
        {
            reported = Some(state.clone());
        }

        let found = spotify.as_ref().and_then(|spotify| spotify.track().ok());
        match (&spotify, &found) {
            (None, _) => track = Track::default(),
            // Between two tracks the title may be empty for a moment: the old one stays until then.
            (_, Some(found)) if !found.title.is_empty() => track = found.clone(),
            _ => {}
        }
        // Before the cover: the title is there at once, the picture takes its time.
        ui.change(|view| view.spotify = for_window(&state, &track));

        if let Some(spotify) = &spotify {
            cover.look(spotify, found, controller);
        }
        cover.report(controller);
    }
}

/// A button that does not work is not worth starting again: say it, and that is all.
fn press(button: Button, players: &mut Players, controller: &SyncSender<ToController>) {
    let done = players.spotify().and_then(|spotify| match (spotify, button) {
        (None, _) => Ok(false),
        (Some(spotify), Button::PlayPause) => spotify.play_pause(),
        (Some(spotify), Button::Next) => spotify.next(),
        (Some(spotify), Button::Previous) => spotify.previous(),
    });
    match done {
        Ok(true) => {}
        Ok(false) => log(controller, format!("Spotify did not do {button:?}")),
        Err(error) => log(controller, format!("Spotify, {button:?}: {error}")),
    }
}

fn for_window(state: &State, track: &Track) -> Option<view::Spotify> {
    state.running.then(|| view::Spotify {
        playing: state.playing,
        title: track.title.clone(),
        artist: track.artist.clone(),
        volume: state.volume,
        muted: state.muted,
    })
}

fn log(controller: &SyncSender<ToController>, text: String) {
    let _ = controller.try_send(ToController::Log { text });
}
