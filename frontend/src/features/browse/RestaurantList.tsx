"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { FoodPhoto } from "@/components/FoodPhoto";
import { useSession } from "@/features/auth/UserProvider";
import { api, messageOf } from "@/lib/api";
import type { RestaurantCard } from "@/lib/types";

export function RestaurantList() {
  const { user } = useSession();
  const [places, setPlaces] = useState<RestaurantCard[] | null>(null);
  const [filter, setFilter] = useState("");
  const [error, setError] = useState("");
  useEffect(() => {
    api<RestaurantCard[]>("/browse").then(setPlaces, (e) => setError(messageOf(e)));
  }, []);

  const wanted = filter.trim().toLowerCase();
  const shown = places?.filter((r) => `${r.name} ${r.cuisine}`.toLowerCase().includes(wanted));
  return (
    <main className="mx-auto max-w-5xl px-4 py-8">
      <h1 className="font-display text-3xl font-bold">Restaurants in {user?.profile.city}</h1>
      <p className="mt-1 text-lg text-soft">
        {places ? `${places.length} restaurants, ${places.filter((r) => r.is_open).length} open. ` : ""}
        For another city, change yours in{" "}
        <Link href="/settings" className="font-semibold text-leaf underline underline-offset-2">
          Settings
        </Link>
        .
      </p>
      <input
        className="field mt-6"
        aria-label="Filter by restaurant or cuisine"
        placeholder="Filter by restaurant or cuisine"
        value={filter}
        onChange={(e) => setFilter(e.target.value)}
      />
      {error && <p role="alert" className="mt-4 text-chilli">{error}</p>}
      {!places && !error && <p className="mt-6 text-soft">Loading…</p>}
      {shown?.length === 0 && <p className="mt-6 text-soft">No restaurant or cuisine matches that. To find a dish, ask Genie.</p>}
      <ul className="mt-6 grid gap-3 md:grid-cols-2">
        {shown?.map((r) => (
          <li key={r.restaurant_id}>
            <Link href={`/browse/${r.restaurant_id}`} className="flex h-full items-center gap-4 rounded-lg border border-transparent bg-paper p-3 hover:border-leaf">
              <FoodPhoto url={r.image_url} className={`size-24 ${r.is_open ? "" : "opacity-50"}`} />
              <div className="min-w-0">
                <p className="text-lg leading-snug font-semibold">{r.name}</p>
                <p className="text-soft">
                  {r.cuisine}, rated {r.rating}, {r.travel_minutes} min away
                </p>
                {r.is_open ? (
                  <p className="text-soft">
                    {r.suitable_count} of {r.dish_count} dishes suit you
                  </p>
                ) : (
                  <p className="font-semibold text-chilli">Closed right now</p>
                )}
              </div>
            </Link>
          </li>
        ))}
      </ul>
    </main>
  );
}
