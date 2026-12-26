//! The sound of Spotify, for the savers of the controller that move with the music.
//!
//! Windows can record what a single program plays, "process loopback": not the microphone and nothing
//! of the other programs. We take the documented way,
//! <https://github.com/microsoft/Windows-classic-samples/tree/main/Samples/ApplicationLoopback>
//!
//! Thirty times a second the newest 43 milliseconds go to the controller. That is a little more than
//! the time from one message to the next, so they overlap: nothing is kept for later, and a message
//! that is left out is only one picture less. While the controller does not listen, the thread sleeps.

use std::mem::{ManuallyDrop, size_of_val};
use std::sync::Arc;
use std::sync::mpsc::{self, Receiver, Sender, SyncSender};
use std::time::Duration;
use std::{ptr, slice, thread};

use base64::{Engine, engine::general_purpose::STANDARD as BASE64};
use windows::Win32::Foundation::E_POINTER;
use windows::Win32::Media::Audio::{
    AUDCLNT_BUFFERFLAGS_SILENT, AUDCLNT_SHAREMODE_SHARED, AUDCLNT_STREAMFLAGS_AUTOCONVERTPCM,
    AUDCLNT_STREAMFLAGS_LOOPBACK, AUDCLNT_STREAMFLAGS_SRC_DEFAULT_QUALITY, AUDIOCLIENT_ACTIVATION_PARAMS,
    AUDIOCLIENT_ACTIVATION_PARAMS_0, AUDIOCLIENT_ACTIVATION_TYPE_PROCESS_LOOPBACK,
    AUDIOCLIENT_PROCESS_LOOPBACK_PARAMS, ActivateAudioInterfaceAsync, IActivateAudioInterfaceAsyncOperation,
    IActivateAudioInterfaceCompletionHandler, IActivateAudioInterfaceCompletionHandler_Impl,
    IAudioCaptureClient, IAudioClient, PROCESS_LOOPBACK_MODE_INCLUDE_TARGET_PROCESS_TREE,
    VIRTUAL_AUDIO_DEVICE_PROCESS_LOOPBACK, WAVE_FORMAT_PCM, WAVEFORMATEX,
};
use windows::Win32::System::Com::StructuredStorage::PROPVARIANT;
use windows::Win32::System::Com::{BLOB, COINIT_MULTITHREADED, CoInitializeEx};
use windows::Win32::System::Variant::VT_BLOB;
use windows::core::{HRESULT, Interface, Ref, Result, implement};

use crate::messages::ToController;
use crate::volume::SpotifyVolume;

// The controller counts on these two numbers, see `savers/sound.py`.
const RATE: u32 = 24_000; // samples a second
const SAMPLES: usize = 1024; // in one message

const SEND_EVERY: Duration = Duration::from_millis(33);
const TRY_AGAIN_AFTER: Duration = Duration::from_secs(5);
/// How much Windows keeps for us until we take it, in units of 100 nanoseconds: a second.
const KEEP: i64 = 10_000_000;

/// `orders` says from when on the controller listens, and when it has heard enough.
pub fn start(orders: Receiver<bool>, controller: SyncSender<ToController>) {
    thread::spawn(move || {
        let mut said = String::new();
        // Here the thread sleeps while nobody listens.
        while let Ok(mut is_on) = orders.recv() {
            while is_on {
                let Err(error) = send(&orders, &controller) else { break };
                // It is tried again and again, but the journal needs the reason only once.
                let text = format!("Sound: {error}");
                if text != said {
                    let _ = controller.try_send(ToController::Log { text: text.clone() });
                    said = text;
                }
                is_on = orders.recv_timeout(TRY_AGAIN_AFTER).unwrap_or(true);
            }
        }
    });
}

/// Returns `Ok` when the controller has heard enough.
fn send(orders: &Receiver<bool>, controller: &SyncSender<ToController>) -> Result<()> {
    // SAFETY: each thread that uses COM says so first. A second time on one thread is harmless.
    unsafe { CoInitializeEx(None, COINIT_MULTITHREADED) }.ok()?;
    let mut spotify = SpotifyVolume::default();
    let mut recording: Option<Recording> = None;
    let mut newest = vec![0; SAMPLES];
    let ticket = Arc::new(());

    while orders.try_iter().last() != Some(false) {
        // Spotify may have been closed and started again since the last time. Then it is another process.
        let process = spotify.process()?;
        if process != recording.as_ref().map(|recording| recording.process) {
            recording = process.map(Recording::start).transpose()?;
        }
        let mut heard = match &recording {
            Some(recording) => recording.read()?,
            None => Vec::new(),
        };
        if heard.is_empty() {
            heard.resize(SAMPLES, 0); // Windows records no silence, it records nothing
        }
        newest.extend(heard);
        newest.drain(..newest.len() - SAMPLES);

        // Only when the last one is gone, and its ticket with it. If the network is slow, thirty a second
        // would fill the outbox, and then a click in the window finds no room there and is lost.
        if Arc::strong_count(&ticket) == 1 {
            let bytes: Vec<u8> = newest.iter().flat_map(|sample| sample.to_le_bytes()).collect();
            let samples = BASE64.encode(bytes);
            let _ = controller.try_send(ToController::Sound { samples, ticket: ticket.clone() });
        }
        // Not `orders.recv_timeout`: Windows rounds that up to steps of 16 milliseconds, and the picture
        // would jerk. `sleep` is exact.
        thread::sleep(SEND_EVERY);
    }
    Ok(())
}

