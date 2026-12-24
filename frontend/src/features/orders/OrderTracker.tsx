"use client";

import { useEffect, useState } from "react";
import { api, messageOf, rupees } from "@/lib/api";
import type { Order, OrderStatus } from "@/lib/types";

const STEPS: [OrderStatus, string][] = [
  ["PLACED", "Placed"],
  ["ACCEPTED", "Accepted"],
  ["PREPARING", "Preparing"],
  ["OUT_FOR_DELIVERY", "On the way"],
  ["DELIVERED", "Delivered"],
];
const finished = (o: Order) => o.status === "DELIVERED" || o.status === "CANCELLED";

/** Follows one order live over server-sent events. */
export function OrderTracker({ initial }: { initial: Order }) {
  const [order, setOrder] = useState(initial);
  const [error, setError] = useState("");
  const done = finished(order);

  useEffect(() => {
    if (done) return;
    const source = new EventSource(`/api/orders/${initial.order_id}/events`);
    source.onmessage = (e) => {
      const next: Order = JSON.parse(e.data);
      setOrder(next);
      if (finished(next)) source.close();
    };
    return () => source.close();
  }, [initial.order_id, done]);

  async function cancel() {
    try {
      setOrder(await api<Order>(`/orders/${order.order_id}/cancel`, { method: "POST" }));
    } catch (e) {
      setError(messageOf(e));
    }
  }

  const reached = STEPS.findIndex(([s]) => s === order.status);
  return (
    <article className="rounded-lg bg-paper p-5">
      <div className="flex items-baseline justify-between gap-3">
        <h3 className="font-display text-lg font-bold">{order.restaurant_name}</h3>
        <span className="rupee font-semibold">{rupees(order.total)}</span>
      </div>
      <p className="text-soft">
        {order.items.map((i) => `${i.quantity} × ${i.name}`).join(", ")}. To {order.delivery_address}. {order.payment_method}.
      </p>
      {order.status === "CANCELLED" ? (
        <p className="mt-3 font-semibold text-chilli">Cancelled</p>
      ) : (
        <>
          <ol className="mt-4 grid grid-cols-5 gap-1" aria-hidden>
            {STEPS.map(([key, label], i) => (
              <li key={key}>
                <div className={`h-1.5 rounded-full ${i <= reached ? "bg-leaf" : "bg-line"}`} />
                <span className={`mt-1 flex text-xs whitespace-nowrap sm:text-sm ${i === STEPS.length - 1 ? "justify-end" : ""} ${i === reached ? "font-semibold" : "text-soft max-[430px]:hidden"}`}>{label}</span>
              </li>
            ))}
          </ol>
          <p className="sr-only" role="status">
            Order status: {STEPS[reached]?.[1]}
          </p>
        </>
      )}
      {order.can_cancel && (
        <button className="btn-quiet mt-4" onClick={cancel}>
          Cancel order
        </button>
      )}
      {error && (
        <p role="alert" className="mt-2 text-chilli">
          {error}
        </p>
      )}
    </article>
  );
}
