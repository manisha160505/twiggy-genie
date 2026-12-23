import { Check, TriangleAlert } from "lucide-react";
import type { ReactNode } from "react";
import { DietMark } from "@/components/DietMark";
import { FoodPhoto } from "@/components/FoodPhoto";
import { rupees } from "@/lib/api";
import type { Cart, CartLine, SafetyCheck } from "@/lib/types";

function Row({ label, value, strong }: { label: string; value: number; strong?: boolean }) {
  return (
    <div className={`flex justify-between ${strong ? "mt-1 border-t border-ink pt-1.5 text-lg font-bold" : "text-soft"}`}>
      <dt>{label}</dt>
      <dd className="rupee">{rupees(value)}</dd>
    </div>
  );
}

export function SafetyList({ checks }: { checks: SafetyCheck[] }) {
  return (
    <ul className="space-y-1.5" aria-label="Safety checks">
      {checks.map((c) => (
        <li key={c.label} className="flex gap-2 leading-snug">
          {c.ok ? (
            <Check className="mt-0.5 size-4 shrink-0 text-leaf" aria-label="Passed" />
          ) : (
            <TriangleAlert className="mt-0.5 size-4 shrink-0 text-chilli" aria-label="Needs attention" />
          )}
          <span>
            <span className="font-semibold">{c.label}.</span> {c.detail}
          </span>
        </li>
      ))}
    </ul>
  );
}

/** One order as a printed bill. `controls` adds quantity buttons in the live cart. */
export function Bill({ cart, controls, footer }: { cart: Cart; controls?: (line: CartLine) => ReactNode; footer?: ReactNode }) {
  return (
    <div className="bill px-5 pt-4 pb-7">
      <div className="flex items-baseline justify-between gap-3 border-b border-dashed border-line pb-2">
        <h3 className="font-display text-lg font-bold">{cart.restaurant_name}</h3>
        <span className="shrink-0 text-soft">{cart.eta_minutes} min</span>
      </div>
      <ul className="divide-y divide-dashed divide-line border-b border-dashed border-line">
        {cart.items.map((line) => (
          <li key={line.dish_id + line.for_person} className="flex items-start gap-2 py-2.5">
            <FoodPhoto url={line.image_url} className="mr-1 size-12" />
            <span className="pt-1">
              <DietMark type={line.veg_type} />
            </span>
            <div className="min-w-0 flex-1">
              <p className="leading-snug font-medium">
                {!controls && `${line.quantity} × `}
                {line.name}
              </p>
              {line.for_person && <p className="text-sm text-soft">For {line.for_person}</p>}
              {controls?.(line)}
            </div>
            <span className="rupee">{rupees(line.line_total)}</span>
          </li>
        ))}
      </ul>
      <dl className="py-3">
        <Row label="Items" value={cart.item_total} />
        <Row label="Delivery" value={cart.delivery_fee} />
        <Row label="GST" value={cart.taxes} />
        <Row label="To pay" value={cart.total} strong />
      </dl>
      <div className="border-t border-dashed border-line pt-3">
        <SafetyList checks={cart.safety} />
      </div>
      {footer}
    </div>
  );
}
