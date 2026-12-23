import { DietMark } from "@/components/DietMark";
import { FoodPhoto } from "@/components/FoodPhoto";
import { rupees } from "@/lib/api";
import type { DishOption } from "@/lib/types";

/** Dishes from Genie's own search, already checked against the user's diet and allergies. */
export function DishCards({ dishes, instead, quantity, onPick }: { dishes: DishOption[]; instead: boolean; quantity: number; onPick?: (text: string) => void }) {
  return (
    <section aria-label={instead ? "What you can have instead" : "Dishes that fit"}>
      <p className="mb-2 font-semibold">{instead ? "You can have these instead" : "These fit"}</p>
      <ul className="grid grid-cols-2 gap-3 sm:grid-cols-3">
        {dishes.map((d) => (
          <li key={d.dish_id} className="flex flex-col overflow-hidden rounded-lg bg-paper">
            <FoodPhoto url={d.image_url} className="aspect-[4/3] w-full rounded-none" />
            <div className="flex flex-1 flex-col p-3">
              <p className="flex items-start gap-1.5 leading-snug font-semibold">
                <span className="pt-0.5">
                  <DietMark type={d.veg_type} />
                </span>
                {d.name}
              </p>
              <p className="mt-1 text-sm text-soft">
                {d.restaurant_name}, {d.eta_minutes} min
              </p>
              <p className="mt-auto pt-2">
                <span className="rupee font-bold">{rupees(d.price)}</span>
                {quantity > 1 && <span className="text-sm text-soft"> each</span>}
                <span className="rupee block text-sm text-soft">
                  {rupees(d.payable)} delivered{quantity > 1 && ` for ${quantity}`}
                </span>
              </p>
              {onPick && (
                <button className="btn-quiet mt-2 w-full" onClick={() => onPick(`${quantity > 1 ? `${quantity} ` : ""}${d.name} from ${d.restaurant_name}`)}>
                  Choose<span className="sr-only"> {d.name}</span>
                </button>
              )}
            </div>
          </li>
        ))}
      </ul>
    </section>
  );
}
