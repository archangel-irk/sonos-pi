//! One thread that owns everything about Spotify: it reports changes to the controller and turns
//! the volume when the knob says so.

use std::sync::mpsc::{Receiver, RecvTimeoutError, SyncSender};
use std::thread;
use std::time::Duration;

use windows::Win32::System::Com::{COINIT_MULTITHREADED, CoInitializeEx};
use windows::core::Result;

use crate::cover::Cover;
use crate::media::Spotify;
use crate::messages::{State, ToController};
use crate::volume::SpotifyVolume;

/// Also the longest delay between a click in Spotify and the screen of the controller.
const LOOK_EVERY: Duration = Duration::from_millis(250);

pub enum Command {
    /// The knob was turned.
    Volume(i32),
    /// A new connection: the controller knows nothing yet.
    ReportAgain,
}

pub fn start(commands: Receiver<Command>, controller: SyncSender<ToController>) {
    thread::spawn(move || {
        loop {
            // An error here is Windows failing somewhere. Say it and start from the beginning.
            match run(&commands, &controller) {
                Ok(()) => return,
                Err(error) => {
                    let text = format!("Spotify: {error}");
                    let _ = controller.try_send(ToController::Log { text });
                }
            }
            thread::sleep(Duration::from_secs(5));
        }
    });
}

/// Returns `Ok` when the program ends.
fn run(commands: &Receiver<Command>, controller: &SyncSender<ToController>) -> Result<()> {
    // SAFETY: each thread that uses COM says so first. A second time on one thread is harmless.
    unsafe { CoInitializeEx(None, COINIT_MULTITHREADED) }.ok()?;
    let mut volume = SpotifyVolume::default();
    let mut state = State::default();
    let mut reported: Option<State> = None;
    let mut cover = Cover::new();

    loop {
        // Sleep until it is time to look, or until a command comes, whichever is first.
        match commands.recv_timeout(cover.look_again_after().unwrap_or(LOOK_EVERY)) {
            Ok(Command::Volume(steps)) => volume.change(steps)?,
            Ok(Command::ReportAgain) => {
                reported = None;
                cover.report_again();
            }
            Err(RecvTimeoutError::Timeout) => {}
            Err(RecvTimeoutError::Disconnected) => return Ok(()),
        }

        let spotify = Spotify::find()?;
        state.running = spotify.is_some();
        match &spotify {
            Some(spotify) => state.playing = spotify.is_playing()?.unwrap_or(state.playing),
            None => state.playing = false,
        }
        let (level, muted) = volume.read()?.unzip();
        state.volume = level;
        state.muted = muted.unwrap_or(false);
        // When the outbox is full, `reported` stays old and the next look tries again.
        if reported.as_ref() != Some(&state)
            && controller.try_send(ToController::State(state.clone())).is_ok()
        {
            reported = Some(state.clone());
        }

        cover.look(spotify.as_ref(), controller);
    }
}
