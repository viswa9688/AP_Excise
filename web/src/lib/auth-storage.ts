const TOKEN_KEY = "ufir.token";

function canUseSessionStorage(): boolean {
  return typeof window !== "undefined" && typeof sessionStorage?.getItem === "function";
}

export function readToken(): string | null {
  if (!canUseSessionStorage()) {
    return null;
  }
  return sessionStorage.getItem(TOKEN_KEY);
}

export function writeToken(token: string): void {
  if (!canUseSessionStorage()) {
    return;
  }
  sessionStorage.setItem(TOKEN_KEY, token);
}

export function clearToken(): void {
  if (!canUseSessionStorage()) {
    return;
  }
  sessionStorage.removeItem(TOKEN_KEY);
}
