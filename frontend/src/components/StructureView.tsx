"use client";

import { useEffect, useRef, useState } from "react";
import { bandColour } from "@/lib/api";

type Viewer = {
  clear: () => void;
  addModel: (data: string, format: string) => unknown;
  setStyle: (sel: object, style: object) => void;
  zoomTo: () => void;
  render: () => void;
  resize: () => void;
};

interface Props {
  pdb: string | null;
  plddt: number[] | null;
  round: number; // the round whose structure is shown, 0 for the start
  highlight: number | null; // 1-indexed position mutated in that round
}

/** 3Dmol.js cartoon of a predicted structure, coloured per bead by pLDDT confidence. */
export default function StructureView({ pdb, plddt, round, highlight }: Props) {
  const host = useRef<HTMLDivElement>(null);
  const viewer = useRef<Viewer | null>(null);
  const [failed, setFailed] = useState<string | null>(null);

  useEffect(() => {
    if (!pdb || !plddt || !host.current) return;
    let cancelled = false;
    import("3dmol")
      .then((mol) => {
        if (cancelled || !host.current) return;
        if (!viewer.current) {
          viewer.current = mol.createViewer(host.current, { backgroundColor: "white" }) as unknown as Viewer;
        }
        const v = viewer.current;
        v.clear();
        v.addModel(pdb, "pdb");
        const colourOf = (atom: { resi: number }) => bandColour(plddt[atom.resi - 1] ?? 0);
        v.setStyle({}, { cartoon: { colorfunc: colourOf } });
        if (highlight) {
          v.setStyle({ resi: highlight }, { cartoon: { colorfunc: colourOf }, stick: { color: "#d946ef" } });
        }
        v.zoomTo();
        v.render();
      })
      .catch((err: unknown) => {
        if (!cancelled) setFailed(err instanceof Error ? err.message : String(err));
      });
    return () => {
      cancelled = true;
    };
  }, [pdb, plddt, highlight]);

  return (
    <div
      data-testid="structure-view"
      data-round={String(round)}
      data-color-by="plddt"
      className="relative h-[420px] w-full overflow-hidden rounded-xl border border-slate-200 bg-white"
    >
      <div ref={host} className="absolute inset-0" />
      {!pdb && (
        <p className="absolute inset-0 flex items-center justify-center text-sm text-slate-500">
          Press Run or Replay to load the damaged protein.
        </p>
      )}
      {failed && (
        <p className="absolute bottom-2 left-2 text-xs text-rose-600">3D view failed to load: {failed}</p>
      )}
    </div>
  );
}
