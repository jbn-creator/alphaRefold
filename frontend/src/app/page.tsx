"use client";

import { useReducer, useRef } from "react";
import { Activity, Dna, History, Printer } from "lucide-react";
import ScoreChart from "@/components/ScoreChart";
import StructureView from "@/components/StructureView";
import { API_URL, BANDS, type RoundEntry, type RunEvent, type Source, openStream, startRun } from "@/lib/api";

const MAX_ROUNDS = 10;

interface Shown {
  pdb: string;
  plddt: number[];
  round: number;
  highlight: number | null;
}

interface State {
  status: "idle" | "starting" | "running" | "done" | "error";
  source: Source | null;
  model: string | null;
  startSequence: string | null;
  startMean: number | null;
  bestSequence: string | null;
  bestMean: number | null;
  entries: RoundEntry[];
  shown: Shown | null;
  error: string | null;
}

const initial: State = {
  status: "idle", source: null, model: null, startSequence: null, startMean: null,
  bestSequence: null, bestMean: null, entries: [], shown: null, error: null,
};

type Action = { type: "begin" } | { type: "fail"; message: string } | { type: "event"; event: RunEvent };

function position(mutation: string): number | null {
  const match = /^[A-Z](\d+)[A-Z]$/.exec(mutation);
  return match ? Number(match[1]) : null;
}

function reducer(state: State, action: Action): State {
  if (action.type === "begin") return { ...initial, status: "starting" };
  if (action.type === "fail") return { ...state, status: "error", error: action.message };
  const event = action.event;
  switch (event.type) {
    case "start":
      return {
        ...state, status: "running", source: event.source, model: event.model,
        startSequence: event.sequence, startMean: event.mean, bestSequence: event.sequence, bestMean: event.mean,
        shown: { pdb: event.pdb, plddt: event.plddt, round: 0, highlight: null },
      };
    case "round": {
      const { entry } = event;
      const kept = entry.kept && event.sequence !== null;
      return {
        ...state,
        entries: [...state.entries, entry],
        bestSequence: kept ? event.sequence : state.bestSequence,
        bestMean: kept ? entry.mean_after : state.bestMean,
        shown: event.pdb && event.plddt
          ? { pdb: event.pdb, plddt: event.plddt, round: entry.round, highlight: position(entry.mutation) }
          : state.shown,
      };
    }
    case "done":
      return { ...state, status: "done", bestSequence: event.best_sequence, bestMean: event.best_mean };
    case "error":
      return { ...state, status: "error", error: event.message };
  }
}

const SOURCE_LABEL: Record<Source, string> = {
  live: "Live run: Gemma 4 proposing, ESMFold scoring",
  backup: "Replay of a saved real run (works offline)",
  fake: "Example data, not a real run",
};

