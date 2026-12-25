"use client";

import { useEffect, useRef, useState } from "react";
import { api, messageOf } from "@/lib/api";

const RATE = 16_000;
const VOICE_RATE = 24_000; // What Gemini speaks in
const LOUD = 0.015; // Quieter than this counts as silence
const PAUSE_MS = 1_100; // Silence after speech that ends a message
const NOTHING_MS = 8_000; // Give up when nobody speaks
const LONGEST_MS = 30_000;

type State = "off" | "listening" | "writing";

/** A 16 kHz mono WAV, since browsers record in different formats. */
async function toWav(recording: Blob): Promise<Blob> {
  const audio = await new OfflineAudioContext(1, 1, RATE).decodeAudioData(await recording.arrayBuffer());
  const samples = audio.getChannelData(0);
  const view = new DataView(new ArrayBuffer(44 + samples.length * 2));
  const text = (at: number, s: string) => [...s].forEach((c, i) => view.setUint8(at + i, c.charCodeAt(0)));
  text(0, "RIFF");
  view.setUint32(4, 36 + samples.length * 2, true);
  text(8, "WAVEfmt ");
  view.setUint32(16, 16, true);
  view.setUint16(20, 1, true);
  view.setUint16(22, 1, true);
  view.setUint32(24, RATE, true);
  view.setUint32(28, RATE * 2, true);
  view.setUint16(32, 2, true);
  view.setUint16(34, 16, true);
  text(36, "data");
  view.setUint32(40, samples.length * 2, true);
  samples.forEach((s, i) => view.setInt16(44 + i * 2, Math.max(-1, Math.min(1, s)) * 0x7fff, true));
  return new Blob([view], { type: "audio/wav" });
}

/** The bill is on screen, so only the total, the time and any warnings are read out. */
const spoken = (text: string) =>
  text
    .replace(/^\d+ × .*?Total (₹[\d,]+) with fee and tax, (about \d+ minutes), to .*? on delivery\./m, "That's $1 in all, $2.")
    .replace(" Reply yes to confirm.", "");

/** Symbols a voice would stumble over, and our name, which it says as a famous rival's however we spell it. */
const readable = (text: string) =>
  spoken(text)
    .replace(/\bTwiggy(?= (?:ka|ki|ke|ko|par|pe|se|mein|me|hai)\b)/gi, "is app")
    .replace(/\bTwiggy(?: app\b)?/gi, "this app")
    .replace(/₹\s?([\d,]+)/g, "$1 rupees")
    .replace(/×/g, "")
    .replace(/\s+/g, " ")
    .trim()
    .slice(0, 1500);

/**
 * Speech in and out through Gemini, which copes with Hindi and Hinglish.
 * One recording makes one message, and Genie only speaks while the microphone is off, so it can't hear itself.
 */
