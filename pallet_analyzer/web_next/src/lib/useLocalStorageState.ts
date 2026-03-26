import { Dispatch, SetStateAction, useCallback, useState } from "react";

export function useLocalStorageState<T>(
  key: string,
  initialValue: T | (() => T)
): [T, Dispatch<SetStateAction<T>>, boolean] {
  const readInitial = (): { value: T; hasStored: boolean } => {
    const fallback = typeof initialValue === "function" ? (initialValue as () => T)() : initialValue;
    if (typeof window === "undefined") {
      return { value: fallback, hasStored: false };
    }
    try {
      const raw = window.localStorage.getItem(key);
      if (raw === null) {
        return { value: fallback, hasStored: false };
      }
      return { value: JSON.parse(raw) as T, hasStored: true };
    } catch {
      return { value: fallback, hasStored: false };
    }
  };

  const init = readInitial();
  const [value, setValue] = useState<T>(init.value);
  const [hasStored] = useState<boolean>(init.hasStored);

  const setPersisted = useCallback(
    (next: SetStateAction<T>) => {
      setValue((prev) => {
        const resolved = typeof next === "function" ? (next as (p: T) => T)(prev) : next;
        if (typeof window !== "undefined") {
          try {
            window.localStorage.setItem(key, JSON.stringify(resolved));
          } catch {
            // ignore storage write failures
          }
        }
        return resolved;
      });
    },
    [key]
  );

  return [value, setPersisted, hasStored];
}

