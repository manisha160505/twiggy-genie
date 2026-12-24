"use client";

import { usePathname, useRouter } from "next/navigation";
import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";
import { ApiError, api } from "@/lib/api";
import type { User } from "@/lib/types";

interface Session {
  user: User | null;
  loading: boolean;
  waking: boolean; // The server is slow to answer, as on free hosting after a quiet spell
  offline: boolean;
  setUser: (user: User | null) => void;
  logOut: () => Promise<void>;
}
const Context = createContext<Session | null>(null);
const SLOW_MS = 3_000;
const RETRY_MS = 4_000;
const GIVE_UP_MS = 120_000;
const isPublic = (path: string) => path === "/login" || path === "/signup" || /^\/group\/.+/.test(path);

export function UserProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);
  const [waking, setWaking] = useState(false);
  const [offline, setOffline] = useState(false);
  const router = useRouter();
  const path = usePathname();

  useEffect(() => {
    let stopped = false;
    const slow = setTimeout(() => setWaking(true), SLOW_MS);
    const started = Date.now();
    async function connect() {
      while (!stopped) {
        try {
          const me = await api<User>("/auth/me");
          if (!stopped) setUser(me);
          break;
        } catch (e) {
          if (stopped || (e instanceof ApiError && e.status === 401)) break;
          if (Date.now() - started > GIVE_UP_MS) {
            setOffline(true);
            break;
          }
          setWaking(true);
          await new Promise((done) => setTimeout(done, RETRY_MS));
        }
      }
      clearTimeout(slow);
      if (stopped) return;
      setWaking(false);
      setLoading(false);
    }
    connect();
    return () => {
      stopped = true;
      clearTimeout(slow);
    };
  }, []);

  useEffect(() => {
    if (!loading && !offline && !user && !isPublic(path)) router.replace("/login");
  }, [loading, offline, user, path, router]);

  const logOut = useCallback(async () => {
    await api("/auth/logout", { method: "POST" });
    localStorage.removeItem("conversation");
    setUser(null);
  }, []);

  return <Context value={{ user, loading, waking, offline, setUser, logOut }}>{children}</Context>;
}

export function useSession(): Session {
  const session = useContext(Context);
  if (!session) throw new Error("useSession needs UserProvider");
  return session;
}
