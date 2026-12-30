import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";
import {
  fetchCurrentUser,
  loginUser,
  logoutUser,
  registerCustomer,
} from "@/features/auth/api/authApi";
import type {
  AuthTokenResponse,
  LoginPayload,
  MembershipSummary,
  RegisterPayload,
  UserProfile,
} from "@/features/auth/types/auth";
import { registerUnauthorizedHandler } from "@/lib/apiClient";
import {
  clearTokens,
  getAccessToken,
  getActiveMembershipId,
  getRefreshToken,
  setActiveMembershipId,
  setTokens,
} from "@/lib/authStorage";

interface AuthContextValue {
  user: UserProfile | null;
  isLoading: boolean;
  isAuthenticated: boolean;
  activeMembership: MembershipSummary | null;
  setActiveMembership: (membershipId: string) => void;
  applyAuthResponse: (response: AuthTokenResponse) => void;
  refreshProfile: () => Promise<UserProfile | null>;
  login: (payload: LoginPayload) => Promise<UserProfile>;
  register: (payload: RegisterPayload) => Promise<UserProfile>;
  logout: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

function resolveMembership(
  user: UserProfile | null,
  preferredId: string | null,
): MembershipSummary | null {
  if (!user || user.memberships.length === 0) {
    return null;
  }
  const activeList = user.memberships.filter(
    (m) => m.is_active && m.tenant_status === "active",
  );
  const candidates = activeList.length > 0 ? activeList : user.memberships;
  if (preferredId) {
    const match = candidates.find((m) => m.membership_id === preferredId);
    if (match) {
      return match;
    }
  }
  return candidates[0];
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<UserProfile | null>(null);
  const [isLoading, setIsLoading] = useState<boolean>(true);
  const [activeMembershipId, setActiveMembershipIdState] = useState<string | null>(() =>
    getActiveMembershipId(),
  );

  const clearSession = useCallback(() => {
    clearTokens();
    setUser(null);
    setActiveMembershipIdState(null);
  }, []);

  useEffect(() => {
    registerUnauthorizedHandler(clearSession);
    return () => registerUnauthorizedHandler(null);
  }, [clearSession]);

  const syncMembershipSelection = useCallback(
    (profile: UserProfile | null) => {
      const resolved = resolveMembership(profile, activeMembershipId);
      const nextId = resolved?.membership_id ?? null;
      setActiveMembershipIdState(nextId);
      setActiveMembershipId(nextId);
    },
    [activeMembershipId],
  );

  const refreshProfile = useCallback(async (): Promise<UserProfile | null> => {
    if (!getAccessToken() && !getRefreshToken()) {
      setUser(null);
      setActiveMembershipIdState(null);
      return null;
    }
    try {
      const profile = await fetchCurrentUser();
      setUser(profile);
      const resolved = resolveMembership(profile, getActiveMembershipId());
      setActiveMembershipIdState(resolved?.membership_id ?? null);
      setActiveMembershipId(resolved?.membership_id ?? null);
      return profile;
    } catch {
      clearSession();
      return null;
    }
  }, [clearSession]);

  useEffect(() => {
    let active = true;
    const bootstrap = async () => {
      if (getAccessToken() || getRefreshToken()) {
        await refreshProfile();
      }
      if (active) {
        setIsLoading(false);
      }
    };
    void bootstrap();
    return () => {
      active = false;
    };
  }, [refreshProfile]);

  const applyAuthResponse = useCallback(
    (response: AuthTokenResponse) => {
      setTokens(response.access_token, response.refresh_token);
      setUser(response.user);
      syncMembershipSelection(response.user);
    },
    [syncMembershipSelection],
  );

  const login = useCallback(
    async (payload: LoginPayload): Promise<UserProfile> => {
      const res = await loginUser(payload);
      applyAuthResponse(res);
      return res.user;
    },
    [applyAuthResponse],
  );

  const register = useCallback(
    async (payload: RegisterPayload): Promise<UserProfile> => {
      const res = await registerCustomer(payload);
      applyAuthResponse(res);
      return res.user;
    },
    [applyAuthResponse],
  );

  const logout = useCallback(async () => {
    const refreshToken = getRefreshToken();
    try {
      if (refreshToken) {
        await logoutUser(refreshToken);
      }
    } catch {
      // Clear local session regardless of network failure.
    } finally {
      clearSession();
    }
  }, [clearSession]);

  const setActiveMembership = useCallback(
    (membershipId: string) => {
      if (!user) return;
      const found = user.memberships.find((m) => m.membership_id === membershipId);
      if (found) {
        setActiveMembershipIdState(found.membership_id);
        setActiveMembershipId(found.membership_id);
      }
    },
    [user],
  );

  const activeMembership = useMemo(
    () => resolveMembership(user, activeMembershipId),
    [user, activeMembershipId],
  );

  const value = useMemo<AuthContextValue>(
    () => ({
      user,
      isLoading,
      isAuthenticated: Boolean(user),
      activeMembership,
      setActiveMembership,
      applyAuthResponse,
      refreshProfile,
      login,
      register,
      logout,
    }),
    [
      user,
      isLoading,
      activeMembership,
      setActiveMembership,
      applyAuthResponse,
      refreshProfile,
      login,
      register,
      logout,
    ],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error("useAuth must be used inside AuthProvider");
  }
  return ctx;
}
