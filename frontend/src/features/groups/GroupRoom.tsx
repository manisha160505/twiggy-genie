"use client";

import { Minus, Plus } from "lucide-react";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState, type FormEvent } from "react";
import { DietMark } from "@/components/DietMark";
import { FoodPhoto } from "@/components/FoodPhoto";
import { Wordmark } from "@/components/Wordmark";
import { AllergenPicker, DietPicker } from "@/features/auth/ProfileFields";
import { useSession } from "@/features/auth/UserProvider";
import { api, messageOf, rupees } from "@/lib/api";
import type { Diet, Dish, Restaurant } from "@/lib/types";
import { memberKey } from "./StartGroup";

interface Group {
  code: string;
  status: "open" | "closed";
  host_name: string;
  restaurant: Restaurant;
  per_person_limit: number | null;
  members: { name: string; spent: number; picks: { dish_id: string; name: string; price: number; quantity: number }[] }[];
}

function Join({ code, onJoin }: { code: string; onJoin: (id: string) => void }) {
  const [diet, setDiet] = useState<Diet>("veg");
  const [allergens, setAllergens] = useState<string[]>([]);
  const [error, setError] = useState("");
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const name = new FormData(e.currentTarget).get("name");
    try {
      const { member_id } = await api<{ member_id: string }>(`/groups/${code}/join`, { json: { name, diet, allergens } });
      localStorage.setItem(memberKey(code), member_id);
      onJoin(member_id);
    } catch (err) {
      setError(messageOf(err));
    }
  }
  return (
    <form onSubmit={submit} className="space-y-5 rounded-lg bg-paper p-6">
      <label className="block font-semibold">
        Your name
        <input className="field mt-1 font-normal" name="name" required maxLength={24} autoComplete="given-name" />
      </label>
      <DietPicker value={diet} onChange={setDiet} />
      <AllergenPicker value={allergens} onChange={setAllergens} />
      {error && <p role="alert" className="text-chilli">{error}</p>}
      <button className="btn-main w-full">Join and pick dishes</button>
    </form>
  );
}