export function useVoice(onHeard: (text: string) => void, onProblem: (message: string) => void) {
  const [supported, setSupported] = useState(false);
  const [state, setState] = useState<State>("off");
  const context = useRef<AudioContext | null>(null);
  const finish = useRef<((send: boolean) => void) | null>(null); // Set while recording
  const turn = useRef(0); // Raised to cancel whatever is being recorded or said
  const speaker = useRef<AudioContext | null>(null);
  const talking = useRef<AbortController | null>(null);

  function hush() {
    turn.current += 1;
    window.speechSynthesis?.cancel();
    talking.current?.abort();
    speaker.current?.suspend();
  }
  useEffect(() => {
    setSupported("mediaDevices" in navigator && "MediaRecorder" in window);
    return () => {
      hush();
      finish.current?.(false);
      context.current?.close();
      context.current = null;
      speaker.current?.close();
      speaker.current = null;
    };
  }, []);

  async function toggle() {
    if (finish.current) return finish.current(true);
    if (state !== "off") return;
    hush();
    const mine = turn.current;
    // Made inside the tap, which is what lets phones play the reply later
    const ctx = (context.current ??= new AudioContext());
    ctx.resume();
    speaker.current?.close(); // Also drops anything still queued
    speaker.current = new AudioContext({ sampleRate: VOICE_RATE });
    speaker.current.resume();
    setState("listening");
    let stream: MediaStream;
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true } });
    } catch {
      setState("off");
      return onProblem("Allow microphone access in your browser to talk to Genie.");
    }
    if (mine !== turn.current) return stream.getTracks().forEach((t) => t.stop());

    const recorder = new MediaRecorder(stream);
    const chunks: Blob[] = [];
    const meter = ctx.createAnalyser();
    const source = ctx.createMediaStreamSource(stream);
    source.connect(meter);
    const wave = new Float32Array(meter.fftSize);
    const started = Date.now();
    let spoke = 0; // When speech was last heard
    const watch = setInterval(() => {
      meter.getFloatTimeDomainData(wave);
      const now = Date.now();
      if (Math.sqrt(wave.reduce((n, x) => n + x * x, 0) / wave.length) > LOUD) spoke = now;
      if (spoke ? now - spoke > PAUSE_MS : now - started > NOTHING_MS) finish.current?.(true);
      else if (now - started > LONGEST_MS) finish.current?.(true);
    }, 80);
    recorder.ondataavailable = (e) => chunks.push(e.data);
    finish.current = (send) => {
      finish.current = null;
      clearInterval(watch);
      recorder.onstop = () => {
        source.disconnect();
        stream.getTracks().forEach((t) => t.stop());
        if (send) write(new Blob(chunks, { type: recorder.mimeType }), spoke > 0);
      };
      recorder.stop();
    };
    recorder.start();
  }

  async function write(recording: Blob, spoke: boolean) {
    const mine = turn.current;
    const missed = "I didn't catch that. Try again, or type it.";
    let text = "";
    let problem = spoke ? "" : missed;
    if (spoke) {
      setState("writing");
      try {
        ({ text } = await api<{ text: string }>("/voice/transcribe", { method: "POST", audio: await toWav(recording) }));
        if (!text) problem = missed;
      } catch (e) {
        problem = messageOf(e);
      }
    }
    if (mine !== turn.current) return;
    setState("off");
    if (problem) onProblem(problem);
    else onHeard(text);
  }

  /** Plays the reply while the rest of it is still being made. */
  async function speak(text: string) {
    const out = speaker.current;
    const words = readable(text);
    if (!words || !out || finish.current) return;
    const mine = turn.current;
    talking.current = new AbortController();
    let at = 0; // When the next samples should start
    try {
      const r = await fetch("/api/voice/speak", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ text: words }),
        signal: talking.current.signal,
      });
      if (!r.ok || !r.body) throw new Error("No voice");
      const reader = r.body.getReader();
      let held = new Uint8Array(0);
      for (let done = false; !done; ) {
        const next = await reader.read();
        if (mine !== turn.current) return;
        done = next.done;
        if (next.value) {
          const joined = new Uint8Array(held.length + next.value.length);
          joined.set(held);
          joined.set(next.value, held.length);
          held = joined;
        }
        const count = held.length >> 1; // Network pieces can split a sample in half
        if (!count || (!done && count < VOICE_RATE * 0.2)) continue;
        const bytes = new DataView(held.buffer);
        const sound = out.createBuffer(1, count, VOICE_RATE);
        const samples = sound.getChannelData(0);
        for (let i = 0; i < count; i++) samples[i] = bytes.getInt16(i * 2, true) / 0x8000;
        held = held.slice(count * 2);
        const source = out.createBufferSource();
        source.buffer = sound;
        source.connect(out.destination);
        at = Math.max(at, out.currentTime + 0.1);
        source.start(at);
        at += sound.duration;
      }
    } catch {
      // Once Genie has started talking, a second voice would only confuse
      if (mine === turn.current && !at) sayWithBrowser(words);
    }
  }

  return { supported, state, toggle, speak };
}

/** Only when Gemini's voice isn't available. */
function sayWithBrowser(text: string) {
  const speech = new SpeechSynthesisUtterance(text);
  speech.lang = "en-IN";
  window.speechSynthesis?.speak(speech);
}
