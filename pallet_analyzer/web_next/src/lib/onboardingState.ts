const KEY_PREFIX = "pma_onboarding_seen:";

export function hasSeenOnboarding(userId: string): boolean {
  if (typeof window === "undefined") return true;
  return window.localStorage.getItem(`${KEY_PREFIX}${userId}`) === "1";
}

export function markOnboardingSeen(userId: string): void {
  if (typeof window === "undefined") return;
  window.localStorage.setItem(`${KEY_PREFIX}${userId}`, "1");
}

export function resetOnboardingSeen(userId: string): void {
  if (typeof window === "undefined") return;
  window.localStorage.removeItem(`${KEY_PREFIX}${userId}`);
}
