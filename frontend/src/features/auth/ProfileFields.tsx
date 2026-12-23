"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import type { Diet, Profile } from "@/lib/types";

export const DIETS: { value: Diet; label: string }[] = [
  { value: "veg", label: "Veg" },
  { value: "jain", label: "Jain" },
  { value: "eggetarian", label: "Eggetarian" },
  { value: "nonveg", label: "Non-veg" },
];
const ALLERGENS = [
  ["peanut", "Peanut"],
  ["tree_nut", "Tree nuts"],
  ["dairy", "Dairy"],
  ["gluten", "Gluten"],
  ["egg", "Egg"],
  ["soy", "Soy"],
  ["shellfish", "Shellfish"],
  ["fish", "Fish"],
] as const;

const chip =
  "inline-flex min-h-11 cursor-pointer items-center rounded-md border border-line bg-paper px-3.5 font-medium hover:border-leaf has-checked:border-leaf has-checked:bg-leaf has-checked:text-white has-focus-visible:outline-2 has-focus-visible:outline-offset-2 has-focus-visible:outline-leaf";

export function DietPicker({ value, onChange }: { value: Diet; onChange: (d: Diet) => void }) {
  return (
    <fieldset>
      <legend className="mb-1.5 font-semibold">Diet</legend>
      <div className="flex flex-wrap gap-2">
        {DIETS.map((d) => (
          <label key={d.value} className={chip}>
            <input type="radio" name="diet" className="sr-only" checked={value === d.value} onChange={() => onChange(d.value)} />
            {d.label}
          </label>
        ))}
      </div>
    </fieldset>
  );
}

export function AllergenPicker({ value, onChange }: { value: string[]; onChange: (a: string[]) => void }) {
  const toggle = (a: string) => onChange(value.includes(a) ? value.filter((x) => x !== a) : [...value, a]);
  return (
    <fieldset>
      <legend className="font-semibold">Allergies</legend>
      <p className="mb-1.5 text-soft">Dishes with these can never be added to your cart.</p>
      <div className="flex flex-wrap gap-2">
        {ALLERGENS.map(([key, label]) => (
          <label key={key} className={chip}>
            <input type="checkbox" className="sr-only" checked={value.includes(key)} onChange={() => toggle(key)} />
            {label}
          </label>
        ))}
      </div>
    </fieldset>
  );
}

export function ProfileFields({ value, onChange }: { value: Profile; onChange: (p: Profile) => void }) {
  const [areas, setAreas] = useState<Record<string, string[]>>({ [value.city]: [value.area] });
  useEffect(() => {
    api<{ areas: Record<string, string[]> }>("/profile/options").then((o) => setAreas(o.areas), () => {});
  }, []);
  const set = (change: Partial<Profile>) => onChange({ ...value, ...change });

  return (
    <div className="space-y-5">
      <DietPicker value={value.diet} onChange={(diet) => set({ diet })} />
      <AllergenPicker value={value.allergens} onChange={(allergens) => set({ allergens })} />
      <div className="grid gap-4 sm:grid-cols-2">
        <label className="font-semibold">
          City
          <select className="field mt-1 font-normal" value={value.city} onChange={(e) => set({ city: e.target.value, area: "City centre" })}>
            {Object.keys(areas).map((c) => (
              <option key={c}>{c}</option>
            ))}
          </select>
        </label>
        <label className="font-semibold">
          Area
          <select className="field mt-1 font-normal" value={value.area} onChange={(e) => set({ area: e.target.value })}>
            {(areas[value.city] ?? []).map((a) => (
              <option key={a}>{a}</option>
            ))}
          </select>
        </label>
        <label className="font-semibold">
          Flat and street
          <input className="field mt-1 font-normal" maxLength={160} value={value.address_line} onChange={(e) => set({ address_line: e.target.value })} />
        </label>
        <label className="font-semibold">
          Usual budget (₹)
          <input
            className="field mt-1 font-normal"
            type="number"
            min={1}
            max={100000}
            required
            value={value.budget || ""}
            onChange={(e) => set({ budget: Number(e.target.value) })}
          />
        </label>
      </div>
    </div>
  );
}
