import type { RoundEntry } from "@/lib/api";

interface Props {
  startMean: number;
  entries: RoundEntry[];
  maxRounds: number;
}

const W = 420;
const H = 200;
const PAD = 32;

/** Mean pLDDT by round: the line is the best kept score, dots are each attempt (hollow = reverted). */
export default function ScoreChart({ startMean, entries, maxRounds }: Props) {
  const tried = entries.filter((e) => e.mutation !== "");
  const values = [startMean, ...tried.map((e) => e.mean_after)];
  const lo = Math.max(0, Math.floor(Math.min(...values) - 2));
  const hi = Math.min(100, Math.ceil(Math.max(...values) + 2));
  const x = (round: number) => PAD + (round / maxRounds) * (W - 2 * PAD);
  const y = (score: number) => H - PAD - ((score - lo) / Math.max(1, hi - lo)) * (H - 2 * PAD);

  const best: [number, number][] = [[0, startMean]];
  for (const e of entries) best.push([e.round, e.kept ? e.mean_after : e.mean_before]);

  return (
    <svg viewBox={`0 0 ${W} ${H}`} className="w-full" role="img" aria-label="Mean pLDDT confidence by round">
      <line x1={PAD} y1={H - PAD} x2={W - PAD} y2={H - PAD} stroke="#cbd5e1" />
      <line x1={PAD} y1={PAD} x2={PAD} y2={H - PAD} stroke="#cbd5e1" />
      <text x={PAD - 6} y={y(hi)} textAnchor="end" dominantBaseline="middle" className="fill-slate-500 text-[10px]">{hi}</text>
      <text x={PAD - 6} y={y(lo)} textAnchor="end" dominantBaseline="middle" className="fill-slate-500 text-[10px]">{lo}</text>
      <text x={W / 2} y={H - 6} textAnchor="middle" className="fill-slate-500 text-[10px]">round</text>
      <line x1={x(0)} y1={y(startMean)} x2={x(maxRounds)} y2={y(startMean)} stroke="#94a3b8" strokeDasharray="4 4" />
      <polyline
        fill="none"
        stroke="#1d4ed8"
        strokeWidth={2}
        points={best.map(([r, s]) => `${x(r)},${y(s)}`).join(" ")}
      />
      {tried.map((e) => (
        <circle
          key={e.round}
          cx={x(e.round)}
          cy={y(e.mean_after)}
          r={4}
          fill={e.kept ? "#1d4ed8" : "white"}
          stroke={e.kept ? "#1d4ed8" : "#f97316"}
          strokeWidth={2}
        >
          <title>{`Round ${e.round} ${e.mutation}: ${e.mean_after.toFixed(1)} (${e.kept ? "kept" : "reverted"})`}</title>
        </circle>
      ))}
    </svg>
  );
}
