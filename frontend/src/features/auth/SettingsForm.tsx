"use client";

import { useEffect, useState, type FormEvent } from "react";
import { api, messageOf } from "@/lib/api";
import type { Profile, User } from "@/lib/types";
import { ProfileFields } from "./ProfileFields";
import { useSession } from "./UserProvider";

function ConnectAssistant() {
  const { setUser } = useSession();
  const [access, setAccess] = useState<{ token: string; url: string } | null>(null);
  const [note, setNote] = useState("");
  const config =
    access &&
    JSON.stringify({ mcpServers: { twiggy: { url: access.url, headers: { Authorization: `Bearer ${access.token}` } } } }, null, 2);

  async function create() {
    try {
      setAccess(await api("/auth/mcp-token", { method: "POST" }));
      setNote("");
    } catch (e) {
      setNote(messageOf(e));
    }
  }
  async function copy() {
    try {
      await navigator.clipboard.writeText(config ?? "");
      setNote("Copied.");
    } catch {
      setNote("Couldn't copy. Select the text instead.");
    }
  }
  async function revoke() {
    try {
      await api("/auth/revoke-tokens", { method: "POST" });
      setUser(null);
    } catch (e) {
      setNote(messageOf(e));
    }
  }
  return (
    <section className="space-y-3 rounded-lg bg-paper p-6">
      <h2 className="font-display text-xl font-bold">Order from other assistants</h2>
      <p className="text-soft">
        Connect Cursor, Claude or any MCP app. Your diet, allergies and the final yes apply there too. Treat the token like a password.
      </p>
      {config && <pre className="overflow-x-auto rounded-md bg-ink p-4 text-sm text-white">{config}</pre>}
      <div className="flex flex-wrap items-center gap-2">
        {access ? (
          <button className="btn-quiet" onClick={copy}>
            Copy config
          </button>
        ) : (
          <button className="btn-quiet" onClick={create}>
            Create a token
          </button>
        )}
        <button className="btn text-chilli hover:underline" onClick={revoke}>
          Revoke all tokens and log out everywhere
        </button>
        <span role="status">{note}</span>
      </div>
    </section>
  );
}

interface Entry {
  at: string;
  action: string;
  outcome: string;
  code: string;
  detail: string;
  ms: number;
}

function Activity() {
  const [entries, setEntries] = useState<Entry[]>([]);
  useEffect(() => {
    api<Entry[]>("/activity").then(setEntries, () => {});
  }, []);
  if (!entries.length) return null;
  return (
    <section className="rounded-lg bg-paper p-6">
      <h2 className="font-display text-xl font-bold">What assistants did for you</h2>
      <p className="text-soft">Every tool call made with your account, by Genie or any app you connected.</p>
      <ul className="mt-3 max-h-80 divide-y divide-line overflow-y-auto" tabIndex={0} aria-label="Recent tool calls">
        {entries.map((e, i) => (
          <li key={i} className="flex flex-wrap items-baseline gap-x-3 py-2">
            <time className="rupee text-soft">
              {new Date(e.at).toLocaleString("en-IN", { day: "numeric", month: "short", hour: "numeric", minute: "2-digit" })}
            </time>
            <span className="font-mono text-sm">{e.action}</span>
            <span className={e.outcome === "ok" ? "text-soft" : "text-chilli"}>
              {e.outcome === "ok" ? `ok, ${e.ms ?? 0} ms` : `Refused. ${e.detail}`}
            </span>
          </li>
        ))}
      </ul>
    </section>
  );
}

function ProfileForm({ user }: { user: User }) {
  const { setUser } = useSession();
  const [profile, setProfile] = useState<Profile>(user.profile);
  const [note, setNote] = useState({ text: "", bad: false });
  async function save(e: FormEvent) {
    e.preventDefault();
    try {
      setUser(await api<User>("/profile", { method: "PUT", json: profile }));
      setNote({ text: "Saved.", bad: false });
    } catch (err) {
      setNote({ text: messageOf(err), bad: true });
    }
  }
  return (
    <form onSubmit={save} className="space-y-5 rounded-lg bg-paper p-6">
      <h2 className="font-display text-xl font-bold">Food and delivery</h2>
      <ProfileFields
        value={profile}
        onChange={(p) => {
          setProfile(p);
          setNote({ text: "", bad: false });
        }}
      />
      <div className="flex items-center gap-3">
        <button className="btn-main">Save changes</button>
        <span role="status" className={note.bad ? "text-chilli" : "text-leaf"}>
          {note.text}
        </span>
      </div>
    </form>
  );
}

export function SettingsForm() {
  const { user } = useSession();
  return (
    <main className="mx-auto max-w-3xl space-y-6 px-4 py-8">
      <h1 className="font-display text-3xl font-bold">Settings</h1>
      {user && <ProfileForm user={user} />}
      <ConnectAssistant />
      <Activity />
      <p className="text-soft">
        <a className="underline" href="/credits">
          Photo credits
        </a>
      </p>
    </main>
  );
}