export function GroupRoom({ code }: { code: string }) {
  const { user } = useSession();
  const router = useRouter();
  const [group, setGroup] = useState<Group | null>(null);
  const [member, setMember] = useState<string | null>(null);
  const [menu, setMenu] = useState<Dish[]>([]);
  const [mine, setMine] = useState<Record<string, number>>({});
  const [error, setError] = useState("");
  const [copied, setCopied] = useState(false);

  const refresh = useCallback(() => api<Group>(`/groups/${code}`).then(setGroup, (e) => setError(messageOf(e))), [code]);
  useEffect(() => {
    setMember(localStorage.getItem(memberKey(code)));
    refresh();
    const timer = setInterval(refresh, 4000);
    return () => clearInterval(timer);
  }, [code, refresh]);
  useEffect(() => {
    if (!member) return;
    api<Dish[]>(`/groups/${code}/menu`, { headers: { "X-Member-Id": member } }).then(setMenu, (e) => setError(messageOf(e)));
    setMine(JSON.parse(localStorage.getItem(`${memberKey(code)}:picks`) ?? "{}"));
  }, [code, member]);

  async function pick(dish: Dish, quantity: number) {
    try {
      setGroup(await api<Group>(`/groups/${code}/picks`, { json: { dish_id: dish.dish_id, quantity }, headers: { "X-Member-Id": member ?? "" } }));
      const next = { ...mine, [dish.dish_id]: quantity };
      setMine(next);
      localStorage.setItem(`${memberKey(code)}:picks`, JSON.stringify(next));
      setError("");
    } catch (e) {
      setError(messageOf(e));
    }
  }
  async function checkout() {
    try {
      await api(`/groups/${code}/checkout`, { method: "POST" });
      router.push("/");
    } catch (e) {
      setError(messageOf(e));
    }
  }
  async function share() {
    try {
      await navigator.clipboard.writeText(location.href);
      setCopied(true);
    } catch {
      setError("Couldn't copy. Share the address from your browser instead.");
    }
  }

  const total = group?.members.flatMap((m) => m.picks).reduce((n, p) => n + p.price * p.quantity, 0) ?? 0;
  return (
    <main className="mx-auto max-w-5xl px-4 py-6">
      <Wordmark />
      {error && <p role="alert" className="mt-4 rounded-md bg-chilli-tint px-3 py-2 text-chilli">{error}</p>}
      {group && (
        <>
          <div className="mt-6 flex flex-wrap items-end justify-between gap-3">
            <FoodPhoto url={group.restaurant.image_url} className="size-20" />
            <div className="mr-auto">
              <h1 className="font-display text-3xl font-bold">{group.restaurant.name}</h1>
              <p className="text-lg text-soft">
                Group order by {group.host_name}
                {group.per_person_limit && `, up to ${rupees(group.per_person_limit)} each`}
              </p>
            </div>
            <button className="btn-quiet" onClick={share}>
              {copied ? "Link copied" : "Copy invite link"}
            </button>
          </div>
          {group.status === "closed" ? (
            <p className="mt-6 text-lg">The host has closed this group order. Picks can no longer change.</p>
          ) : (
            <div className="mt-6 grid items-start gap-6 md:grid-cols-[1fr_320px]">
              {!member ? (
                <Join code={code} onJoin={setMember} />
              ) : (
                <ul className="divide-y divide-line rounded-lg bg-paper">
                  {menu.map((d) => {
                    const n = mine[d.dish_id] ?? 0;
                    return (
                      <li key={d.dish_id} className="flex items-center gap-3 px-4 py-3">
                        <FoodPhoto url={d.image_url} className={`size-16 ${d.safe_for_you ? "" : "opacity-50"}`} />
                        <DietMark type={d.veg_type} />
                        <div className="min-w-0 flex-1">
                          <p className={`font-medium ${d.safe_for_you ? "" : "text-soft"}`}>{d.name}</p>
                          <p className={d.safe_for_you ? "text-soft" : "text-chilli"}>{d.safe_for_you ? rupees(d.price) : d.unsafe_reason}</p>
                        </div>
                        {d.safe_for_you && (
                          <div className="flex items-center gap-2">
                            {n > 0 && (
                              <>
                                <button className="btn-quiet px-3" aria-label={`One less ${d.name}`} onClick={() => pick(d, n - 1)}>
                                  <Minus className="size-4" />
                                </button>
                                <span className="rupee w-4 text-center">{n}</span>
                              </>
                            )}
                            <button className="btn-quiet px-3" aria-label={`Add ${d.name}`} disabled={n >= 10} onClick={() => pick(d, n + 1)}>
                              <Plus className="size-4" />
                            </button>
                          </div>
                        )}
                      </li>
                    );
                  })}
                </ul>
              )}
              <section aria-label="Everyone's picks" className="bill px-5 pt-4 pb-7">
                <h2 className="font-display text-lg font-bold">Everyone&apos;s picks</h2>
                {group.members.map((m) => (
                  <div key={m.name} className="border-t border-dashed border-line py-2">
                    <p className="flex justify-between gap-2 font-semibold">
                      <span>{m.name}</span>
                      {m.picks.length > 0 && <span className="rupee">{rupees(m.spent)}</span>}
                    </p>
                    {m.picks.length ? (
                      m.picks.map((p) => (
                        <p key={p.dish_id} className="flex justify-between gap-2 text-soft">
                          <span>
                            {p.quantity} × {p.name}
                          </span>
                          <span className="rupee">{rupees(p.price * p.quantity)}</span>
                        </p>
                      ))
                    ) : (
                      <p className="text-soft">Still choosing</p>
                    )}
                  </div>
                ))}
                <p className="flex justify-between border-t border-ink pt-2 font-bold">
                  <span>Items</span>
                  <span className="rupee">{rupees(total)}</span>
                </p>
                {user && member && (
                  <button className="btn-main mt-4 w-full" disabled={!total} onClick={checkout}>
                    Close and move to my cart
                  </button>
                )}
              </section>
            </div>
          )}
        </>
      )}
    </main>
  );
}
