//! The connection with the controller: find it, say hello, carry messages both ways, and when the
//! connection breaks start again.

use std::io::{BufRead, BufReader, Error, ErrorKind, Result, Write};
use std::net::{Shutdown, SocketAddr, TcpStream, ToSocketAddrs};
use std::sync::mpsc::{Receiver, RecvTimeoutError, Sender};
use std::thread;
use std::time::{Duration, Instant};

use tauri::AppHandle;

use crate::messages::{FromController, ToController};
use crate::settings::Settings;
use crate::spotify::Command;
use crate::tray::Tray;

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

pub fn start(
    app: AppHandle,
    tray: Tray,
    outbox: Receiver<ToController>,
    spotify: Sender<Command>,
    asked_to_connect: Receiver<()>,
) {
    thread::spawn(move || {
        loop {
            match talk(&app, &tray, &outbox, &spotify) {
                End::Refused => {
                    tray.not_connected("not allowed by the controller");
                    let _ = asked_to_connect.recv(); // until the menu item is clicked
                }
                End::Broken(error) => {
                    tray.not_connected(&error.to_string());
                    let _ = asked_to_connect.recv_timeout(TRY_AGAIN_AFTER);
                }
            }
        }
    });
}

/// One connection from its beginning to its end.
fn talk(app: &AppHandle, tray: &Tray, outbox: &Receiver<ToController>, spotify: &Sender<Command>) -> End {
    let connected = connect(app, tray);
    let (stream, lines) = match connected {
        Ok(both) => both,
        Err(end) => return end,
    };
    tray.connected();

    // What waited in the outbox is old by now, except the log.
    let log: Vec<_> = outbox.try_iter().filter(|m| matches!(m, ToController::Log { .. })).collect();
    let _ = spotify.send(Command::ReportAgain);

    // Reading waits for the controller and writing waits for Spotify, so each needs a thread. A
    // scope ends when both are done; that is why they may borrow variables of this function.
    let result = thread::scope(|scope| {
        scope.spawn(|| {
            let _ = receive(lines, tray, spotify);
            hang_up(&stream);
        });
        let result = log.iter().try_for_each(|m| send(&stream, m)).and_then(|()| deliver(&stream, outbox));
        hang_up(&stream);
        result
    });
    End::Broken(result.err().unwrap_or_else(|| ErrorKind::ConnectionAborted.into()))
}

/// Both threads call it, and the one that still waits for the network wakes up with an error.
fn hang_up(stream: &TcpStream) {
    let _ = stream.shutdown(Shutdown::Both);
}

fn connect(app: &AppHandle, tray: &Tray) -> std::result::Result<(TcpStream, BufReader<TcpStream>), End> {
    let mut settings = Settings::load(app);
    let address = find(&settings.controller)?;
    let stream = TcpStream::connect_timeout(&address, CONNECT_WITHIN)?;
    stream.set_nodelay(true)?; // a small message goes out at once
    stream.set_write_timeout(Some(SILENCE_IS_GONE))?;
    stream.set_read_timeout(Some(PERSON_ANSWERS_WITHIN))?;

    let name = std::env::var("COMPUTERNAME").unwrap_or_else(|_| "PC".into());
    send(&stream, &ToController::Hello { name, token: settings.token.clone() })?;
    let mut lines = BufReader::new(stream.try_clone()?);
    loop {
        match read(&mut lines)? {
            FromController::Waiting => tray.waiting_for_permission(),
            FromController::Refused => return Err(End::Refused),
            FromController::Welcome { token } => {
                if token.is_some() {
                    settings.token = token;
                    settings.save(app)?;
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

/// From the controller. Returns when the connection is over.
fn receive(mut lines: BufReader<TcpStream>, tray: &Tray, spotify: &Sender<Command>) -> Result<()> {
    loop {
        match read(&mut lines)? {
            FromController::Volume { steps } => {
                let _ = spotify.send(Command::Volume(steps));
            }
            FromController::Screen { source, manual, online, speaker } => {
                tray.screen(source, manual, &online, &speaker);
            }
            _ => {}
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
