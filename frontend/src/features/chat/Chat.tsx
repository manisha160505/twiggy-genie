"use client";

import { ArrowUp, Mic, RotateCcw, Square } from "lucide-react";
import { useEffect, useRef, useState, type FormEvent } from "react";
import { useSession } from "@/features/auth/UserProvider";
import { Bill } from "@/features/cart/Bill";
import { CartPanel, useCart } from "@/features/cart/CartPanel";
import { OrderTracker } from "@/features/orders/OrderTracker";
import { api, rupees } from "@/lib/api";
import { hasBill, type Checkout, type Message } from "@/lib/types";
import { CheckoutDetails } from "./CheckoutDetails";
import { DishCards } from "./DishCards";
import { ToolTrace } from "./ToolTrace";
import { useChat } from "./useChat";
import { useVoice } from "./useVoice";

function Opening({ onPick }: { onPick: (text: string) => void }) {
  const { user } = useSession();
  const [ideas, setIdeas] = useState<{ moment: string; prompts: string[] } | null>(null);
  useEffect(() => {
    api<{ moment: string; prompts: string[] }>("/suggestions").then(setIdeas, () => {});
  }, []);
  return (
    <div className="pt-6 sm:pt-14">
      <h1 className="font-display text-3xl leading-tight font-bold sm:text-4xl">
        What are you hungry for, {user?.name.split(" ")[0]}?
      </h1>
      <p className="mt-2 text-lg text-soft">Tell me a dish, a mood, a budget or a deadline. Hinglish is fine too.</p>
      {ideas && (
        <div className="mt-8">
          <p className="mb-2 font-semibold">Good for {ideas.moment}</p>
          <ul className="divide-y divide-line border-y border-line">
            {ideas.prompts.map((p) => (
              <li key={p}>
                <button className="min-h-12 w-full py-2 text-left text-lg hover:text-leaf" onClick={() => onPick(p)}>
                  {p}
                </button>
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}

function GenieMessage({ message, live, onPick, onCheckout }: { message: Message; live: boolean; onPick?: (text: string) => void; onCheckout?: (change: Checkout) => Promise<void> }) {
  return (
    <div className="space-y-3">
      <ToolTrace calls={message.trace ?? []} />
      {message.cards?.map(
        (card, i) =>
          card.kind !== "dishes" && (
            <div key={i} className="max-w-md">
              {card.kind === "order" ? (
                <OrderTracker initial={card.data} />
              ) : (
                <Bill cart={card.data.cart} footer={<CheckoutDetails preview={card.data} onSave={onCheckout} />} />
              )}
            </div>
          ),
      )}
      {message.text ? (
        <p className="max-w-prose text-lg leading-relaxed whitespace-pre-line">{message.text.trim()}</p>
      ) : (
        live && (
          <p className="thinking flex gap-1 py-2" aria-label="Genie is thinking">
            {[0, 1, 2].map((n) => (
              <span key={n} className="size-2 rounded-full bg-leaf" />
            ))}
          </p>
        )
      )}
      {message.cards?.map((card, i) => card.kind === "dishes" && <DishCards key={i} {...card.data} onPick={onPick} />)}
    </div>
  );
}

export function Chat() {
  const cart = useCart();
  const { user, setUser } = useSession();
  const { messages, busy, awaitingYes, error, send, saveCheckout, reset } = useChat(cart.refresh, setUser);
  const [draft, setDraft] = useState("");
  const [notice, setNotice] = useState("");
  const [cartOpen, setCartOpen] = useState(false);
  const input = useRef<HTMLInputElement>(null);
  const end = useRef<HTMLDivElement>(null);
  const voice = useVoice(async (heard) => voice.speak(await say(heard)), setNotice);

  useEffect(() => {
    end.current?.scrollIntoView({ block: "end" });
  }, [messages, awaitingYes, busy]);

  async function say(text: string): Promise<string> {
    if (busy || !text.trim()) return "";
    setNotice("");
    setDraft("");
    setCartOpen(false);
    return send(text.trim());
  }
  const submit = (e: FormEvent) => {
    e.preventDefault();
    say(draft);
  };
  const bill = messages.findLastIndex(hasBill); // The one a yes would accept
  const count = cart.cart?.items.reduce((n, i) => n + i.quantity, 0) ?? 0;
  const panel = <CartPanel state={cart} busy={busy} onCheckout={() => say("Show me the order preview")} />;

  return (
    <div className="mx-auto grid h-full max-w-7xl grid-rows-[minmax(0,1fr)] lg:grid-cols-[1fr_380px]">
      <section aria-label="Chat with Genie" className="flex h-full min-h-0 flex-col">
        <div className="relative min-h-0 flex-1 overflow-y-auto px-4 py-5 sm:px-8">
          <div className="mx-auto max-w-2xl space-y-6">
            {messages.length === 0 && <Opening onPick={say} />}
            {messages.map((m, i) =>
              m.role === "user" ? (
                <p key={i} className="ml-auto w-fit max-w-[85%] rounded-lg rounded-br-none bg-leaf px-4 py-2.5 text-lg text-white">
                  {m.text}
                </p>
              ) : (
                <GenieMessage key={i} message={m} live={busy && i === messages.length - 1} onPick={!busy && i === messages.length - 1 ? say : undefined} onCheckout={awaitingYes && !busy && i === bill ? saveCheckout : undefined} />
              ),
            )}
            {awaitingYes && !busy && (
              <div className="flex flex-wrap gap-2">
                {user?.profile.address_line ? (
                  <button className="btn-main" onClick={() => say("yes")}>
                    Yes, place the order
                  </button>
                ) : (
                  <button className="btn-main" onClick={() => document.getElementById("flat-and-street")?.focus()}>
                    Add your address to order
                  </button>
                )}
                <button className="btn-quiet" onClick={() => input.current?.focus()}>
                  Change something
                </button>
              </div>
            )}
            {(error || notice) && (
              <p role="alert" className="rounded-md bg-chilli-tint px-3 py-2 text-chilli">
                {error || notice}
              </p>
            )}
            <div ref={end} />
          </div>
        </div>
        <div className="border-t border-line bg-paper px-4 py-3 sm:px-8">
          <div className="mx-auto max-w-2xl">
            {count > 0 && (
              <button className="btn-quiet mb-2 w-full justify-between lg:hidden" aria-expanded={cartOpen} onClick={() => setCartOpen(!cartOpen)}>
                <span>
                  {count} in cart, {rupees(cart.cart?.total ?? 0)}
                </span>
                <span>{cartOpen ? "Hide" : "View"}</span>
              </button>
            )}
            {cartOpen && <div className="mb-3 max-h-[55dvh] overflow-y-auto rounded-lg bg-canvas p-3 lg:hidden">{panel}</div>}
            <form onSubmit={submit} className="flex items-center gap-2">
              {messages.length > 0 && (
                <button type="button" className="btn-quiet px-3" onClick={reset} disabled={busy} aria-label="Start a new chat" title="Start a new chat">
                  <RotateCcw className="size-5" />
                </button>
              )}
              <input
                ref={input}
                className="field min-h-11 flex-1 text-lg"
                aria-label="Message Genie"
                placeholder={voice.state === "listening" ? "Listening…" : voice.state === "writing" ? "Writing that down…" : "Something spicy under 300, no peanuts"}
                maxLength={1000}
                value={draft}
                onChange={(e) => setDraft(e.target.value)}
              />
              {voice.supported && (
                <button
                  type="button"
                  className={`btn-quiet px-3 ${voice.state === "listening" ? "border-chilli text-chilli" : ""}`}
                  onClick={voice.toggle}
                  disabled={busy || voice.state === "writing"}
                  aria-pressed={voice.state === "listening"}
                  aria-label={voice.state === "listening" ? "Stop and send" : "Speak to Genie"}
                >
                  {voice.state === "listening" ? <Square className="size-5" /> : <Mic className="size-5" />}
                </button>
              )}
              <button className="btn-main px-3" disabled={busy || !draft.trim()} aria-label="Send">
                <ArrowUp className="size-5" />
              </button>
            </form>
          </div>
        </div>
      </section>
      <aside className="relative hidden overflow-y-auto border-l border-line p-6 lg:block">{panel}</aside>
    </div>
  );
}
