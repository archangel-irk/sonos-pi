//! What is new in a version, in words that are certainly ours.
//!
//! The installer of an update is signed, but `latest.json`, the file on GitHub that speaks of it, is
//! not. Whoever gets hold of GitHub could write "download the update from ..." into it, and our own
//! window would show that. So the words are signed too, with the same key as the installer:
//!
//! ```text
//! { "version": ..., "platforms": ...,                              the updater of Tauri reads these
//!   "announcement": { "text": "{\"version\": ...}", "signature": ... } }            and this is ours
//! ```
//!
//! The text is JSON inside of JSON on purpose. A signature fits only the exact letters that were
//! signed, and the same JSON could be written in many ways.

use base64::{Engine, engine::general_purpose::STANDARD as BASE64};
use minisign_verify::{PublicKey, Signature};
use serde::Deserialize;
use serde_json::Value;

#[derive(Deserialize)]
pub struct Announcement {
    pub version: String,
    /// The address of the installer.
    pub url: String,
    /// What is new, one line for each thing.
    pub notes: String,
}

/// `None`: there is no announcement in `latest.json`, or it was not signed with our key. Then nothing
/// in that file is worth showing.
pub fn read(latest: &Value, public_key: &str) -> Option<Announcement> {
    let announcement = latest.get("announcement")?;
    let text = announcement.get("text")?.as_str()?;
    let signature = unpack(announcement.get("signature")?.as_str()?)?;

    let key = PublicKey::decode(&unpack(public_key)?).ok()?;
    let is_old_kind_allowed = false; // of signature: ours never were
    key.verify(text.as_bytes(), &Signature::decode(&signature).ok()?, is_old_kind_allowed).ok()?;

    serde_json::from_str(text).ok()
}

/// Keys and signatures are small text files. Tauri wants them packed into a single line of base64.
fn unpack(file: &str) -> Option<String> {
    String::from_utf8(BASE64.decode(file).ok()?).ok()
}
