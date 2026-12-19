import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { api, session } from "../api/client";
import type { User } from "../api/types";

interface AuthState {
  user: User | null;
  login: (username: string, password: string) => Promise<void>;
  logout: () => Promise<void>;
  expiredNotice: boolean;
}

const Ctx = createContext<AuthState | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const qc = useQueryClient();
  const [user, setUser] = useState<User | null>(null);
  const [expiredNotice, setExpired] = useState(false);

  const clear = useCallback(() => {
    session.set(null);
    setUser(null);
    qc.cancelQueries();
    qc.clear(); // cached case data never outlives the session that fetched it
  }, [qc]);

  useEffect(() => {
    session.onUnauthorized(() => { clear(); setExpired(true); });
  }, [clear]);

  const login = useCallback(async (username: string, password: string) => {
    const t = await api.login(username, password);
    session.set(t.access_token);
    qc.clear();
    setUser(await api.me());
    setExpired(false);
  }, [qc]);

  const logout = useCallback(async () => {
    try { await api.logout(); } finally { clear(); }
  }, [clear]);

  const value = useMemo(() => ({ user, login, logout, expiredNotice }), [user, login, logout, expiredNotice]);
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export function useAuth(): AuthState {
  const v = useContext(Ctx);
  if (!v) throw new Error("useAuth outside AuthProvider");
  return v;
}

/** Query keys are scoped by owner so one analyst's cache can never serve another's view. */
export function useOwnerKey(): string {
  return `u${useAuth().user?.id ?? 0}`;
}
