import { createContext, ReactNode, useContext, useEffect, useMemo, useState } from "react";
import { clearStoredAuthTokens, getAuthStatus, getMe, getStoredAccessToken, lockApp, login, logout, reauth as reauthRequest, resetLoginPassword, setupAuth } from "./api";
import type { AuthStatus, AuthUser } from "./types";

type AuthContextValue = {
  status: AuthStatus | null;
  user: AuthUser | null;
  isLoading: boolean;
  isAuthenticated: boolean;
  needsSetup: boolean;
  sessionExpired: boolean;
  reauthRequired: boolean;
  setup: (payload: { username: string; password: string; display_name?: string | null; device_name?: string | null }) => Promise<void>;
  signIn: (payload: { username: string; password: string; device_name?: string | null; trusted_device?: boolean }) => Promise<void>;
  resetPassword: (payload: { username?: string | null; reset_code?: string | null; new_password: string; device_name?: string | null; trusted_device?: boolean }) => Promise<void>;
  signOut: () => Promise<void>;
  lock: () => Promise<void>;
  reauthenticate: (password: string) => Promise<void>;
  clearReauthRequired: () => void;
  reload: () => Promise<void>;
};

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [status, setStatus] = useState<AuthStatus | null>(null);
  const [user, setUser] = useState<AuthUser | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [sessionExpired, setSessionExpired] = useState(false);
  const [reauthRequired, setReauthRequired] = useState(false);

  async function reload() {
    setIsLoading(true);
    try {
      const nextStatus = await getAuthStatus();
      setStatus(nextStatus);
      if (!nextStatus.auth_enabled) {
        setUser(null);
        setSessionExpired(false);
        return;
      }
      if (!getStoredAccessToken()) {
        setUser(null);
        return;
      }
      const currentUser = await getMe();
      setUser(currentUser);
      setSessionExpired(false);
    } catch {
      setUser(null);
    } finally {
      setIsLoading(false);
    }
  }

  useEffect(() => {
    void reload();

    function handleAuthRequired() {
      clearStoredAuthTokens();
      setUser(null);
      setSessionExpired(true);
    }

    window.addEventListener("life-assistant:auth-required", handleAuthRequired);
    function handleReauthRequired() {
      setReauthRequired(true);
    }

    window.addEventListener("life-assistant:reauth-required", handleReauthRequired);
    return () => {
      window.removeEventListener("life-assistant:auth-required", handleAuthRequired);
      window.removeEventListener("life-assistant:reauth-required", handleReauthRequired);
    };
  }, []);

  const value = useMemo<AuthContextValue>(() => {
    const authEnabled = Boolean(status?.auth_enabled);
    return {
      status,
      user,
      isLoading,
      isAuthenticated: !authEnabled || Boolean(user),
      needsSetup: Boolean(status?.requires_setup),
      sessionExpired,
      reauthRequired,
      async setup(payload) {
        const response = await setupAuth(payload);
        setUser(response.user);
        setStatus({ auth_configured: true, auth_enabled: true, username: response.user.username, display_name: response.user.display_name, local_network_access_enabled: false, requires_setup: false, password_reset_available: status?.password_reset_available ?? false });
        setSessionExpired(false);
      },
      async signIn(payload) {
        const response = await login(payload);
        setUser(response.user);
        setStatus((current) => current ? { ...current, auth_configured: true, auth_enabled: true, username: response.user.username, display_name: response.user.display_name, requires_setup: false } : current);
        setSessionExpired(false);
      },
      async resetPassword(payload) {
        const response = await resetLoginPassword(payload);
        setUser(response.user);
        setStatus((current) => current ? { ...current, auth_configured: true, auth_enabled: true, username: response.user.username, display_name: response.user.display_name, requires_setup: false } : current);
        setSessionExpired(false);
        setReauthRequired(false);
      },
      async signOut() {
        await logout();
        setUser(null);
      },
      async lock() {
        await lockApp();
        setUser(null);
        setSessionExpired(false);
      },
      async reauthenticate(password: string) {
        await reauthRequest(password);
        setReauthRequired(false);
      },
      clearReauthRequired() {
        setReauthRequired(false);
      },
      reload,
    };
  }, [status, user, isLoading, sessionExpired, reauthRequired]);

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const value = useContext(AuthContext);
  if (!value) throw new Error("useAuth must be used inside AuthProvider");
  return value;
}
