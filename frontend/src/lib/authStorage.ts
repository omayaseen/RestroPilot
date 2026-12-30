const ACCESS_TOKEN_KEY = "restropilot_access_token";
const REFRESH_TOKEN_KEY = "restropilot_refresh_token";
const ACTIVE_MEMBERSHIP_KEY = "restropilot_active_membership_id";

export function getAccessToken(): string | null {
  try {
    return window.localStorage.getItem(ACCESS_TOKEN_KEY);
  } catch {
    return null;
  }
}

export function getRefreshToken(): string | null {
  try {
    return window.localStorage.getItem(REFRESH_TOKEN_KEY);
  } catch {
    return null;
  }
}

export function setTokens(accessToken: string, refreshToken: string): void {
  try {
    window.localStorage.setItem(ACCESS_TOKEN_KEY, accessToken);
    window.localStorage.setItem(REFRESH_TOKEN_KEY, refreshToken);
  } catch {
    // Ignore storage quota or privacy-mode failures.
  }
}

export function clearTokens(): void {
  try {
    window.localStorage.removeItem(ACCESS_TOKEN_KEY);
    window.localStorage.removeItem(REFRESH_TOKEN_KEY);
    window.localStorage.removeItem(ACTIVE_MEMBERSHIP_KEY);
  } catch {
    // Ignore storage failures.
  }
}

export function getActiveMembershipId(): string | null {
  try {
    return window.localStorage.getItem(ACTIVE_MEMBERSHIP_KEY);
  } catch {
    return null;
  }
}

export function setActiveMembershipId(id: string | null): void {
  try {
    if (id) {
      window.localStorage.setItem(ACTIVE_MEMBERSHIP_KEY, id);
    } else {
      window.localStorage.removeItem(ACTIVE_MEMBERSHIP_KEY);
    }
  } catch {
    // Ignore storage failures.
  }
}
