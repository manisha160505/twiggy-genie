"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState, type FormEvent } from "react";
import { Wordmark } from "@/components/Wordmark";
import { api, messageOf } from "@/lib/api";
import type { Profile, User } from "@/lib/types";
import { ProfileFields } from "./ProfileFields";
import { useSession } from "./UserProvider";

const START: Profile = { diet: "veg", allergens: [], budget: 500, city: "Bengaluru", area: "City centre", address_line: "" };

export function AuthForm({ mode }: { mode: "login" | "signup" }) {
  const joining = mode === "signup";
  const { user, waking, setUser } = useSession();
  const router = useRouter();
  const [profile, setProfile] = useState(START);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (user) router.replace("/");
  }, [user, router]);

  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = Object.fromEntries(new FormData(e.currentTarget)) as Record<string, string>;
    setBusy(true);
    setError("");
    try {
      const { name, email, password } = form;
      setUser(
        joining
          ? await api<User>("/auth/signup", { json: { name, email, password, profile } })
          : await api<User>("/auth/login", { json: { email, password } }),
      );
    } catch (err) {
      setError(messageOf(err));
      setBusy(false);
    }
  }

  return (
    <main className="mx-auto grid min-h-dvh max-w-6xl gap-10 px-5 py-8 lg:grid-cols-[1fr_1.1fr] lg:items-center lg:gap-16">
      <section>
        <Wordmark />
        <h1 className="mt-8 max-w-md font-display text-4xl leading-tight font-bold sm:text-5xl">Say what you feel like. Genie orders it right.</h1>
        <p className="mt-4 max-w-md text-lg text-soft">
          Your diet and allergies are checked on every dish, and nothing is ordered until you say yes.
        </p>
      </section>
      <form onSubmit={submit} className="space-y-5 rounded-lg bg-paper p-6 sm:p-8">
        <h2 className="font-display text-2xl font-bold">{joining ? "Create your account" : "Log in"}</h2>
        {waking && (
          <p role="status" className="rounded-md bg-leaf-tint px-3 py-2">
            Waking up the kitchen. This can take up to a minute, and you can fill this in meanwhile.
          </p>
        )}
        {joining && (
          <label className="block font-semibold">
            Name
            <input className="field mt-1 font-normal" name="name" autoComplete="name" required maxLength={60} />
          </label>
        )}
        <div className={joining ? "grid gap-4 sm:grid-cols-2" : "space-y-5"}>
          <label className="block font-semibold">
            Email
            <input className="field mt-1 font-normal" name="email" type="email" autoComplete="email" required />
          </label>
          <label className="block font-semibold">
            Password
            <input
              className="field mt-1 font-normal"
              name="password"
              type="password"
              autoComplete={joining ? "new-password" : "current-password"}
              minLength={joining ? 8 : 1}
              required
              aria-describedby={joining ? "password-hint" : undefined}
            />
            {joining && (
              <span id="password-hint" className="text-sm font-normal text-soft">
                At least 8 characters
              </span>
            )}
          </label>
        </div>
        {joining && <ProfileFields value={profile} onChange={setProfile} />}
        {error && (
          <p role="alert" className="rounded-md bg-chilli-tint px-3 py-2 text-chilli">
            {error}
          </p>
        )}
        <button className="btn-main w-full" disabled={busy}>
          {joining ? "Create account" : "Log in"}
        </button>
        <p className="text-soft">
          {joining ? "Already have an account? " : "New to Twiggy? "}
          <Link className="font-semibold text-leaf underline underline-offset-2" href={joining ? "/login" : "/signup"}>
            {joining ? "Log in" : "Create an account"}
          </Link>
        </p>
      </form>
    </main>
  );
}
