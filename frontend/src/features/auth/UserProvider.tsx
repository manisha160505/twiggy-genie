"use client";

import { usePathname, useRouter } from "next/navigation";
import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";
import { ApiError, api } from "@/lib/api";
import type { User } from "@/lib/types";

interface Session {
  user: User | null;
  loading: boolean;
  offline: boolean;
  setUser: (user: User | null) => void;
  logOut: () => Promise<void>;
}
const Context = createContext<Session | null>(null);
const isPublic = (path: string) => path === "/login" || path === "/signup" || /^\/group\/.+/.test(path);

export function UserProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);
  const [offline, setOffline] = useState(false);
  const router = useRouter();
  const path = usePathname();

  useEffect(() => {
    api<User>("/auth/me")
      .then(setUser)
      .catch((e) => setOffline(!(e instanceof ApiError && e.status === 401)))
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    if (!loading && !offline && !user && !isPublic(path)) router.replace("/login");
  }, [loading, offline, user, path, router]);

  const logOut = useCallback(async () => {
    await api("/auth/logout", { method: "POST" });
    localStorage.removeItem("conversation");
    setUser(null);
  }, []);

  return <Context value={{ user, loading, offline, setUser, logOut }}>{children}</Context>;
}

export function useSession(): Session {
  const session = useContext(Context);
  if (!session) throw new Error("useSession needs UserProvider");
  return session;
}
