"use client";

import { LogOut, MessageCircle, ReceiptText, Settings, ShieldAlert, Store, Users } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import type { ReactNode } from "react";
import { useSession } from "@/features/auth/UserProvider";
import { Wordmark } from "./Wordmark";

const LINKS = [
  { href: "/", label: "Genie", icon: MessageCircle },
  { href: "/browse", label: "Browse", icon: Store },
  { href: "/group", label: "Group order", icon: Users },
  { href: "/orders", label: "Orders", icon: ReceiptText },
  { href: "/lab", label: "Attack Lab", icon: ShieldAlert },
  { href: "/settings", label: "Settings", icon: Settings },
];

export function Shell({ children }: { children: ReactNode }) {
  const path = usePathname();
  const { user, waking, offline, logOut } = useSession();
  if (offline)
    return (
      <main className="grid min-h-dvh place-content-center gap-4 p-6 text-center">
        <p className="text-lg">Twiggy can&apos;t be reached right now.</p>
        <button className="btn-main" onClick={() => location.reload()}>
          Try again
        </button>
      </main>
    );
  if (waking)
    return (
      <main className="grid min-h-dvh place-content-center justify-items-center gap-3 p-6 text-center" role="status">
        <Wordmark />
        <p className="text-lg font-semibold">Waking up the kitchen</p>
        <p className="max-w-sm text-soft">This can take up to a minute after a quiet spell. The page will open by itself.</p>
      </main>
    );
  if (!user) return <p className="p-6 text-soft">Loading…</p>;
  return (
    <div className="flex h-dvh flex-col overflow-hidden">
      <header className="flex items-center gap-6 border-b border-line bg-paper px-4 lg:px-6">
        <Link href="/" className="py-2.5" aria-label="Twiggy home">
          <Wordmark />
        </Link>
        <nav aria-label="Main" className="max-sm:fixed max-sm:inset-x-0 max-sm:bottom-0 max-sm:z-20 max-sm:border-t max-sm:border-line max-sm:bg-paper max-sm:pb-[env(safe-area-inset-bottom)]">
          <ul className="flex max-sm:justify-around sm:gap-1">
            {LINKS.map(({ href, label, icon: Icon }) => {
              const here = path === href || (href !== "/" && path.startsWith(`${href}/`));
              return (
                <li key={href}>
                  <Link
                    href={href}
                    aria-current={here ? "page" : undefined}
                    className={`flex min-h-12 items-center gap-1.5 px-1 font-medium max-sm:flex-col max-sm:justify-center max-sm:gap-0 max-sm:text-xs sm:border-b-2 sm:px-3 ${here ? "border-leaf text-leaf" : "border-transparent text-soft hover:text-ink"}`}
                  >
                    <Icon className="size-5 lg:size-4" aria-hidden />
                    <span className="whitespace-nowrap sm:max-lg:sr-only">{label}</span>
                  </Link>
                </li>
              );
            })}
          </ul>
        </nav>
        <button onClick={logOut} className="ml-auto flex min-h-11 items-center gap-1.5 text-soft hover:text-ink">
          <LogOut className="size-4" aria-hidden /> Log out
        </button>
      </header>
      <div className="relative min-h-0 flex-1 overflow-y-auto max-sm:pb-14">{children}</div>
    </div>
  );
}