/// What one process plays, from the moment of `start` on. It ends when it is dropped.
struct Recording {
    process: u32,
    packets: IAudioCaptureClient,
    _client: IAudioClient, // never used again, but without it nothing is recorded
}

impl Recording {
    fn start(process: u32) -> Result<Self> {
        // Two channels with 16 bits, as in the example of Microsoft. This client cannot say which
        // formats it knows (`GetMixFormat` is "not implemented"), so better one that is well tried.
        let channels = 2;
        let bytes = channels * size_of::<i16>() as u16; // of one moment, in all channels
        let format = WAVEFORMATEX {
            wFormatTag: WAVE_FORMAT_PCM as u16,
            nChannels: channels,
            nSamplesPerSec: RATE,
            nAvgBytesPerSec: RATE * u32::from(bytes),
            nBlockAlign: bytes,
            wBitsPerSample: i16::BITS as u16,
            cbSize: 0,
        };
        let client = open(process)?;
        // SAFETY: `Initialize` only reads the format, and it lives until the end of this function.
        unsafe {
            client.Initialize(
                AUDCLNT_SHAREMODE_SHARED,
                AUDCLNT_STREAMFLAGS_LOOPBACK
                    | AUDCLNT_STREAMFLAGS_AUTOCONVERTPCM // from the format of Spotify into ours
                    | AUDCLNT_STREAMFLAGS_SRC_DEFAULT_QUALITY,
                KEEP,
                0,
                &format,
                None,
            )?;
            let packets = client.GetService()?;
            client.Start()?;
            Ok(Recording { process, packets, _client: client })
        }
    }

    /// Everything since the last time, as one channel.
    fn read(&self) -> Result<Vec<i16>> {
        let mut heard = Vec::new();
        // SAFETY: between `GetBuffer` and `ReleaseBuffer` the packet belongs to us, and it has as many
        // pairs of samples as `length` says.
        unsafe {
            while self.packets.GetNextPacketSize()? > 0 {
                let (mut data, mut length, mut flags) = (ptr::null_mut(), 0, 0);
                self.packets.GetBuffer(&mut data, &mut length, &mut flags, None, None)?;
                // Sometimes there is no packet after all, and Windows calls that a success. OBS crashed on
                // it: https://github.com/obsproject/obs-studio/issues/14361
                if data.is_null() {
                    break;
                }
                if flags & AUDCLNT_BUFFERFLAGS_SILENT.0 as u32 == 0 {
                    let pairs = slice::from_raw_parts(data.cast::<[i16; 2]>(), length as usize);
                    heard.extend(pairs.iter().map(|&[left, right]| left.midpoint(right)));
                } else {
                    // Then nobody has filled the packet, and anything may be in it.
                    heard.resize(heard.len() + length as usize, 0);
                }
                self.packets.ReleaseBuffer(length)?;
            }
        }
        Ok(heard)
    }
}

/// Asks Windows for the sound of a process and of those that it has started: Spotify is many.
fn open(process: u32) -> Result<IAudioClient> {
    let mut wish = AUDIOCLIENT_ACTIVATION_PARAMS {
        ActivationType: AUDIOCLIENT_ACTIVATION_TYPE_PROCESS_LOOPBACK,
        Anonymous: AUDIOCLIENT_ACTIVATION_PARAMS_0 {
            ProcessLoopbackParams: AUDIOCLIENT_PROCESS_LOOPBACK_PARAMS {
                TargetProcessId: process,
                ProcessLoopbackMode: PROCESS_LOOPBACK_MODE_INCLUDE_TARGET_PROCESS_TREE,
            },
        },
    };
    // The wish travels in an envelope for all kinds of things, here "some bytes". `ManuallyDrop`,
    // because an envelope that is dropped frees its content, and Windows never allocated ours.
    let mut envelope = ManuallyDrop::new(PROPVARIANT::default());
    let (answered, answer) = mpsc::channel();
    let handler: IActivateAudioInterfaceCompletionHandler = Answered(answered).into();
    // SAFETY: `wish` and `envelope` live until Windows has answered, and the type in `vt` is that of
    // the field we fill in.
    unsafe {
        let content = &mut *envelope.Anonymous.Anonymous;
        content.vt = VT_BLOB;
        content.Anonymous.blob =
            BLOB { cbSize: size_of_val(&wish) as u32, pBlobData: (&raw mut wish).cast() };
        let operation = ActivateAudioInterfaceAsync(
            VIRTUAL_AUDIO_DEVICE_PROCESS_LOOPBACK,
            &IAudioClient::IID,
            Some(&*envelope),
            &handler,
        )?;
        let _ = answer.recv();

        let (mut result, mut client) = (HRESULT(0), None);
        operation.GetActivateResult(&mut result, &mut client)?;
        result.ok()?;
        client.ok_or(E_POINTER)?.cast()
    }
}

/// Windows calls it from a thread of its own when the client is ready. It demands an object that any
/// thread may call, an "agile" one: `implement` makes only such.
#[implement(IActivateAudioInterfaceCompletionHandler)]
struct Answered(Sender<()>);

impl IActivateAudioInterfaceCompletionHandler_Impl for Answered_Impl {
    fn ActivateCompleted(&self, _: Ref<IActivateAudioInterfaceAsyncOperation>) -> Result<()> {
        let _ = self.0.send(());
        Ok(())
    }
}
