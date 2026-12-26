//! Two short taps on the right Ctrl key open the window, two more close it.
//!
//! Windows would also tell us about every key that is pressed anywhere, but then all passwords would
//! come through here. So we only look at this one key again and again.

use std::thread;
use std::time::{Duration, Instant};

use windows::Win32::UI::Input::KeyboardAndMouse::{GetAsyncKeyState, VK_CONTROL, VK_RCONTROL};

use crate::window;

const LOOK_EVERY: Duration = Duration::from_millis(20);
/// Whoever holds the key longer has something else in mind.
const TAP: Duration = Duration::from_millis(300);
/// From the end of the first tap to the end of the second.
const SECOND_WITHIN: Duration = Duration::from_millis(500);

pub fn start(window: window::Handle) {
    thread::spawn(move || {
        let mut was_down = false;
        let mut pressed_at = None; // `None` while the key is down: this is not a tap
        let mut tapped_at: Option<Instant> = None;
        loop {
            thread::sleep(LOOK_EVERY);
            let now = Instant::now();
            let is_down = is_down(VK_RCONTROL.0);
            if is_down && !was_down {
                pressed_at = Some(now);
            }
            if is_down && is_shortcut() {
                pressed_at = None;
            }
            if was_down && !is_down {
                let is_tap = pressed_at.take().is_some_and(|at| now - at < TAP);
                let is_second = tapped_at.take().is_some_and(|at| now - at < SECOND_WITHIN);
                if is_tap && is_second {
                    window.hotkey();
                } else if is_tap {
                    tapped_at = Some(now);
                }
            }
            was_down = is_down;
        }
    });
}

/// Is any other key down, as in Ctrl+C? Which one does not matter. The numbers below 8 are the buttons of
/// the mouse, and the right Ctrl key is also "a Ctrl key".
fn is_shortcut() -> bool {
    (8..=254).filter(|key| ![VK_CONTROL.0, VK_RCONTROL.0].contains(key)).any(is_down)
}

fn is_down(key: u16) -> bool {
    // The highest bit says it, and that is the one that makes a number negative.
    unsafe { GetAsyncKeyState(key.into()) < 0 }
}