export default function Home() {
  const [state, dispatch] = useReducer(reducer, initial);
  const close = useRef<(() => void) | null>(null);
  const busy = state.status === "starting" || state.status === "running";

  const listen = (path: string) => {
    close.current?.();
    close.current = openStream(path, (event) => dispatch({ type: "event", event }));
  };

  const run = async () => {
    dispatch({ type: "begin" });
    try {
      const runId = await startRun(MAX_ROUNDS);
      listen(`/api/runs/${runId}/stream`);
    } catch (err) {
      dispatch({ type: "fail", message: err instanceof Error ? err.message : String(err) });
    }
  };

  const replay = () => {
    dispatch({ type: "begin" });
    listen("/api/replay");
  };

  const gain = state.bestMean !== null && state.startMean !== null ? state.bestMean - state.startMean : null;
  const shownEntry = state.entries.find((e) => e.round === state.shown?.round);

  return (
    <main className="min-h-screen bg-slate-50">
      <header className="flex flex-wrap items-center justify-between gap-4 border-b border-slate-200 bg-white px-6 py-4">
        <div className="flex items-center gap-3">
          <div className="rounded-lg border border-blue-100 bg-blue-50 p-2 text-blue-700">
            <Dna className="h-5 w-5" />
          </div>
          <div>
            <h1 className="text-base font-semibold tracking-tight">alphaRefold</h1>
            <p className="text-xs text-slate-500">A Gemma 4 agent repairs a damaged protein, one mutation per round</p>
          </div>
        </div>
        <div className="flex flex-wrap gap-2">
          <button
            onClick={run}
            disabled={busy}
            className="flex items-center gap-2 rounded-lg bg-blue-600 px-4 py-2 text-sm font-medium text-white hover:bg-blue-700 disabled:opacity-50"
          >
            <Activity className="h-4 w-4" /> Run agent
          </button>
          <button
            onClick={replay}
            disabled={busy}
            className="flex items-center gap-2 rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm font-medium hover:bg-slate-50 disabled:opacity-50"
          >
            <History className="h-4 w-4" /> Replay saved run
          </button>
          <button
            onClick={() => window.print()}
            className="flex items-center gap-2 rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm font-medium hover:bg-slate-50"
          >
            <Printer className="h-4 w-4" /> Print
          </button>
        </div>
      </header>

      <div className="mx-auto grid max-w-7xl grid-cols-1 gap-6 p-4 sm:p-6 lg:grid-cols-12">
        <section className="flex flex-col gap-4 lg:col-span-7">
          <div className="rounded-2xl border border-slate-200 bg-white p-4">
            <div className="mb-3 flex flex-wrap items-baseline justify-between gap-2">
              <h2 className="text-sm font-semibold">
                {state.shown === null
                  ? "Predicted structure"
                  : state.shown.round === 0
                    ? "Damaged starting protein"
                    : `Round ${state.shown.round}: ${shownEntry?.mutation ?? ""} ${shownEntry?.kept ? "(kept)" : "(reverted)"}`}
              </h2>
              {state.source && (
                <span
                  className={`rounded-full px-2 py-0.5 text-xs font-medium ${
                    state.source === "fake" ? "bg-amber-100 text-amber-800" : "bg-slate-100 text-slate-700"
                  }`}
                >
                  {SOURCE_LABEL[state.source]}
                </span>
              )}
            </div>
            <StructureView
              pdb={state.shown?.pdb ?? null}
              plddt={state.shown?.plddt ?? null}
              round={state.shown?.round ?? 0}
              highlight={state.shown?.highlight ?? null}
            />
            <div className="mt-3 flex flex-wrap gap-3 text-xs text-slate-600">
              {BANDS.map((band) => (
                <span key={band.label} className="flex items-center gap-1.5">
                  <span className="h-3 w-3 rounded-full" style={{ backgroundColor: band.colour }} />
                  {band.label} ({band.range})
                </span>
              ))}
              <span className="flex items-center gap-1.5">
                <span className="h-3 w-3 rounded-full bg-[#d946ef]" /> Mutated bead
              </span>
            </div>
          </div>

          <div className="rounded-2xl border border-slate-200 bg-white p-4">
            <h2 className="mb-2 text-sm font-semibold">Mean pLDDT confidence by round</h2>
            {state.startMean === null ? (
              <p className="text-sm text-slate-500">No run yet.</p>
            ) : (
              <>
                <div className="mb-2 flex flex-wrap gap-6 text-sm">
                  <span>Start: <b>{state.startMean.toFixed(1)}</b></span>
                  <span>Best: <b>{state.bestMean?.toFixed(1)}</b></span>
                  {gain !== null && <span>Change: <b>{gain >= 0 ? "+" : ""}{gain.toFixed(1)}</b></span>}
                  {state.model && <span className="text-slate-500">Model: {state.model}</span>}
                </div>
                <ScoreChart startMean={state.startMean} entries={state.entries} maxRounds={MAX_ROUNDS} />
              </>
            )}
          </div>
        </section>

        <section className="flex flex-col gap-4 lg:col-span-5">
          <div className="rounded-2xl border border-slate-200 bg-white p-4">
            <div className="mb-3 flex items-center justify-between">
              <h2 className="text-sm font-semibold">Agent commentary</h2>
              <span className="text-xs text-slate-500">
                {state.status === "idle" && "Waiting"}
                {state.status === "starting" && "Folding the starting protein..."}
                {state.status === "running" && `Round ${state.entries.length + 1} of ${MAX_ROUNDS} in progress`}
                {state.status === "done" && `Finished after ${state.entries.length} rounds`}
                {state.status === "error" && "Stopped"}
              </span>
            </div>
            {state.error && (
              <p className="mb-3 rounded-lg border border-rose-200 bg-rose-50 p-2 text-xs text-rose-700">{state.error}</p>
            )}
            <ol className="flex flex-col gap-2">
              {state.entries.map((e) => (
                <li
                  key={e.round}
                  data-testid="round-entry"
                  data-round={e.round}
                  data-mutation={e.mutation}
                  className={`rounded-lg border p-3 text-sm ${
                    e.kept ? "border-blue-200 bg-blue-50" : "border-orange-200 bg-orange-50"
                  }`}
                >
                  <div className="flex flex-wrap items-baseline justify-between gap-2">
                    <span className="font-semibold">
                      Round {e.round}: {e.mutation || "skipped"}
                    </span>
                    <span className="font-mono text-xs">
                      {e.mean_before.toFixed(1)} → {e.mean_after.toFixed(1)} · {e.kept ? "kept" : e.mutation ? "reverted" : "no change"}
                    </span>
                  </div>
                  <p className="mt-1 text-slate-700">{e.reason}</p>
                </li>
              ))}
            </ol>
          </div>

          <div className="rounded-2xl border border-slate-200 bg-white p-4 text-sm text-slate-700">
            <h2 className="mb-2 text-sm font-semibold">What the score means</h2>
            <p>
              Each round ESMFold predicts the protein&apos;s 3D shape and gives every bead a pLDDT score from 0 to 100:
              its confidence in its own prediction. The agent keeps a mutation only if the average confidence rises.
            </p>
            <p className="mt-2">
              High confidence suggests a chain that folds like a well-ordered protein; it is not a lab measurement of
              stability. A sequence that scores like the healthy one only resembles it in the predictor&apos;s eyes, so a
              real lab test would come next.
            </p>
            <p className="mt-2 text-xs text-slate-500">API: {API_URL}</p>
          </div>
        </section>
      </div>
    </main>
  );
}
