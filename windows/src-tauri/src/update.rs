//! Updates of the program. By itself it only looks for a newer version, at the start and every six
//! hours. To install one needs a click on the button in the window, and the click is good only for
//! the version that stood on it.
//!
//! `latest.json` on GitHub says what is the newest version and where its installer is. We trust
//! neither of them. The installer must be signed with our key, and the version is a part of what is
//! signed; the public half of that key is in `tauri.conf.json`. So nobody else can send us a
//! program, and nobody can pass off an old one as new. What we show about a version is signed as
//! well, see `announcement.rs`.
//!
//! One thread does all of it, one thing after another: a check never meets a download, and no lock is
//! held while we wait for the network. Whether a click may start something is decided by the `View`,
//! see `Updates`.
//!
//! The installer ends this program, replaces it and starts the new one. What the new one should
//! know goes through the settings file, see `how_started`.

use std::error::Error as _; // only for its function `source`
use std::sync::mpsc::{self, Receiver, RecvTimeoutError, Sender, SyncSender};
use std::time::{Duration, Instant};
use std::{iter, thread};

use tauri::async_runtime::block_on;
use tauri::{AppHandle, Manager};
use tauri_plugin_updater::{Error, Update as Found, UpdaterExt};
use windows::Win32::System::SystemInformation::GetLocalTime;

use crate::announcement::{self, Announcement};
use crate::messages::ToController;
use crate::settings::{Installing, Settings};
use crate::view::{Ui, Update};
use crate::{tray, window};

const CHECK_EVERY: Duration = Duration::from_secs(6 * 60 * 60);
/// After something failed. When Windows has just started, it often has no network yet.
const TRY_AGAIN_AFTER: Duration = Duration::from_secs(10 * 60);
/// The network may vanish in the middle of a download. Nobody tells us then, it only gets quiet.
const SILENCE_IS_GONE: Duration = Duration::from_secs(30);
/// A check is often over before the eye has seen that it began, and the click seems to do nothing.
const LONG_ENOUGH_TO_SEE: Duration = Duration::from_millis(800);

/// How the program was started.
pub enum Start {
    /// By a person or by Windows.
    Normal,
    /// By the installer of an update.
    Updated { from: String, window_was_open: bool },
    /// The update did not arrive: we are still the old version.
    UpdateFailed { version: String },
}

/// Reads what the program before this one left for us, and forgets it.
///
/// The installer may fail, and then nobody starts us. The message stays in the file until a person
/// or Windows does, perhaps days later. The version in it tells the difference.
pub fn how_started(app: &AppHandle) -> Start {
    let Some(Installing { version, from, window_was_open }) = Settings::load(app).installing else {
        return Start::Normal;
    };
    forget_installing(app);
    if version == app.package_info().version.to_string() {
        Start::Updated { from, window_was_open }
    } else {
        Start::UpdateFailed { version }
    }
}

enum Order {
    Check,
    Install { version: String },
}

/// The buttons about updates, in the window and in the menu.
///
/// The second of two quick clicks does nothing: a click counts only while nothing runs, and it
/// changes the `View` in the same moment, under the same lock.
pub struct Updates {
    ui: Ui,
    orders: Sender<Order>,
}

impl Updates {
    pub fn check(&self) {
        let counts = self.ui.change(|view| {
            let counts = !view.update.is_busy();
            if counts {
                view.update = Update::Checking;
                view.updated_from = None; // that was read, now it is about the next version
            }
            counts
        });
        if counts {
            let _ = self.orders.send(Order::Check);
        }
    }

    pub fn install(&self, version: String) {
        let counts = self.ui.change(|view| {
            // Perhaps another version was found while the finger was on its way to the button.
            let counts = !view.update.is_busy() && view.update.newer() == Some(&version);
            if counts {
                let notes = match &view.update {
                    Update::Available { notes, .. } => notes.clone(),
                    _ => String::new(),
                };
                view.update = Update::Downloading { version: version.clone(), notes, percent: 0 };
                view.updated_from = None;
            }
            counts
        });
        if counts {
            let _ = self.orders.send(Order::Install { version });
        }
    }
}

