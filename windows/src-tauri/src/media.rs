//! What Spotify is playing, from the media controls of Windows: the panel with a cover that appears
//! next to the volume slider. Spotify fills it in for Windows, and we read it there.

use std::time::{Duration, Instant};

use windows::Media::Control::{
    GlobalSystemMediaTransportControlsSession as Session,
    GlobalSystemMediaTransportControlsSessionManager as Manager,
    GlobalSystemMediaTransportControlsSessionPlaybackStatus as Status,
};
use windows::Storage::Streams::DataReader;
use windows::core::Result;

/// In case Windows no longer keeps our list up to date.
const NEW_LIST_AFTER: Duration = Duration::from_secs(5 * 60);

/// Bytes read at once.
const PIECE: u32 = 64 * 1024;

#[derive(Clone, PartialEq, Default)]
pub struct Track {
    pub title: String,
    pub artist: String,
}

/// All programs that play something.
///
/// Windows does not forget who asked for this list until that program ends, and every one costs it
/// memory and time. So we ask once and then read the same list again and again.
pub struct Players {
    list: Manager,
    asked_at: Instant,
}

impl Players {
    pub fn new() -> Result<Self> {
        Ok(Players { list: Manager::RequestAsync()?.join()?, asked_at: Instant::now() })
    }

    /// `None`: Spotify is closed, or has not played anything yet.
    ///
    /// Windows can also send a message when something changes, and a session can be kept. The first
    /// version did both: covers came very late, and music that went on after a long pause was not
    /// noticed. A look costs about a millisecond, so we simply look a few times a second.
    pub fn spotify(&mut self) -> Result<Option<Spotify>> {
        if self.asked_at.elapsed() > NEW_LIST_AFTER {
            *self = Self::new()?;
        }
        for session in self.list.GetSessions()? {
            // "Spotify.exe" from spotify.com, "SpotifyAB.SpotifyMusic_...!Spotify" from the Store
            let program = session.SourceAppUserModelId()?.to_string().to_lowercase();
            if program.contains("spotify") {
                return Ok(Some(Spotify(session)));
            }
        }
        Ok(None)
    }
}

/// Spotify as it is at this moment. Do not keep it: ask `Players` again.
pub struct Spotify(Session);

impl Spotify {
    /// `None`: between two tracks, it will be clear in a moment.
    pub fn is_playing(&self) -> Result<Option<bool>> {
        Ok(match self.0.GetPlaybackInfo()?.PlaybackStatus()? {
            Status::Playing => Some(true),
            Status::Changing | Status::Opened => None,
            _ => Some(false),
        })
    }

    pub fn track(&self) -> Result<Track> {
        let track = self.0.TryGetMediaPropertiesAsync()?.join()?;
        Ok(Track { title: track.Title()?.to_string(), artist: track.Artist()?.to_string() })
    }

    /// `false`: Spotify did not want to. The same is true for the next two.
    pub fn play_pause(&self) -> Result<bool> {
        self.0.TryTogglePlayPauseAsync()?.join()
    }

    pub fn next(&self) -> Result<bool> {
        self.0.TrySkipNextAsync()?.join()
    }

    /// Like the button in Spotify: in the middle of a track it first goes back to the beginning.
    pub fn previous(&self) -> Result<bool> {
        self.0.TrySkipPreviousAsync()?.join()
    }

    /// The picture file of the cover, exactly as Spotify gave it to Windows.
    pub fn cover(&self) -> Result<Option<Vec<u8>>> {
        let Ok(picture) = self.0.TryGetMediaPropertiesAsync()?.join()?.Thumbnail() else {
            return Ok(None);
        };
        let stream = picture.OpenReadAsync()?.join()?;
        let reader = DataReader::CreateDataReader(&stream.GetInputStreamAt(0)?)?;
        // The size of the stream is not to be trusted: Spotify may still be filling it.
        let mut file = Vec::new();
        loop {
            let loaded = reader.LoadAsync(PIECE)?.join()? as usize;
            if loaded == 0 {
                break;
            }
            let start = file.len();
            file.resize(start + loaded, 0);
            reader.ReadBytes(&mut file[start..])?;
        }
        Ok(if file.is_empty() { None } else { Some(file) })
    }
}
