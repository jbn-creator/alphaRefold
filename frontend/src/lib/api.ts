// Types and helpers for the alphaRefold API. The contract is in INTERFACE.md at the repo root.

export const API_URL = (process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000").replace(/\/$/, "");

export interface RoundEntry {
  round: number;
  mutation: string; // "" for a skipped round
  reason: string;
  mean_before: number;
  mean_after: number;
  kept: boolean;
}

export type Source = "live" | "backup" | "fake";

export type RunEvent =
  | { type: "start"; source: Source; model: string; sequence: string; mean: number; pdb: string; plddt: number[] }
  | { type: "round"; entry: RoundEntry; sequence: string | null; pdb: string | null; plddt: number[] | null }
  | { type: "done"; best_sequence: string; best_mean: number }
  | { type: "error"; message: string };

export async function startRun(rounds = 10): Promise<string> {
  const resp = await fetch(`${API_URL}/api/runs`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ rounds }),
  });
  if (!resp.ok) throw new Error(`Could not start a run (HTTP ${resp.status})`);
  return (await resp.json()).run_id as string;
}

/** Open a Server-Sent Events stream and call onEvent for each event until done or error. */
export function openStream(path: string, onEvent: (event: RunEvent) => void): () => void {
  const source = new EventSource(`${API_URL}${path}`);
  source.onmessage = (message) => {
    const event = JSON.parse(message.data) as RunEvent;
    onEvent(event);
    if (event.type === "done" || event.type === "error") source.close();
  };
  source.onerror = () => {
    // EventSource would reconnect and replay from the start; stop instead and report it.
    if (source.readyState !== EventSource.CLOSED) {
      source.close();
      onEvent({ type: "error", message: `Lost the connection to the API at ${API_URL}` });
    }
  };
  return () => source.close();
}

/** pLDDT confidence bands, the same cut-offs the predictor's documentation uses. */
export const BANDS = [
  { min: 90, colour: "#1d4ed8", label: "Very confident", range: "90 and above" },
  { min: 70, colour: "#38bdf8", label: "Confident", range: "70 to 90" },
  { min: 50, colour: "#facc15", label: "Low", range: "50 to 70" },
  { min: 0, colour: "#f97316", label: "Very low (floppy)", range: "below 50" },
];

export function bandColour(plddt: number): string {
  return (BANDS.find((band) => plddt >= band.min) ?? BANDS[BANDS.length - 1]).colour;
}
