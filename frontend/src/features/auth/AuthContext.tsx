import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { getAccessToken, refreshAccess, setAccessToken } from "@/lib/api";
import * as authApi from "./api";

type Ctx = { user: authApi.User | null; loading: boolean; signIn: (e: string, p: string) => Promise<void>; signOut: () => void };
const AuthCtx = createContext<Ctx>(null!);
export const useAuth = () => useContext(AuthCtx);

export function AuthProvider({ children }: { children: ReactNode }) {
  const qc = useQueryClient();
  const [user, setUser] = useState<authApi.User | null>(null);
  const [loading, setLoading] = useState(true);

  // Forget everything about the session, including cached API data, so the next person on this browser sees nothing.
  const clear = useCallback(() => { setAccessToken(null); setUser(null); qc.clear(); }, [qc]);
  const signOut = useCallback(() => { void authApi.logout(); clear(); }, [clear]);
  const signIn = useCallback(async (email: string, password: string) => {
    await authApi.login(email, password);
    setUser(await authApi.me());
  }, []);

  // On first load: use the refresh cookie (if any) to restore the session.
  useEffect(() => {
    let alive = true;
    (async () => {
      try {
        const t = getAccessToken() ?? (await refreshAccess());
        if (t) { const u = await authApi.me(); if (alive) setUser(u); }
      } catch { setAccessToken(null); }
      finally { if (alive) setLoading(false); }
    })();
    return () => { alive = false; };
  }, []);
  // The API client fires this when a request is rejected and the session cannot be renewed.
  useEffect(() => { window.addEventListener("auth:expired", signOut); return () => window.removeEventListener("auth:expired", signOut); }, [signOut]);

  return <AuthCtx.Provider value={{ user, loading, signIn, signOut }}>{children}</AuthCtx.Provider>;
}
