"use client";

import { useEffect, useRef, useState } from "react";

interface Recognition {
  lang: string;
  interimResults: boolean;
  onresult: (e: { results: ArrayLike<ArrayLike<{ transcript: string }>> }) => void;
  onerror: (e: { error: string }) => void;
  onend: () => void;
  start(): void;
  abort(): void;
}
type SpeechWindow = Window & { SpeechRecognition?: new () => Recognition; webkitSpeechRecognition?: new () => Recognition };

/** Speech in and out with the browser's own engine. Indian English also copes with Hinglish. */
export function useVoice(onHeard: (text: string) => void, onProblem: (message: string) => void) {
  const [supported, setSupported] = useState(false);
  const [listening, setListening] = useState(false);
  const active = useRef<Recognition | null>(null);

  useEffect(() => {
    const w = window as SpeechWindow;
    setSupported(Boolean(w.SpeechRecognition ?? w.webkitSpeechRecognition));
    return () => active.current?.abort();
  }, []);

  function toggle() {
    if (listening) return active.current?.abort();
    const w = window as SpeechWindow;
    const Engine = w.SpeechRecognition ?? w.webkitSpeechRecognition;
    if (!Engine) return;
    speechSynthesis.cancel();
    const recognition = new Engine();
    recognition.lang = "en-IN";
    recognition.interimResults = false;
    recognition.onresult = (e) => onHeard(e.results[0][0].transcript);
    recognition.onerror = (e) => {
      if (e.error === "not-allowed") onProblem("Allow microphone access in your browser to talk to Genie.");
      else if (e.error !== "aborted") onProblem("I didn't catch that. Try again, or type it.");
    };
    recognition.onend = () => setListening(false);
    active.current = recognition;
    setListening(true);
    recognition.start();
  }

  function speak(text: string) {
    if (!text.trim()) return;
    const speech = new SpeechSynthesisUtterance(text.replace(/₹\s?([\d,]+)/g, "$1 rupees").replace(/×/g, ""));
    speech.lang = "en-IN";
    speechSynthesis.speak(speech);
  }

  return { supported, listening, toggle, speak };
}
