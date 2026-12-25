//! One thread that owns everything about Spotify: it reports changes to the controller and turns
//! the volume when the knob says so.

use std::sync::mpsc::{Receiver, RecvTimeoutError, Sender, SyncSender};
use std::thread;
use std::time::Duration;

use base64::{Engine, engine::general_purpose::STANDARD as BASE64};
use windows::Win32::System::Com::{COINIT_MULTITHREADED, CoInitializeEx};
use windows::core::Result;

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
    let mut cover: Option<Vec<u8>> = None;
    let mut cover_is_reported = false;
    let mut look_at_cover = true;

    loop {
        let command = commands.recv_timeout(LOOK_EVERY);
        // Nothing happened for a whole second: what we see now is not something half done.
        let is_quiet = matches!(command, Err(RecvTimeoutError::Timeout));
        match command {
            Ok(Command::Volume(steps)) => volume.change(steps)?,
            Ok(Command::TrackChanged) => look_at_cover = true,
            Ok(Command::FindSession) => {
                media.find_session()?;
                look_at_cover = true;
            }
            Ok(Command::ReportAgain) => {
                reported = None;
                cover_is_reported = false;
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

        if look_at_cover {
            let found = media.cover().unwrap_or_else(|error| {
                if is_quiet {
                    let text = format!("No cover: {error}");
                    let _ = controller.try_send(ToController::Log { text });
                }
                None
            });
            // Between two tracks there is no cover for a moment. The old one stays on the screen
            // until the new one comes, or until it is clear that there is none.
            if found.is_some() || is_quiet {
                look_at_cover = false;
                if found != cover {
                    cover = found;
                    cover_is_reported = false;
                }
            }
        }
        if !cover_is_reported {
            let image = cover.as_ref().map(|file| BASE64.encode(file));
            cover_is_reported = controller.try_send(ToController::Cover { image }).is_ok();
        }
    }
}
