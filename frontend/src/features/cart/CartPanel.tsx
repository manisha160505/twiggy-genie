"use client";

import { Minus, Plus, Trash2 } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { api, messageOf } from "@/lib/api";
import type { Cart } from "@/lib/types";
import { Bill } from "./Bill";

export function useCart() {
  const [cart, setCart] = useState<Cart | null>(null);
  const [error, setError] = useState("");
  const run = useCallback(async (work: Promise<Cart>) => {
    try {
      setCart(await work);
      setError("");
    } catch (e) {
      setError(messageOf(e));
    }
  }, []);
  const refresh = useCallback(() => run(api<Cart>("/cart")), [run]);
  const setQuantity = (dishId: string, quantity: number) =>
    run(api<Cart>(`/cart/items/${dishId}`, { method: "PATCH", json: { quantity } }));
  const clear = () => run(api<Cart>("/cart", { method: "DELETE" }));
  useEffect(() => {
    refresh();
  }, [refresh]);
  return { cart, error, refresh, setQuantity, clear };
}

const step = "grid size-9 place-items-center rounded-md border border-line hover:border-leaf hover:text-leaf";

export function CartPanel({ state, busy, onCheckout, checkoutLabel = "Review and order" }: { state: ReturnType<typeof useCart>; busy: boolean; onCheckout: () => void; checkoutLabel?: string }) {
  const { cart, error, setQuantity, clear } = state;
  return (
    <section aria-label="Your cart" className="space-y-3">
      <div className="flex min-h-9 items-center justify-between">
        <h2 className="font-display text-xl font-bold">Your cart</h2>
        {!!cart?.items.length && (
          <button className="flex items-center gap-1 text-soft hover:text-chilli" onClick={clear} disabled={busy}>
            <Trash2 className="size-4" aria-hidden /> Empty
          </button>
        )}
      </div>
      {error && (
        <p role="alert" className="rounded-md bg-chilli-tint px-3 py-2 text-chilli">
          {error}
        </p>
      )}
      {cart?.items.length ? (
        <Bill
          cart={cart}
          controls={(line) =>
            line.for_person ? (
              <p className="text-sm">Quantity {line.quantity}</p>
            ) : (
              <div className="mt-1.5 flex items-center gap-2">
                <button className={step} aria-label={`One less ${line.name}`} disabled={busy} onClick={() => setQuantity(line.dish_id, line.quantity - 1)}>
                  <Minus className="size-4" />
                </button>
                <span className="rupee w-6 text-center" aria-live="polite">
                  {line.quantity}
                </span>
                <button className={step} aria-label={`One more ${line.name}`} disabled={busy} onClick={() => setQuantity(line.dish_id, line.quantity + 1)}>
                  <Plus className="size-4" />
                </button>
              </div>
            )
          }
          footer={
            <button className="btn-quiet mt-4 w-full" disabled={busy} onClick={onCheckout}>
              {checkoutLabel}
            </button>
          }
        />
      ) : (
        <p className="rounded-lg border border-dashed border-line px-5 py-8 text-soft">
          Nothing here yet. Ask Genie for a dish, or add one from a menu. The bill builds up here, with its safety checks.
        </p>
      )}
    </section>
  );
}
