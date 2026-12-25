import { useEffect, useRef, useState } from "react";

/**
 * A choice is shown at once, ahead of the answer from the controller.
 *
 * `truth` is what Rust says. After `choose(value)` the hook returns that value for a moment instead.
 * This does two jobs: a click has an effect without the delay of the network, and an answer that is
 * still about an older value cannot pull a slider back under the finger. Then the truth counts again,
 * so a choice that the controller did not accept goes back by itself.
 */
export function useAhead<T>(truth: T, milliseconds = 1200): [T, (value: T) => void] {
  // An object around the value, because null can be a choice too.
  const [ahead, setAhead] = useState<{ value: T } | null>(null);
  const timer = useRef<number>(undefined);

  useEffect(() => () => clearTimeout(timer.current), []);

  function choose(value: T) {
    setAhead({ value });
    clearTimeout(timer.current);
    timer.current = window.setTimeout(() => setAhead(null), milliseconds);
  }

  return [ahead ? ahead.value : truth, choose];
}
