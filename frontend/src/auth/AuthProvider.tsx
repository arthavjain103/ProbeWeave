import { useQuery, useQueryClient } from "@tanstack/react-query";
import { createContext, useCallback, useContext, useMemo, type ReactNode } from "react";

import { api, setCsrfToken } from "../lib/api";
import type { Session } from "../lib/types";

interface AuthContextValue {
  authenticated: boolean;
  isLoading: boolean;
  login: (password: string) => Promise<void>;
  logout: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

async function fetchSession(): Promise<Session> {
  const session = await api<Session>("/auth/me");
  setCsrfToken(session.authenticated ? session.csrf_token : null);
  return session;
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const queryClient = useQueryClient();
  const { data, isLoading } = useQuery({
    queryKey: ["auth", "me"],
    queryFn: fetchSession,
    retry: false,
    staleTime: 30_000,
  });

  const login = useCallback(
    async (password: string) => {
      const session = await api<Session>("/auth/login", {
        method: "POST",
        body: JSON.stringify({ password }),
      });
      setCsrfToken(session.csrf_token);
      queryClient.setQueryData(["auth", "me"], session);
      await queryClient.invalidateQueries();
    },
    [queryClient],
  );

  const logout = useCallback(async () => {
    try {
      await api<Session>("/auth/logout", { method: "POST" });
    } finally {
      setCsrfToken(null);
      queryClient.clear();
    }
  }, [queryClient]);

  const value = useMemo<AuthContextValue>(
    () => ({ authenticated: data?.authenticated ?? false, isLoading, login, logout }),
    [data, isLoading, login, logout],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used within AuthProvider");
  return ctx;
}
