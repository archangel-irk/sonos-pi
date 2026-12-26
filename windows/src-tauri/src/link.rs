//! The connection with the controller: find it, say hello, carry messages both ways, and when the
//! connection breaks start again.

use std::io::{BufRead, BufReader, Error, ErrorKind, Result, Write};
use std::net::{Shutdown, SocketAddr, TcpStream, ToSocketAddrs};
use std::sync::mpsc::{Receiver, RecvTimeoutError, Sender, SyncSender};
use std::thread;
use std::time::{Duration, Instant};

use tauri::{AppHandle, Manager};

use crate::films::Cinema;
use crate::journal;
use crate::messages::{FromController, ToController};
use crate::mirror::Mirror;
use crate::settings::Settings;
use crate::spotify::Command;
use crate::update::Updates;
use crate::view::{self, Ui};

const PORT: u16 = 7373;
const CONNECT_WITHIN: Duration = Duration::from_secs(5);
const TRY_AGAIN_AFTER: Duration = Duration::from_secs(3);
/// A ping is answered by a pong. Without them nobody would notice that the other side lost its
/// power: a connection where nothing is said looks the same as a dead one.
const PING_EVERY: Duration = Duration::from_secs(5);
const SILENCE_IS_GONE: Duration = Duration::from_secs(20);
/// The controller waits a minute for a person to turn the knob.
const PERSON_ANSWERS_WITHIN: Duration = Duration::from_secs(90);

/// How a connection ended.
enum End {
    /// Somebody turned the knob to the left, or nobody was there. Do not ask again and again.
    Refused,
    Broken(Error),
}

/// Lets `?` turn an error of the network into our own type.
impl From<Error> for End {
    fn from(error: Error) -> Self {
        End::Broken(error)
    }
}

/// The other parts of the program that hear from the controller.
pub struct Parts {
    pub app: AppHandle,
    pub ui: Ui,
    pub mirror: Mirror,
    pub cinema: Cinema,
    pub spotify: Sender<Command>,
    /// Whether the controller wants to hear the sound of Spotify.
    pub listen: Sender<bool>,
    /// The other end of the outbox.
    pub controller: SyncSender<ToController>,
}

/// The button "Connect now".
pub struct ConnectNow(pub Sender<()>);

impl ConnectNow {
    pub fn ask(&self) {
        let _ = self.0.send(());
    }
}

pub fn start(parts: Parts, outbox: Receiver<ToController>, asked_to_connect: Receiver<()>) {
    thread::spawn(move || {
        loop {
            let end = talk(&parts, &outbox);
            let was_refused = matches!(end, End::Refused);
            parts.mirror.show(None);
            let _ = parts.listen.send(false);
            // While it is tried again and again this stays, otherwise the window would flicker.
            parts.ui.change(|view| {
                view.link = match end {
                    End::Refused => view::Link::Refused,
                    End::Broken(error) => view::Link::Lost { why: error.to_string() },
                };
                view.screen = None;
                view.savers = None;
            });

            let was_asked = if was_refused {
                asked_to_connect.recv().is_ok()
            } else {
                asked_to_connect.recv_timeout(TRY_AGAIN_AFTER).is_ok()
            };
            if was_asked {
                parts.ui.change(|view| view.link = view::Link::Looking); // the click was noticed
            }
        }
    });
}

/// One connection from its beginning to its end.
fn talk(parts: &Parts, outbox: &Receiver<ToController>) -> End {
    let (stream, lines) = match connect(parts) {
        Ok(both) => both,
        Err(end) => return end,
    };
    parts.ui.change(|view| view.link = view::Link::Connected);

    // What waited in the outbox is old by now, except the log.
    let mut first: Vec<_> = outbox.try_iter().filter(|m| matches!(m, ToController::Log { .. })).collect();
    // A window that is opened from now on says so itself, through the outbox.
    if parts.mirror.is_watched() {
        first.push(ToController::Watch { on: true });
    }
    let _ = parts.spotify.send(Command::ReportAgain);

    // Reading waits for the controller and writing waits for Spotify, so each needs a thread. A
    // scope ends when both are done; that is why they may borrow variables of this function.
    let why = thread::scope(|scope| {
        let reader = scope.spawn(|| {
            let why = receive(lines, parts);
            hang_up(&stream);
            // `deliver` waits for the outbox, not for the network. With a message it notices at once.
            let _ = parts.controller.try_send(ToController::Ping);
            why
        });
        // An error here says only that the connection is closed. The reader knows why.
        let _ = first.iter().try_for_each(|m| send(&stream, m)).and_then(|()| deliver(&stream, outbox));
        hang_up(&stream);
        reader.join()
    });
    End::Broken(why.unwrap_or_else(|_| ErrorKind::ConnectionAborted.into()))
}