pub fn start(app: AppHandle, ui: Ui, start: &Start) -> Updates {
    let mut first_check = Duration::ZERO;
    match start {
        Start::Normal => {}
        Start::Updated { from, .. } => ui.change(|view| view.updated_from = Some(from.clone())),
        Start::UpdateFailed { version } => {
            let why = "The installer did not finish. This is still the old version.".into();
            let failed = Update::Failed { checked_at: clock(), why, version: Some(version.clone()) };
            ui.change(|view| view.update = failed);
            first_check = CHECK_EVERY; // it would replace this message before anybody has read it
        }
    }
    let (orders, received) = mpsc::channel();
    let worker = Worker { app, ui: ui.clone() };
    thread::spawn(move || worker.run(received, first_check));
    Updates { ui, orders }
}

struct Worker {
    app: AppHandle,
    ui: Ui,
}

impl Worker {
    fn run(self, orders: Receiver<Order>, first_check: Duration) {
        let mut wait = first_check;
        loop {
            let order = orders.recv_timeout(wait);
            let news = match &order {
                Ok(Order::Check) => {
                    let began = Instant::now();
                    let news = self.check();
                    thread::sleep(LONG_ENOUGH_TO_SEE.saturating_sub(began.elapsed()));
                    news
                }
                Ok(Order::Install { version }) => self.install(version),
                Err(RecvTimeoutError::Timeout) => self.check(),
                Err(RecvTimeoutError::Disconnected) => return, // the program is ending
            };
            let has_failed = matches!(news, Update::Failed { .. });
            wait = if has_failed { TRY_AGAIN_AFTER } else { CHECK_EVERY };

            self.ui.change(|view| {
                // Nobody asked for the check of the clock. So it leaves alone what a click has begun
                // in the meantime, that order is next. And a version that waits goes on waiting when
                // the network is gone.
                let is_welcome = !view.update.is_busy() && !(has_failed && view.update.newer().is_some());
                if order.is_ok() || is_welcome {
                    view.update = news;
                }
            });
        }
    }

    fn check(&self) -> Update {
        // The updater is written with `async`; a thread that has nothing else to do can simply wait.
        match block_on(self.look()) {
            Ok(Some((_, news))) => available(news),
            Ok(None) => Update::Latest { checked_at: clock() },
            Err(why) => self.failed(why, None),
        }
    }

    fn install(&self, version: &str) -> Update {
        block_on(self.try_to_install(version)).unwrap_or_else(|why| self.failed(why, Some(version)))
    }

    /// Asks GitHub. `None`: there is nothing newer than this program.
    ///
    /// `Found` is for the updater only, it was not signed. All that we show comes from the
    /// `Announcement`.
    async fn look(&self) -> Result<Option<(Found, Announcement)>, Why> {
        let for_icon = self.app.clone();
        let updater = self
            .app
            .updater_builder()
            // The download has it too. A limit for the whole time would punish a slow network.
            .configure_client(|client| client.connect_timeout(SILENCE_IS_GONE).read_timeout(SILENCE_IS_GONE))
            // The updater ends the program without a goodbye, and Windows would show a dead icon.
            // Tauri's own answer is to throw the icon away, but we need it if the installer does not
            // start. Hidden is enough.
            .on_before_exit(move || tray::set_visible(&for_icon, false))
            .build()?;
        let Some(found) = updater.check().await? else { return Ok(None) };

        let public_key = self.app.config().plugins.0["updater"]["pubkey"].as_str().unwrap_or_default();
        let news = announcement::read(&found.raw_json, public_key)
            // Signed, but perhaps for another version: an old text beside a new number.
            .filter(|news| news.version == found.version && news.url == found.download_url.as_str())
            .ok_or_else(Why::not_ours)?;
        Ok(Some((found, news)))
    }

