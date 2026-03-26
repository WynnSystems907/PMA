import { apiMe, type MeResponse } from "@/lib/api";

const TOKEN_KEY = "pma_token";
const COOKIE_KEY = "pma_token";

export function getToken(): string | null {
  if (typeof window === "undefined") {
    return null;
  }
  return window.localStorage.getItem(TOKEN_KEY);
}

export function setToken(token: string): void {
  if (typeof window === "undefined") {
    return;
  }
  window.localStorage.setItem(TOKEN_KEY, token);
  document.cookie = `${COOKIE_KEY}=${encodeURIComponent(token)}; Path=/; SameSite=Lax`;
}

export function clearToken(): void {
  if (typeof window === "undefined") {
    return;
  }
  window.localStorage.removeItem(TOKEN_KEY);
  document.cookie = `${COOKIE_KEY}=; Path=/; Expires=Thu, 01 Jan 1970 00:00:00 GMT`;
}

export async function fetchMe(): Promise<MeResponse | null> {
  const token = getToken();
  if (!token) {
    return null;
  }
  try {
    return await apiMe(token);
  } catch {
    return null;
  }
}
