//! One thread that owns everything about Spotify: it reports changes to the controller and turns
//! the volume when the knob says so.

use std::sync::mpsc::{Receiver, RecvTimeoutError, Sender, SyncSender};
use std::thread;
use std::time::Duration;

use windows::Win32::System::Com::{COINIT_MULTITHREADED, CoInitializeEx};
use windows::core::Result;

use crate::cover::Cover;
use crate::media::Media;
use crate::messages::{State, ToController};
use crate::volume::SpotifyVolume;

/// Windows does not tell us about a volume changed in its mixer, so we look.
const LOOK_EVERY: Duration = Duration::from_secs(1);

pub enum Command {
    /// The knob was turned.
    Volume(i32),
    /// Something changed, look at the state.
    Look,
    /// Another track, or its cover arrived.
    TrackChanged,
    /// A program appeared among the media controls or left them.
    FindSession,
    /// A new connection: the controller knows nothing yet.
    ReportAgain,
}

pub fn start(commands: Receiver<Command>, changes: Sender<Command>, controller: SyncSender<ToController>) {
    thread::spawn(move || {
        loop {
            // An error here is Windows failing somewhere. Say it and start from the beginning.
            match run(&commands, changes.clone(), &controller) {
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
fn run(
    commands: &Receiver<Command>,
    changes: Sender<Command>,
    controller: &SyncSender<ToController>,
) -> Result<()> {
    // SAFETY: each thread that uses COM says so first. A second time on one thread is harmless.
    unsafe { CoInitializeEx(None, COINIT_MULTITHREADED) }.ok()?;
    let mut media = Media::new(changes)?;
    let mut volume = SpotifyVolume::default();

    let mut state = State::default();
    let mut reported: Option<State> = None;
    let mut cover = Cover::new();

    loop {
        match commands.recv_timeout(cover.look_again_after().unwrap_or(LOOK_EVERY)) {
            Ok(Command::Volume(steps)) => volume.change(steps)?,
            Ok(Command::TrackChanged) => cover.may_change(),
            Ok(Command::FindSession) => {
                media.find_session()?;
                cover.may_change();
            }
            Ok(Command::ReportAgain) => {
                reported = None;
                cover.report_again();
            }
            Ok(Command::Look) | Err(RecvTimeoutError::Timeout) => {}
            Err(RecvTimeoutError::Disconnected) => return Ok(()),
        }

        state.running = media.is_running();
        if let Some(playing) = media.is_playing()? {
            state.playing = playing;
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

        cover.look(&media, controller);
    }
}
