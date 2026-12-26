//! The volume of Spotify in the volume mixer of Windows.
//!
//! Windows keeps a "session" for each program on each output device, with a volume of its own.
//! We change only the sessions of Spotify: the volume of the device stays as it is.
//!
//! The API is COM, the classic style of Windows: ask one object for another until you have the one
//! you need. `unsafe` is there because the compiler cannot check what Windows does with a pointer.

use std::time::{Duration, Instant};

use windows::Win32::Media::Audio::{
    AudioSessionStateActive, AudioSessionStateExpired, DEVICE_STATE_ACTIVE, IAudioSessionControl2,
    IAudioSessionManager2, IMMDeviceEnumerator, ISimpleAudioVolume, MMDeviceEnumerator, eRender,
};
use windows::Win32::System::Com::{CLSCTX_ALL, CoCreateInstance, CoTaskMemFree};
use windows::core::{Interface, Result};

/// Spotify may start, stop or move to another device.
const SEARCH_AGAIN_AFTER: Duration = Duration::from_secs(5);

struct Session {
    control: IAudioSessionControl2,
    volume: ISimpleAudioVolume,
}

#[derive(Default)]
pub struct SpotifyVolume {
    sessions: Vec<Session>,
    searched_at: Option<Instant>,
}

impl SpotifyVolume {
    /// The volume from 0 to 100 and whether it is muted, `None`: Spotify has no session.
    pub fn read(&mut self) -> Result<Option<(i32, bool)>> {
        self.with_sessions(Self::read_once)
    }

    /// The knob was turned.
    pub fn change(&mut self, steps: i32) -> Result<()> {
        self.with_sessions(|this| this.change_once(steps))
    }

    /// The ring in the window was dragged: 0 to 100.
    pub fn set(&mut self, volume: i32) -> Result<()> {
        self.with_sessions(|this| this.set_once(volume))
    }

    /// The process that makes the sound, for `sound.rs`. `None`: Spotify has no session.
    pub fn process(&mut self) -> Result<Option<u32>> {
        // SAFETY: a plain call without pointers of ours.
        self.with_sessions(|this| {
            this.main_session().map(|session| unsafe { session.control.GetProcessId() }).transpose()
        })
    }

    /// A session disappears when Spotify is closed or a device is unplugged. The first call after
    /// that fails, so search again and repeat it once.
    fn with_sessions<T>(&mut self, action: impl Fn(&Self) -> Result<T>) -> Result<T> {
        if self.searched_at.is_none_or(|moment| moment.elapsed() > SEARCH_AGAIN_AFTER) {
            self.search()?;
        }
        action(self).or_else(|_| {
            self.search()?;
            action(self)
        })
    }

    fn search(&mut self) -> Result<()> {
        self.sessions = find_sessions()?;
        self.searched_at = Some(Instant::now());
        Ok(())
    }

    fn read_once(&self) -> Result<Option<(i32, bool)>> {
        let Some(session) = self.main_session() else {
            return Ok(None);
        };
        // SAFETY: plain calls without pointers of ours.
        let (level, muted) = unsafe { (session.volume.GetMasterVolume()?, session.volume.GetMute()?) };
        Ok(Some(((level * 100.0).round() as i32, muted.as_bool())))
    }

    fn change_once(&self, steps: i32) -> Result<()> {
        match self.read_once()? {
            Some((volume, _)) => self.set_once(volume + steps),
            None => Ok(()),
        }
    }

    /// All sessions get the same volume: Spotify has one for each device it played on, and the next
    /// track may go to another device.
    fn set_once(&self, volume: i32) -> Result<()> {
        let level = volume.clamp(0, 100) as f32 / 100.0;
        for session in &self.sessions {
            // SAFETY: a null pointer is allowed here, it means "no context for the listeners".
            unsafe {
                session.volume.SetMasterVolume(level, std::ptr::null())?;
                session.volume.SetMute(false, std::ptr::null())?;
            }
        }
        Ok(())
    }

    /// The one that makes sound now, otherwise any.
    fn main_session(&self) -> Option<&Session> {
        let is_active = |session: &&Session| {
            // SAFETY: a plain call without pointers of ours.
            unsafe { session.control.GetState() }.is_ok_and(|state| state == AudioSessionStateActive)
        };
        self.sessions.iter().find(is_active).or(self.sessions.first())
    }
}

fn find_sessions() -> Result<Vec<Session>> {
    let mut found = Vec::new();
    // SAFETY: every object is checked by `?` before the next one is asked from it.
    unsafe {
        let devices: IMMDeviceEnumerator = CoCreateInstance(&MMDeviceEnumerator, None, CLSCTX_ALL)?;
        let outputs = devices.EnumAudioEndpoints(eRender, DEVICE_STATE_ACTIVE)?;
        for number in 0..outputs.GetCount()? {
            // One device that does not answer must not hide the others.
            let Ok(manager) = outputs.Item(number)?.Activate::<IAudioSessionManager2>(CLSCTX_ALL, None)
            else {
                continue;
            };
            let sessions = manager.GetSessionEnumerator()?;
            for number in 0..sessions.GetCount()? {
                let control: IAudioSessionControl2 = sessions.GetSession(number)?.cast()?;
                if control.GetState()? != AudioSessionStateExpired && is_spotify(&control) {
                    let volume = control.cast()?;
                    found.push(Session { control, volume });
                }
            }
        }
    }
    Ok(found)
}

/// The identifier of a session contains the path of the program: `...\Spotify.exe%b{0000...}`.
fn is_spotify(session: &IAudioSessionControl2) -> bool {
    // SAFETY: Windows allocates the text and we own it, so it is freed here, after the last use.
    unsafe {
        let Ok(text) = session.GetSessionIdentifier() else {
            return false;
        };
        let found = text.to_string().is_ok_and(|name| name.to_lowercase().contains("\\spotify.exe"));
        CoTaskMemFree(Some(text.as_ptr().cast()));
        found
    }
}
