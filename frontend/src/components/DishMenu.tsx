"use client";

import { ChevronDown, Minus, Plus } from "lucide-react";
import { useId, useState } from "react";
import { DietMark } from "@/components/DietMark";
import { FoodPhoto } from "@/components/FoodPhoto";
import { rupees } from "@/lib/api";
import type { Dish } from "@/lib/types";

const SPICE = ["not spicy", "mild", "mild", "medium spicy", "spicy", "very spicy"];
const SIZE = / \((Regular|Large|Special|Combo)\)$/;

interface Group {
  key: string;
  name: string;
  options: Dish[];
}

/** Menus list one dish many times, in several sizes. Diet and allergens are part of the key, so a group is safe or unsafe as a whole. */
function groupDishes(dishes: Dish[]): Group[] {
  const groups = new Map<string, Group>();
  for (const dish of dishes) {
    const name = dish.name.replace(SIZE, "");
    const key = [name, dish.veg_type, dish.safe_for_you, ...dish.allergens].join("|");
    const group = groups.get(key);
    if (group) group.options.push(dish);
    else groups.set(key, { key, name, options: [dish] });
  }
  for (const group of groups.values()) group.options.sort((a, b) => b.rating - a.rating || a.price - b.price);
  return [...groups.values()];
}

interface Ordering {
  quantityOf: (dish: Dish) => number;
  onChange: (dish: Dish, quantity: number) => void;
  canOrder: boolean;
  busy: boolean;
  max?: number;
}

function Quantity({ dish, quantityOf, onChange, canOrder, busy, max = 50 }: Ordering & { dish: Dish }) {
  const n = quantityOf(dish);
  if (!canOrder || !dish.safe_for_you) return null;
  const label = `${dish.name}, ${rupees(dish.price)}, rated ${dish.rating}`;
  if (!n)
    return (
      <button className="btn-quiet shrink-0" disabled={busy} onClick={() => onChange(dish, 1)} aria-label={`Add ${label}`}>
        Add
      </button>
    );
  return (
    <div className="flex shrink-0 items-center gap-1.5">
      <button className="btn-quiet px-3" aria-label={`One less ${label}`} disabled={busy} onClick={() => onChange(dish, n - 1)}>
        <Minus className="size-4" />
      </button>
      <span className="rupee w-5 text-center" aria-live="polite">
        {n}
      </span>
      <button className="btn-quiet px-3" aria-label={`One more ${label}`} disabled={busy || n >= max} onClick={() => onChange(dish, n + 1)}>
        <Plus className="size-4" />
      </button>
    </div>
  );
}

function DishGroup({ group, ...ordering }: Ordering & { group: Group }) {
  const [open, setOpen] = useState(false);
  const listId = useId();
  const { name, options } = group;
  const [first] = options;
  const safe = first.safe_for_you;
  const single = options.length === 1;
  const chosen = options.reduce((n, d) => n + ordering.quantityOf(d), 0);
  const prices = options.map((d) => d.price);
  const low = Math.min(...prices);
  const summary = (
    <>
      <FoodPhoto url={first.image_url} className={`size-20 max-[400px]:size-16 ${safe ? "" : "opacity-50"}`} />
      <span className="min-w-0 flex-1">
        <span className={`flex items-start gap-1.5 leading-snug font-semibold ${safe ? "" : "text-soft"}`}>
          <span className="pt-0.5">
            <DietMark type={first.veg_type} />
          </span>
          {single ? first.name : name}
        </span>
        <span className="block">
          <span className="rupee font-semibold">
            {low < Math.max(...prices) && "from "}
            {rupees(low)}
          </span>
          <span className="text-soft">{single ? `, ${SPICE[first.spice_level]}, rated ${first.rating}` : `, rated up to ${first.rating}`}</span>
        </span>
        {!safe && <span className="block text-sm text-chilli">{first.unsafe_reason?.replace(first.name, name)}</span>}
        {safe && first.allergens.length > 0 && (
          <span className="block text-sm text-soft">Contains {first.allergens.join(", ").replaceAll("_", " ")}</span>
        )}
        {safe && chosen > 0 && !single && <span className="block text-sm font-semibold text-leaf">{chosen} added</span>}
      </span>
    </>
  );
  if (!safe || single)
    return (
      <li className="flex items-center gap-3 px-4 py-3">
        {summary}
        <Quantity dish={first} {...ordering} />
      </li>
    );
  return (
    <li>
      <button className="flex w-full items-center gap-3 px-4 py-3 text-left" aria-expanded={open} aria-controls={listId} onClick={() => setOpen(!open)}>
        {summary}
        <span className="flex shrink-0 items-center gap-1 font-semibold text-leaf">
          {options.length} options
          <ChevronDown className={`size-4 transition-transform motion-reduce:transition-none ${open ? "rotate-180" : ""}`} aria-hidden />
        </span>
      </button>
      <ul id={listId} hidden={!open} aria-label={`${name} options`} className="mx-4 mb-3 divide-y divide-line border-t border-line">
        {options.map((d) => (
          <li key={d.dish_id} className="flex min-h-15 items-center gap-3 py-2 sm:pl-23">
            <div className="min-w-0 flex-1">
              <p className="flex flex-wrap gap-x-2 font-semibold">
                {SIZE.exec(d.name)?.[1] ?? "Standard"}
                <span className="rupee">{rupees(d.price)}</span>
              </p>
              <p className="text-sm text-soft">
                Rated {d.rating}, {SPICE[d.spice_level]}
              </p>
            </div>
            <Quantity dish={d} {...ordering} />
          </li>
        ))}
      </ul>
    </li>
  );
}

/** A menu with each dish once. Dishes sold in several versions open to show them, best rated first. */
export function DishMenu({ dishes, ...ordering }: Ordering & { dishes: Dish[] }) {
  return (
    <ul className="divide-y divide-line rounded-lg bg-paper">
      {groupDishes(dishes).map((g) => (
        <DishGroup key={g.key} group={g} {...ordering} />
      ))}
    </ul>
  );
}
