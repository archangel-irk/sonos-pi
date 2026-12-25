//! Follows the cover through a change of the track.
//!
//! Spotify gives Windows the title first and the picture a moment later, and it does not always say
//! that the picture is there. So after every change we look at it again and again for a while, and
//! report it each time it is another one. The next track of the same album has the same picture, so
//! "nothing new" is a normal end too.

use std::sync::mpsc::SyncSender;
use std::time::{Duration, Instant};

use base64::{Engine, engine::general_purpose::STANDARD as BASE64};

use crate::media::Media;
use crate::messages::ToController;

const LOOK_EVERY: Duration = Duration::from_millis(100);
const LOOK_FOR: Duration = Duration::from_secs(8);
/// Between two tracks there is no picture for a moment. The old one stays on the screen until it
/// is clear that the new track has none.
const NO_PICTURE_AFTER: Duration = Duration::from_millis(1500);

pub struct Cover {
    /// The picture file exactly as Windows has it.
    file: Option<Vec<u8>>,
    is_reported: bool,
    /// The title and the artist: how we know that it is another track.
    track: String,
    changed_at: Instant,
    /// Until then the picture may still change.
    look_until: Instant,
}

impl Cover {
    pub fn new() -> Self {
        let now = Instant::now();
        Cover {
            file: None,
            is_reported: false,
            track: String::new(),
            changed_at: now,
            look_until: now + LOOK_FOR,
        }
    }

    /// Windows says that something about the track is different, maybe the picture.
    pub fn may_change(&mut self) {
        self.look_until = Instant::now() + LOOK_FOR;
    }

    /// The controller has to get it once more.
    pub fn report_again(&mut self) {
        self.is_reported = false;
    }

    /// `None`: no hurry.
    pub fn look_again_after(&self) -> Option<Duration> {
        (Instant::now() < self.look_until).then_some(LOOK_EVERY)
    }

    pub fn look(&mut self, media: &Media, controller: &SyncSender<ToController>) {
        let now = Instant::now();
        // An error is no answer: this is not the last look.
        if let Ok(track) = media.track()
            && track != self.track
        {
            self.track = track;
            self.changed_at = now;
            self.may_change();
        }

        if now < self.look_until
            && let Ok(found) = media.cover()
        {
            let waited = self.changed_at.elapsed();
            if found != self.file && (found.is_some() || waited > NO_PICTURE_AFTER) {
                let text = format!(
                    "Cover of {} KB, {} ms after the track changed, read in {} ms",
                    found.as_ref().map_or(0, Vec::len) / 1024,
                    waited.as_millis(),
                    now.elapsed().as_millis()
                );
                let _ = controller.try_send(ToController::Log { text });
                self.file = found;
                self.is_reported = false;
            }
        }

        if !self.is_reported {
            let image = self.file.as_ref().map(|file| BASE64.encode(file));
            // When the outbox is full, the next look tries again.
            self.is_reported = controller.try_send(ToController::Cover { image }).is_ok();
        }
    }
}
