"use client";

import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState, type FormEvent } from "react";
import { FoodPhoto } from "@/components/FoodPhoto";
import { api, messageOf } from "@/lib/api";
import type { Restaurant } from "@/lib/types";

export const memberKey = (code: string) => `group:${code}`;

export function StartGroup() {
  const router = useRouter();
  const [query, setQuery] = useState("");
  const [limit, setLimit] = useState("");
  const [places, setPlaces] = useState<Restaurant[] | null>(null);
  const [error, setError] = useState("");

  const search = useCallback(async (text: string) => {
    try {
      const found = await api<{ restaurants: Restaurant[] }>(`/restaurants?limit=20&query=${encodeURIComponent(text)}`);
      setPlaces(found.restaurants);
      setError("");
    } catch (e) {
      setError(messageOf(e));
    }
  }, []);
  useEffect(() => {
    search("");
  }, [search]);

  async function start(id: string) {
    try {
      const made = await api<{ group: { code: string }; member_id: string }>("/groups", { json: { restaurant_id: id, per_person_limit: Number(limit) || null } });
      localStorage.setItem(memberKey(made.group.code), made.member_id);
      router.push(`/group/${made.group.code}`);
    } catch (e) {
      setError(messageOf(e));
    }
  }
  return (
    <main className="mx-auto max-w-2xl px-4 py-8">
      <h1 className="font-display text-3xl font-bold">Start a group order</h1>
      <p className="mt-1 text-lg text-soft">
        Pick a restaurant and share the link. Friends add their own dishes, each checked against their own diet and allergies.
      </p>
      <form
        className="mt-6 flex gap-2"
        onSubmit={(e: FormEvent) => {
          e.preventDefault();
          search(query);
        }}
      >
        <input className="field" aria-label="Dish or restaurant" placeholder="Dish or restaurant" value={query} onChange={(e) => setQuery(e.target.value)} />
        <button className="btn-quiet">Search</button>
      </form>
      <label className="mt-4 flex flex-wrap items-center gap-2 font-semibold">
        Limit per person in ₹ (optional)
        <input className="field w-28 font-normal" inputMode="numeric" maxLength={5} placeholder="No limit" value={limit} onChange={(e) => setLimit(e.target.value.replace(/\D/g, ""))} />
        <span className="font-normal text-soft">Food only, before delivery and GST</span>
      </label>
      {error && <p role="alert" className="mt-3 text-chilli">{error}</p>}
      {places?.length === 0 && <p className="mt-4 text-soft">No open restaurant matches that. Try another dish.</p>}
      {!!places?.length && (
        <p className="mt-4 text-soft">
          {places.length} open {places.length === 1 ? "restaurant" : "restaurants"}
        </p>
      )}
      <ul className="mt-2 divide-y divide-line rounded-lg bg-paper">
        {places?.map((r) => (
          <li key={r.restaurant_id} className="flex items-center justify-between gap-3 px-5 py-3">
            <FoodPhoto url={r.image_url} className="size-16" />
            <div className="mr-auto">
              <p className="text-lg font-semibold">{r.name}</p>
              <p className="text-soft">
                {r.cuisine}, rated {r.rating}, {r.travel_minutes} min away
              </p>
            </div>
            <button className="btn-quiet shrink-0" onClick={() => start(r.restaurant_id)} aria-label={`Start with ${r.name}`}>
              Start
            </button>
          </li>
        ))}
      </ul>
    </main>
  );
}
