//! What Spotify is playing, from the media controls of Windows: the panel with a cover that appears
//! next to the volume slider. Spotify fills it in for Windows, and we read it there.

use std::sync::mpsc::Sender;

use windows::Foundation::TypedEventHandler;
use windows::Media::Control::{
    GlobalSystemMediaTransportControlsSession as Session,
    GlobalSystemMediaTransportControlsSessionManager as Manager,
    GlobalSystemMediaTransportControlsSessionPlaybackStatus as Status,
};
use windows::Storage::Streams::DataReader;
use windows::core::Result;

use crate::spotify::Command;

/// Bytes read at once.
const PIECE: u32 = 64 * 1024;

pub struct Media {
    manager: Manager,
    /// `None`: Spotify is not running, or has not played anything yet.
    session: Option<Session>,
    changes: Sender<Command>,
}

impl Media {
    /// `changes` gets a message each time Windows says that something is different. It does not say
    /// what is true now: the receiver looks.
    pub fn new(changes: Sender<Command>) -> Result<Self> {
        let manager = Manager::RequestAsync()?.join()?;
        let sender = changes.clone();
        manager.SessionsChanged(&TypedEventHandler::new(move |_, _| {
            let _ = sender.send(Command::FindSession);
            Ok(())
        }))?;
        let mut media = Media { manager, session: None, changes };
        media.find_session()?;
        Ok(media)
    }

    pub fn find_session(&mut self) -> Result<()> {
        self.session = None;
        for session in self.manager.GetSessions()? {
            // "Spotify.exe" from spotify.com, "SpotifyAB.SpotifyMusic_...!Spotify" from the Store
            let program = session.SourceAppUserModelId()?.to_string().to_lowercase();
            if program.contains("spotify") {
                self.watch(&session)?;
                self.session = Some(session);
                break;
            }
        }
        Ok(())
    }

    /// The old session takes its handlers with it, so they are never removed by hand.
    fn watch(&self, session: &Session) -> Result<()> {
        let sender = self.changes.clone();
        session.PlaybackInfoChanged(&TypedEventHandler::new(move |_, _| {
            let _ = sender.send(Command::Look);
            Ok(())
        }))?;
        let sender = self.changes.clone();
        session.MediaPropertiesChanged(&TypedEventHandler::new(move |_, _| {
            let _ = sender.send(Command::TrackChanged);
            Ok(())
        }))?;
        Ok(())
    }

    pub fn is_running(&self) -> bool {
        self.session.is_some()
    }

    /// `None`: between two tracks, it will be clear in a moment.
    pub fn is_playing(&self) -> Result<Option<bool>> {
        let Some(session) = &self.session else {
            return Ok(Some(false));
        };
        Ok(match session.GetPlaybackInfo()?.PlaybackStatus()? {
            Status::Playing => Some(true),
            Status::Changing | Status::Opened => None,
            _ => Some(false),
        })
    }

    /// The title and the artist, empty when there is no Spotify.
    pub fn track(&self) -> Result<String> {
        let Some(session) = &self.session else {
            return Ok(String::new());
        };
        let track = session.TryGetMediaPropertiesAsync()?.join()?;
        Ok(format!("{} - {}", track.Title()?, track.Artist()?))
    }

    /// The picture file of the cover, exactly as Spotify gave it to Windows.
    pub fn cover(&self) -> Result<Option<Vec<u8>>> {
        let Some(session) = &self.session else {
            return Ok(None);
        };
        let Ok(picture) = session.TryGetMediaPropertiesAsync()?.join()?.Thumbnail() else {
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
