"use client";

import { ArrowLeft } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { DishMenu } from "@/components/DishMenu";
import { FoodPhoto } from "@/components/FoodPhoto";
import { CartPanel, useCart } from "@/features/cart/CartPanel";
import { ApiError, api, messageOf, rupees } from "@/lib/api";
import type { Dish, Restaurant } from "@/lib/types";

export function RestaurantMenu({ id }: { id: string }) {
  const router = useRouter();
  const cart = useCart();
  const [menu, setMenu] = useState<{ restaurant: Restaurant; dishes: Dish[] } | null>(null);
  const [onlySuitable, setOnlySuitable] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [swap, setSwap] = useState<Dish | null>(null); // Waiting for the user to agree to replace another restaurant's cart
  useEffect(() => {
    api<{ restaurant: Restaurant; dishes: Dish[] }>(`/restaurants/${encodeURIComponent(id)}/menu`).then(setMenu, (e) => setError(messageOf(e)));
  }, [id]);

  async function add(dish: Dish, replace = false) {
    setBusy(true);
    setError("");
    setSwap(null);
    try {
      await api("/cart/items", { json: { dish_id: dish.dish_id, replace_cart: replace } });
      await cart.refresh();
    } catch (e) {
      if (e instanceof ApiError && e.code === "DIFFERENT_RESTAURANT") setSwap(dish);
      else setError(messageOf(e));
    } finally {
      setBusy(false);
    }
  }
  async function change(dish: Dish, quantity: number) {
    setBusy(true);
    await cart.setQuantity(dish.dish_id, quantity);
    setBusy(false);
  }

  const place = menu?.restaurant;
  const dishes = menu?.dishes.filter((d) => d.safe_for_you || !onlySuitable);
  const inCart = (d: Dish) => cart.cart?.items.find((i) => i.dish_id === d.dish_id && !i.for_person)?.quantity ?? 0;
  const count = cart.cart?.items.reduce((n, i) => n + i.quantity, 0) ?? 0;
  return (
    <main className="mx-auto max-w-6xl px-4 py-6">
      <Link href="/browse" className="inline-flex min-h-11 items-center gap-1.5 font-semibold text-leaf">
        <ArrowLeft className="size-4" aria-hidden /> All restaurants
      </Link>
      {!menu && !error && <p className="mt-4 text-soft">Loading…</p>}
      {place && (
        <div className="mt-2 flex items-center gap-4">
          <FoodPhoto url={place.image_url} className="size-20" />
          <div>
            <h1 className="font-display text-3xl leading-tight font-bold">{place.name}</h1>
            <p className="text-lg text-soft">
              {place.cuisine}, rated {place.rating}, {place.travel_minutes} min away
            </p>
          </div>
        </div>
      )}
      {place && !place.is_open && (
        <p className="mt-4 rounded-md bg-chilli-tint px-3 py-2 text-chilli">Closed right now. You can look at the menu, but not order.</p>
      )}
      <div className="sticky top-0 z-10">
        {(error || cart.error) && (
          <p role="alert" className="mt-4 rounded-md bg-chilli-tint px-3 py-2 text-chilli">
            {error || cart.error}
          </p>
        )}
        {swap && (
          <div role="alert" className="mt-4 flex flex-wrap items-center gap-2 rounded-lg border border-line bg-paper px-4 py-3">
            <p className="mr-auto">
              Your cart has dishes from {cart.cart?.restaurant_name ?? "another restaurant"}. Empty it and add {swap.name}?
            </p>
            <button className="btn-main" onClick={() => add(swap, true)}>
              Empty and add
            </button>
            <button className="btn-quiet" onClick={() => setSwap(null)}>
              Keep my cart
            </button>
          </div>
        )}
      </div>
      {menu && (
        <div className="mt-6 grid grid-cols-[minmax(0,1fr)] items-start gap-6 lg:grid-cols-[minmax(0,1fr)_360px]">
          <section aria-label="Menu">
            <label className="mb-3 flex min-h-11 w-fit items-center gap-2 font-semibold">
              <input type="checkbox" className="size-5 accent-leaf" checked={onlySuitable} onChange={(e) => setOnlySuitable(e.target.checked)} />
              Only dishes that suit me
            </label>
            {dishes?.length === 0 && <p className="text-soft">Nothing on this menu suits your diet and allergies.</p>}
            {dishes && dishes.length > 0 && (
              <DishMenu
                dishes={dishes}
                quantityOf={inCart}
                onChange={(d, n) => (inCart(d) ? change(d, n) : add(d))}
                canOrder={menu.restaurant.is_open}
                busy={busy}
              />
            )}
          </section>
          <aside className="hidden lg:sticky lg:top-4 lg:block">
            <CartPanel state={cart} busy={busy} onCheckout={() => router.push("/")} checkoutLabel="Continue to Genie to order" />
          </aside>
        </div>
      )}
      {count > 0 && (
        <Link href="/" className="btn-main sticky bottom-3 z-10 mt-4 w-full justify-between lg:hidden">
          <span>
            {count} in cart, {rupees(cart.cart?.total ?? 0)}
          </span>
          <span>Continue to order</span>
        </Link>
      )}
    </main>
  );
}
