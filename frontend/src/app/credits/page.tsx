"use client";

import { useEffect, useState } from "react";
import { FoodPhoto } from "@/components/FoodPhoto";
import { Wordmark } from "@/components/Wordmark";
import { api, messageOf } from "@/lib/api";

interface Credit {
  dish: string;
  file: string;
  artist: string;
  license: string;
  license_url: string;
  source: string;
}

export default function Credits() {
  const [credits, setCredits] = useState<Credit[]>([]);
  const [error, setError] = useState("");
  useEffect(() => {
    api<Credit[]>("/food-credits").then(setCredits, (e) => setError(messageOf(e)));
  }, []);
  return (
    <main className="mx-auto max-w-2xl px-4 py-8">
      <Wordmark />
      <h1 className="mt-6 font-display text-3xl font-bold">Photo credits</h1>
      <p className="mt-1 text-lg text-soft">
        Photos show the kind of dish, not the exact plate from a restaurant. They were resized, and some are cropped on screen.
      </p>
      {error && <p role="alert" className="mt-3 text-chilli">{error}</p>}
      <ul className="mt-6 divide-y divide-line rounded-lg bg-paper">
        {credits.map((c) => (
          <li key={c.file} className="flex items-center gap-3 px-4 py-3">
            <FoodPhoto url={`/api/food/${c.file}`} className="size-16" />
            <div className="min-w-0">
              <p className="font-semibold">{c.dish}</p>
              <p className="text-soft">
                {c.artist || "Unknown author"},{" "}
                {c.license_url ? (
                  <a className="underline" href={c.license_url}>
                    {c.license}
                  </a>
                ) : (
                  c.license
                )}
                ,{" "}
                <a className="underline" href={c.source}>
                  source
                </a>
              </p>
            </div>
          </li>
        ))}
      </ul>
    </main>
  );
}
