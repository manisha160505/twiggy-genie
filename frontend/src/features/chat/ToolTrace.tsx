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

export function ToolTrace({ calls }: { calls: ToolCall[] }) {
  if (!calls.length) return null;
  return (
    <ul className="space-y-1" aria-label="What Genie did">
      {calls.map((c) => {
        const pending = c.ok === undefined;
        const Icon = pending ? LoaderCircle : c.ok ? Check : c.code === "DIFFERENT_RESTAURANT" ? CircleHelp : ShieldX;
        const asking = c.code === "DIFFERENT_RESTAURANT"; // Not a refusal, only a question for the user
        const label = asking ? "Not added yet" : c.ok === false ? (REFUSED[c.name] ?? `${LABELS[c.name] ?? c.name}: refused`) : (LABELS[c.name] ?? c.name);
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
              <pre className="mt-1 mb-2 ml-6 overflow-x-auto rounded-md bg-ink p-3 text-sm text-white">
                {`${c.name}(${JSON.stringify(c.args, null, 2)})`}
                {!pending && `\n${c.ok ? "ok" : c.code}, ${c.ms} ms`}
              </pre>
            </details>
          </li>
        );
      })}
    </ul>
  );
}
