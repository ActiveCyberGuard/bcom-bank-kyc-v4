import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { api, tokenStore } from "../services/api";
import type { User } from "../types";

interface Ctx { user: User | null; loading: boolean; login: (u: string, p: string) => Promise<void>; logout: () => Promise<void> }
const AuthCtx = createContext<Ctx>(null!);
export const useAuth = () => useContext(AuthCtx);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    const drop = () => setUser(null);
    window.addEventListener("bcom:logout", drop);
    if (tokenStore.get()) api.get<User>("/api/v1/auth/me").then(setUser).catch(() => tokenStore.clear()).finally(() => setLoading(false));
    else setLoading(false);
    return () => window.removeEventListener("bcom:logout", drop);
  }, []);

  const login = useCallback(async (username: string, password: string) => {
    const r = await api.post<{ access_token: string; user: User }>("/api/v1/auth/login", { username, password });
    tokenStore.set(r.access_token);
    setUser(r.user);
  }, []);

  const logout = useCallback(async () => {
    try { await api.post("/api/v1/auth/logout"); } catch { /* token may already be invalid */ }
    tokenStore.clear();
    setUser(null);
  }, []);

  const value = useMemo(() => ({ user, loading, login, logout }), [user, loading, login, logout]);
  return <AuthCtx.Provider value={value}>{children}</AuthCtx.Provider>;
}