/// Both threads call it, and the one that still waits for the network wakes up with an error.
fn hang_up(stream: &TcpStream) {
    let _ = stream.shutdown(Shutdown::Both);
}

fn connect(parts: &Parts) -> std::result::Result<(TcpStream, BufReader<TcpStream>), End> {
    let settings = Settings::load(&parts.app);
    let address = find(&settings.controller)?;
    let stream = TcpStream::connect_timeout(&address, CONNECT_WITHIN)?;
    stream.set_nodelay(true)?; // a small message goes out at once
    stream.set_write_timeout(Some(SILENCE_IS_GONE))?;
    stream.set_read_timeout(Some(PERSON_ANSWERS_WITHIN))?;

    let name = std::env::var("COMPUTERNAME").unwrap_or_else(|_| "PC".into());
    send(&stream, &ToController::Hello { name, token: settings.token })?;
    let mut lines = BufReader::new(stream.try_clone()?);
    loop {
        match read(&mut lines)? {
            FromController::Waiting => parts.ui.change(|view| view.link = view::Link::Permission),
            FromController::Refused => return Err(End::Refused),
            FromController::Welcome { token } => {
                if token.is_some() {
                    Settings::change(&parts.app, |settings| settings.token = token)?;
                }
                stream.set_read_timeout(Some(SILENCE_IS_GONE))?;
                return Ok((stream, lines));
            }
            _ => {}
        }
    }
}

/// The address behind a name. A ".local" name is answered by the controller itself; when Windows does
/// not hear it, the router may know the same name without the ending.
fn find(name: &str) -> Result<SocketAddr> {
    let look_up = |name: &str| (name, PORT).to_socket_addrs();
    look_up(name)
        .or_else(|error| match name.strip_suffix(".local") {
            Some(short) => look_up(short),
            None => Err(error),
        })?
        .find(SocketAddr::is_ipv4) // the controller listens on IPv4 only
        .ok_or_else(|| ErrorKind::HostUnreachable.into())
}

/// From the controller. Returns when the connection is over, and says why.
fn receive(mut lines: BufReader<TcpStream>, parts: &Parts) -> Error {
    loop {
        match read(&mut lines) {
            Ok(FromController::Volume { steps }) => {
                let _ = parts.spotify.send(Command::Turn(steps));
            }
            Ok(FromController::Screen(screen)) => parts.ui.change(|view| view.screen = Some(screen)),
            Ok(FromController::Settings(savers)) => parts.ui.change(|view| view.savers = Some(savers)),
            Ok(FromController::Mirror { image }) => parts.mirror.show(image),
            Ok(FromController::Films { films }) => parts.cinema.set(films),
            Ok(FromController::Journal { text }) => {
                if let Err(error) = journal::show(&parts.app, &text) {
                    let _ =
                        parts.controller.try_send(ToController::Log { text: format!("Journal: {error}") });
                }
            }
            Ok(FromController::Listen { on }) => {
                let _ = parts.listen.send(on);
            }
            // Only a hint to look now and not in some hours. What is found there still needs our
            // signature, and a click.
            Ok(FromController::LookForUpdate) => parts.app.state::<Updates>().check(),
            Ok(_) => {}
            // A message that we do not understand is no reason to hang up: the knob still works.
            Err(error) if error.kind() == ErrorKind::InvalidData => {
                let _ =
                    parts.controller.try_send(ToController::Log { text: format!("Not understood: {error}") });
            }
            Err(error) => return error,
        }
    }
}

/// To the controller. Returns when the connection is over.
fn deliver(stream: &TcpStream, outbox: &Receiver<ToController>) -> Result<()> {
    let mut next_ping = Instant::now();
    loop {
        match outbox.recv_timeout(next_ping.saturating_duration_since(Instant::now())) {
            Ok(message) => send(stream, &message)?,
            Err(RecvTimeoutError::Timeout) => {
                send(stream, &ToController::Ping)?;
                next_ping = Instant::now() + PING_EVERY;
            }
            Err(RecvTimeoutError::Disconnected) => return Ok(()),
        }
    }
}

/// A message is one line of JSON.
fn send(mut stream: &TcpStream, message: &ToController) -> Result<()> {
    let mut line = serde_json::to_vec(message)?;
    line.push(b'\n');
    stream.write_all(&line)
}

fn read(lines: &mut BufReader<TcpStream>) -> Result<FromController> {
    let mut line = String::new();
    if lines.read_line(&mut line)? == 0 {
        return Err(ErrorKind::ConnectionReset.into());
    }
    Ok(serde_json::from_str(&line)?)
}
