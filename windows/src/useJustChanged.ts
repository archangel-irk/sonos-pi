import { useEffect, useState } from "react";

/** true for a moment after every change of `value`. */
export function useJustChanged(value: unknown, milliseconds: number) {
  const [settled, setSettled] = useState(value);

  useEffect(() => {
    const timer = setTimeout(() => setSettled(value), milliseconds);
    return () => clearTimeout(timer);
  }, [value, milliseconds]);

  return !Object.is(value, settled);
}
