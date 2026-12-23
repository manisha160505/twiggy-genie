"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { ApiError, api, messageOf, streamEvents } from "@/lib/api";
import type { Card, Message, ToolCall } from "@/lib/types";

type Event =
  | { type: "start"; conversation_id: string }
  | { type: "text"; text: string }
  | ({ type: "tool_call" } & ToolCall)
  | ({ type: "tool_result" } & ToolCall)
  | ({ type: "card" } & Card)
  | { type: "cart_changed" }
  | { type: "error"; message: string }
  | { type: "done"; awaiting_yes: boolean };

const KEY = "conversation";

export function useChat(onCartChange: () => void) {
  const [messages, setMessages] = useState<Message[]>([]);
  const [busy, setBusy] = useState(false);
  const [awaitingYes, setAwaitingYes] = useState(false);
  const [error, setError] = useState("");
  const conversation = useRef<string | null>(null);

  useEffect(() => {
    const saved = localStorage.getItem(KEY);
    if (!saved) return;
    api<{ messages: Message[]; awaiting_yes: boolean }>(`/chat/${saved}`)
      .then((c) => {
        conversation.current = saved;
        setMessages(c.messages);
        setAwaitingYes(c.awaiting_yes);
      })
      .catch((e) => {
        if (e instanceof ApiError && e.status === 404) localStorage.removeItem(KEY);
      });
  }, []);

  /** Resolves to Genie's full reply, so voice mode can read it out. */
  const send = useCallback(
    async (text: string): Promise<string> => {
      setBusy(true);
      setError("");
      setAwaitingYes(false);
      setMessages((all) => [...all, { role: "user", text }, { role: "genie", text: "", trace: [], cards: [] }]);
      const edit = (change: (m: Message) => Message) => setMessages((all) => [...all.slice(0, -1), change(all[all.length - 1])]);
      let reply = "";
      try {
        for await (const e of streamEvents<Event>("/chat", { message: text, conversation_id: conversation.current })) {
          if (e.type === "start") {
            conversation.current = e.conversation_id;
            localStorage.setItem(KEY, e.conversation_id);
          } else if (e.type === "text") {
            reply += e.text;
            edit((m) => ({ ...m, text: m.text + e.text }));
          } else if (e.type === "tool_call") edit((m) => ({ ...m, trace: [...(m.trace ?? []), e] }));
          else if (e.type === "tool_result") edit((m) => ({ ...m, trace: m.trace?.map((t) => (t.id === e.id ? e : t)) }));
          else if (e.type === "card") edit((m) => ({ ...m, cards: [...(m.cards ?? []), e] }));
          else if (e.type === "cart_changed") onCartChange();
          else if (e.type === "error") setError(e.message);
          else if (e.type === "done") setAwaitingYes(e.awaiting_yes);
        }
      } catch (e) {
        setError(messageOf(e));
      } finally {
        setMessages((all) => {
          const last = all[all.length - 1];
          return last.role === "genie" && !last.text && !last.trace?.length ? all.slice(0, -1) : all;
        });
        setBusy(false);
      }
      return reply;
    },
    [onCartChange],
  );

  const reset = useCallback(() => {
    conversation.current = null;
    localStorage.removeItem(KEY);
    setMessages([]);
    setAwaitingYes(false);
    setError("");
  }, []);

  return { messages, busy, awaitingYes, error, send, reset };
}