    /// If all goes well this does not return: the installer ends the program, replaces it and starts
    /// it again.
    async fn try_to_install(&self, wanted: &str) -> Result<Update, Why> {
        // The version on the button may have been found hours ago, and its file replaced since then.
        let Some((found, news)) = self.look().await? else {
            return Ok(Update::Latest { checked_at: clock() }); // it was taken back
        };
        if news.version != wanted {
            return Ok(available(news)); // the click was not for this one
        }

        let notes = news.notes;
        let show = |state: Update| self.ui.change(|view| view.update = state);
        let mut loaded = 0;
        let on_piece = |length: usize, whole: Option<u64>| {
            loaded += length as u64;
            // The pieces are small. `Ui` drops what changes nothing, so only whole percents are drawn.
            let percent = (loaded * 100 / whole.unwrap_or(u64::MAX).max(1)).min(100);
            show(Update::Downloading { version: wanted.into(), notes: notes.clone(), percent });
        };
        let file = found.download(on_piece, || {}).await?; // checks the signature too

        show(Update::Installing { version: wanted.into(), notes: notes.clone() });
        let installing = Installing {
            version: wanted.into(),
            from: self.app.package_info().version.to_string(),
            window_was_open: window::is_open(&self.app),
        };
        // Without this message the update is still worth it, so an error does not stop it.
        let _ = Settings::change(&self.app, |settings| settings.installing = Some(installing));
        let result = found.install(file);
        // Still here, so the installer did not start. Go on as the old version.
        forget_installing(&self.app);
        tray::set_visible(&self.app, true);
        result?;
        Ok(Update::Idle)
    }

    /// Also writes it into the journal of the controller.
    fn failed(&self, Why(why): Why, version: Option<&str>) -> Update {
        let text = format!("Update: {}", why.replace('\n', " "));
        let _ = self.app.state::<SyncSender<ToController>>().try_send(ToController::Log { text });
        Update::Failed { checked_at: clock(), why, version: version.map(String::from) }
    }
}

fn available(news: Announcement) -> Update {
    Update::Available { version: news.version, notes: news.notes, checked_at: clock() }
}

/// Why something failed, as the window shows it. The first line is for everybody, a second one may
/// follow for whoever wants to repair it.
struct Why(String);

impl Why {
    fn not_ours() -> Self {
        Why("What GitHub offers is not what was signed on your home server. It was refused.".into())
    }
}

/// With this a `?` turns an error of the updater into a `Why`.
impl From<Error> for Why {
    fn from(error: Error) -> Self {
        let plain = match &error {
            // No details of these: they may quote the file, and it could say anything.
            Error::Minisign(_)
            | Error::Base64(_)
            | Error::SignatureUtf8(_)
            | Error::SignedVersionMismatch { .. }
            | Error::MissingSignedVersion
            | Error::Serialization(_) => return Why::not_ours(),
            Error::Io(_) | Error::InvalidUpdaterFormat => "The installer did not start.",
            _ => "GitHub did not answer as it should. Is this PC online?",
        };
        // An error of the network has the real reason inside: "error sending request", because of
        // "client error", because of "No such host is known".
        let reasons =
            iter::successors(error.source(), |&reason| reason.source()).map(|reason| reason.to_string());
        let all: Vec<_> = iter::once(error.to_string()).chain(reasons).collect();
        Why(format!("{plain}\n{}", all.join(": ")))
    }
}

fn forget_installing(app: &AppHandle) {
    let _ = Settings::change(app, |settings| settings.installing = None);
}

/// The time of day, "21:05".
fn clock() -> String {
    // SAFETY: Windows only fills in a structure and returns it.
    let now = unsafe { GetLocalTime() };
    format!("{:02}:{:02}", now.wHour, now.wMinute)
}
