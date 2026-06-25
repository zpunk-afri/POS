/**
 * AuthContext — caches user + provides login/PIN/logout. Hydrates on app boot.
 */
import React, { createContext, useCallback, useContext, useEffect, useState } from "react";
import { authApi, ApiUser } from "@/src/api/client";

type AuthState = {
  user: ApiUser | null;
  loading: boolean;
  signInWithPassword: (username: string, password: string) => Promise<void>;
  signInWithPin: (user_id: string, pin: string) => Promise<void>;
  signOut: () => Promise<void>;
  refreshUser: () => Promise<void>;
};

const AuthCtx = createContext<AuthState | null>(null);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<ApiUser | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    (async () => {
      try {
        const cached = await authApi.getCachedUser();
        if (cached) {
          // Validate by hitting /me
          try {
            const fresh = await authApi.me();
            setUser(fresh);
          } catch {
            await authApi.clearLocal();
          }
        }
      } finally {
        setLoading(false);
      }
    })();
  }, []);

  const signInWithPassword = useCallback(async (username: string, password: string) => {
    const { user } = await authApi.login(username, password);
    setUser(user);
  }, []);

  const signInWithPin = useCallback(async (user_id: string, pin: string) => {
    const { user } = await authApi.pinVerify(user_id, pin);
    setUser(user);
  }, []);

  const signOut = useCallback(async () => {
    await authApi.logout();
    setUser(null);
  }, []);

  const refreshUser = useCallback(async () => {
    try {
      const fresh = await authApi.me();
      setUser(fresh);
    } catch {
      setUser(null);
    }
  }, []);

  return (
    <AuthCtx.Provider value={{ user, loading, signInWithPassword, signInWithPin, signOut, refreshUser }}>
      {children}
    </AuthCtx.Provider>
  );
}

export function useAuth(): AuthState {
  const ctx = useContext(AuthCtx);
  if (!ctx) throw new Error("useAuth must be used inside AuthProvider");
  return ctx;
}
