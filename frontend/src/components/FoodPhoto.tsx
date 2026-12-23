"use client";

import { UtensilsCrossed } from "lucide-react";
import { useState } from "react";

/** The API sends full addresses for outside clients. Here the path is enough, through our own /api proxy. */
const local = (url: string) => new URL(url, "http://twiggy").pathname;

/** Decorative, since the dish name is always beside it. A plain tile stands in when there is no photo. */
export function FoodPhoto({ url, className = "" }: { url?: string | null; className?: string }) {
  const [broken, setBroken] = useState<string | null>(null);
  if (!url || broken === url)
    return (
      <span className={`grid shrink-0 place-items-center rounded-md bg-leaf-tint text-leaf ${className}`} aria-hidden>
        <UtensilsCrossed className="size-5" />
      </span>
    );
  // eslint-disable-next-line @next/next/no-img-element
  return <img src={local(url)} alt="" loading="lazy" decoding="async" onError={() => setBroken(url)} className={`shrink-0 rounded-md bg-leaf-tint object-cover ${className}`} />;
}
