"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { api, messageOf } from "@/lib/api";
import type { Order } from "@/lib/types";
import { OrderTracker } from "./OrderTracker";

export function OrderList() {
  const [orders, setOrders] = useState<Order[] | null>(null);
  const [error, setError] = useState("");
  useEffect(() => {
    api<Order[]>("/orders").then(setOrders, (e) => setError(messageOf(e)));
  }, []);
  return (
    <main className="mx-auto max-w-2xl space-y-4 px-4 py-8">
      <h1 className="font-display text-3xl font-bold">Your orders</h1>
      {error && <p role="alert" className="text-chilli">{error}</p>}
      {!orders && !error && <p className="text-soft">Loading…</p>}
      {orders?.length === 0 && (
        <p className="text-lg text-soft">
          No orders yet. <Link href="/" className="font-semibold text-leaf underline">Ask Genie for something</Link>.
        </p>
      )}
      {orders?.map((o) => <OrderTracker key={o.order_id} initial={o} />)}
    </main>
  );
}
