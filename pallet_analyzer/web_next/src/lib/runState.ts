const RUN_KEY = "pma_run_id";

export function getStoredRunId(): string | null {
  if (typeof window === "undefined") {
    return null;
  }
  return window.localStorage.getItem(RUN_KEY);
}

export function setStoredRunId(runId: string): void {
  if (typeof window === "undefined") {
    return;
  }
  window.localStorage.setItem(RUN_KEY, runId);
}

export function clearStoredRunId(): void {
  if (typeof window === "undefined") {
    return;
  }
  window.localStorage.removeItem(RUN_KEY);
}
