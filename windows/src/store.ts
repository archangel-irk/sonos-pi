import { useSyncExternalStore } from "react";

/** A value that lives outside of React, and a hook that draws a component again when it changes. */
export function createStore<T>(first: T) {
  let value = first;
  const listeners = new Set<() => void>();

  function subscribe(listener: () => void) {
    listeners.add(listener);
    return () => listeners.delete(listener);
  }

  return {
    set(next: T) {
      value = next;
      listeners.forEach((listener) => listener());
    },
    use: () => useSyncExternalStore(subscribe, () => value),
  };
}
