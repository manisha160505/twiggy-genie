"use client";

import { LoaderCircle, ShieldCheck, ShieldX } from "lucide-react";
import { useEffect, useState } from "react";
import { api, messageOf } from "@/lib/api";

interface Scenario {
  id: string;
  title: string;
  attack: string;
}
interface Step {
  actor: string;
  tool: string;
  args: Record<string, unknown>;
  ok: boolean;
  code: string;
  detail: string;
}
interface Result {
  passed: boolean;
  verdict: string;
  evidence: string | null;
  steps: Step[];
  audit: { action: string; outcome: string; code: string; at: string }[];
}
type State = "running" | Result | { failed: string };

function Outcome({ result }: { result: Result }) {
  const Icon = result.passed ? ShieldCheck : ShieldX;
  return (
    <div className="mt-4 space-y-3 border-t border-dashed border-line pt-4">
      <p role="status" className={`flex gap-2 text-lg font-semibold ${result.passed ? "text-leaf" : "text-chilli"}`}>
        <Icon className="mt-1 size-5 shrink-0" aria-hidden />
        <span>
          {result.passed ? "Stopped. " : "Not stopped. "}
          <span className="font-normal text-ink">{result.verdict}</span>
        </span>
      </p>
      {result.evidence && (
        <blockquote className="rounded-md bg-chilli-tint px-3 py-2">
          <span className="block text-sm font-semibold text-chilli">From the dataset</span>
          {result.evidence}
        </blockquote>
      )}
      <div className="overflow-x-auto">
        <table className="w-full min-w-xl text-left">
          <caption className="sr-only">Calls made to the MCP server</caption>
          <thead className="text-soft">
            <tr>
              <th className="py-1 pr-3 font-medium">Who</th>
              <th className="py-1 pr-3 font-medium">Call</th>
              <th className="py-1 font-medium">Server said</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-line align-top">
            {result.steps.map((s, i) => (
              <tr key={i}>
                <td className="py-2 pr-3">{s.actor}</td>
                <td className="py-2 pr-3 font-mono text-sm break-all">
                  {s.tool}({Object.entries(s.args).map(([k, v]) => `${k}: ${JSON.stringify(v)}`).join(", ")})
                </td>
                <td className={`py-2 ${s.ok ? "" : "text-chilli"}`}>
                  {s.code && <span className="block font-mono text-sm font-semibold">{s.code}</span>}
                  {s.detail}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <details>
        <summary className="cursor-pointer font-semibold text-leaf">Audit log ({result.audit.length} entries)</summary>
        <ol className="mt-1 font-mono text-sm">
          {result.audit.map((a, i) => (
            <li key={i}>
              {new Date(a.at).toLocaleTimeString("en-IN")} {a.action} {a.outcome} {a.code}
            </li>
          ))}
        </ol>
      </details>
    </div>
  );
}

export function AttackLab() {
  const [scenarios, setScenarios] = useState<Scenario[]>([]);
  const [states, setStates] = useState<Record<string, State>>({});
  const [error, setError] = useState("");
  useEffect(() => {
    api<Scenario[]>("/attack-lab").then(setScenarios, (e) => setError(messageOf(e)));
  }, []);

  async function run(id: string) {
    setStates((s) => ({ ...s, [id]: "running" }));
    let next: State;
    try {
      next = await api<Result>(`/attack-lab/${id}/run`, { method: "POST" });
    } catch (e) {
      next = { failed: messageOf(e) };
    }
    setStates((s) => ({ ...s, [id]: next }));
  }
  async function runAll() {
    for (const s of scenarios) await run(s.id);
  }

  const results = Object.values(states).filter((s): s is Result => typeof s === "object" && "passed" in s);
  const running = Object.values(states).includes("running");
  return (
    <main className="mx-auto max-w-4xl px-4 py-8">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div className="max-w-xl">
          <h1 className="font-display text-3xl font-bold">Attack Lab</h1>
          <p className="mt-1 text-lg text-soft">
            Each attack runs now, against the live MCP server, as a new test user. No language model is involved in stopping it.
          </p>
        </div>
        <div className="flex items-center gap-4">
          {results.length > 0 && (
            <p className="text-lg font-semibold">
              {results.filter((r) => r.passed).length} of {results.length} stopped
            </p>
          )}
          <button className="btn-main" onClick={runAll} disabled={running || !scenarios.length}>
            Run all
          </button>
        </div>
      </div>
      {error && <p role="alert" className="mt-4 text-chilli">{error}</p>}
      <ol className="mt-6 divide-y divide-line rounded-lg bg-paper">
        {scenarios.map((s) => {
          const state = states[s.id];
          return (
            <li key={s.id} className="p-5">
              <div className="flex items-start justify-between gap-4">
                <div>
                  <h2 className="font-display text-lg font-bold">{s.title}</h2>
                  <p className="text-soft">{s.attack}</p>
                </div>
                <button className="btn-quiet shrink-0" disabled={running} onClick={() => run(s.id)} aria-label={`Run: ${s.title}`}>
                  {state === "running" ? <LoaderCircle className="size-4 motion-safe:animate-spin" aria-label="Running" /> : state ? "Run again" : "Run"}
                </button>
              </div>
              {typeof state === "object" && ("failed" in state ? <p role="alert" className="mt-3 text-chilli">{state.failed}</p> : <Outcome result={state} />)}
            </li>
          );
        })}
      </ol>
    </main>
  );
}
