import { useLayoutEffect, useRef, useState } from "react";

/**
 * Returns a function that calls `send` at most once in so many milliseconds. The first value goes out
 * at once and the last one is never lost, only values between them are left out.
 */
export function useThrottled<T>(send: (value: T) => void, milliseconds: number) {
  // Every drawing of the component brings a new `send`. The timer has to call the newest one.
  const newest = useRef(send);
  useLayoutEffect(() => {
    newest.current = send;
  });
  const [throttled] = useState(() => throttle((value: T) => newest.current(value), milliseconds));
  return throttled;
}

function throttle<T>(send: (value: T) => void, milliseconds: number) {
  let sentAt = -Infinity;
  let waiting: { value: T } | null = null;

  function sendNow(value: T) {
    sentAt = performance.now();
    waiting = null;
    send(value);
  }

  return (value: T) => {
    if (waiting) {
      waiting.value = value; // the timer is running already and takes the newest value
      return;
    }
    const wait = sentAt + milliseconds - performance.now();
    if (wait <= 0) {
      sendNow(value);
    } else {
      const last = (waiting = { value });
      setTimeout(() => sendNow(last.value), wait);
    }
  };
}
