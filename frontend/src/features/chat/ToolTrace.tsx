import { Check, ChevronDown, CircleHelp, LoaderCircle, ShieldX } from "lucide-react";
import type { ToolCall } from "@/lib/types";

const LABELS: Record<string, string> = {
  search_restaurants: "Searched restaurants",
  get_menu: "Read the menu",
  add_to_cart: "Added to cart",
  update_cart_item: "Changed the cart",
  view_cart: "Looked at the cart",
  preview_order: "Checked the order",
  place_order: "Placed the order",
  track_order: "Checked order status",
  cancel_order: "Cancelled the order",
  get_usuals: "Looked up your usuals",
};
const REFUSED: Record<string, string> = {
  add_to_cart: "Blocked from cart",
  place_order: "Order held back",
  preview_order: "Order not ready",
};

type Value = string | number | boolean | string[];
const spice = ["none", "mild", "mild", "medium", "hot", "very hot"];
/** What Genie asked for, in words. Ids and the dish itself are left out, since the line above already says what happened. */
const ASKED: Record<string, (v: Value) => string | false> = {
  query: (v) => !!v && `Looking for ${v}`,
  cuisine: (v) => `Cuisine: ${v}`,
  veg_only: (v) => !!v && "Vegetarian only",
  no_onion_garlic: (v) => !!v && "No onion or garlic",
  max_price: (v) => `Up to ₹${v} a dish`,
  max_total: (v) => !!v && `Up to ₹${v} in all`,
  quantity: (v) => `Quantity ${v}`,
  min_rating: (v) => `Rated ${v} or more`,
  max_eta_minutes: (v) => `Within ${v} minutes`,
  min_spice: (v) => `Spice at least ${spice[Number(v)]}`,
  max_spice: (v) => `Spice at most ${spice[Number(v)]}`,
  exclude_allergens: (v) => Array.isArray(v) && v.length > 0 && `Avoiding ${v.join(", ").replaceAll("_", " ")}`,
  sort: (v) => ({ rating: "Best rated first", price: "Cheapest first", eta: "Quickest first" })[String(v)] ?? false,
  replace_cart: (v) => !!v && "Replacing the old cart",
  confirmation_id: () => "Using the bill you said yes to",
  confirm_high_value: (v) => !!v && "You confirmed the large amount again",
};

export function ToolTrace({ calls }: { calls: ToolCall[] }) {
  if (!calls.length) return null;
  return (
    <ul className="space-y-1" aria-label="What Genie did">
      {calls.map((c) => {
        const pending = c.ok === undefined;
        const Icon = pending ? LoaderCircle : c.ok ? Check : c.code === "DIFFERENT_RESTAURANT" ? CircleHelp : ShieldX;
        const asking = c.code === "DIFFERENT_RESTAURANT"; // Not a refusal, only a question for the user
        const label = asking ? "Not added yet" : c.ok === false ? (REFUSED[c.name] ?? `${LABELS[c.name] ?? c.name}: refused`) : (LABELS[c.name] ?? c.name);
        const asked = Object.entries(c.args).flatMap(([name, v]) => (v == null ? [] : ASKED[name]?.(v as Value) || []));
        return (
          <li key={c.id}>
            <details className="group">
              <summary className="flex cursor-pointer list-none items-start gap-2 rounded-md text-soft hover:text-ink">
                <Icon className={`mt-1 size-4 shrink-0 ${pending ? "motion-safe:animate-spin" : c.ok ? "text-leaf" : asking ? "" : "text-chilli"}`} aria-hidden />
                <span className={c.ok === false && !asking ? "text-chilli" : ""}>
                  <span className="font-semibold">{label}.</span> {c.summary}
                </span>
                <ChevronDown className="mt-1 size-4 shrink-0 group-open:rotate-180" aria-hidden />
              </summary>
              <ul className="mt-1 mb-2 ml-6 border-l-2 border-line pl-3 text-sm text-soft">
                {asked.map((line) => (
                  <li key={line}>{line}</li>
                ))}
                <li>
                  Twiggy tool: {c.name.replaceAll("_", " ")}
                  {c.ms !== undefined && `, ${(c.ms / 1000).toFixed(1)} seconds`}
                </li>
              </ul>
            </details>
          </li>
        );
      })}
    </ul>
  );
}
