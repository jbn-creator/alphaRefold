"""Write the fake-data examples in data/examples/ for building the UI and API without a model.

fold_result.json is the real cached ESMFold result for the healthy sequence (an example of the
fold() shape). round_entry.json and fake_run.json are INVENTED example data: the run reuses the
healthy structure's coordinates with made-up pLDDT values and is marked "fake": true, so it is
never mistaken for a real run. Regenerate with: python3 scripts/make_fake_examples.py
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tools.commit import commit_or_revert  # noqa: E402
from tools.fold import fold  # noqa: E402
from tools.mutate import apply_mutation  # noqa: E402

OUT = ROOT / "data" / "examples"


def healthy_sequence():
    lines = (ROOT / "data" / "target.fasta").read_text().splitlines()
    return lines[lines.index(next(l for l in lines if l.startswith(">healthy"))) + 1].strip()


def with_bfactors(pdb, plddt_by_residue):
    """Rewrite the B-factor column so 3D colouring follows the given per-residue scores."""
    out = []
    for line in pdb.splitlines():
        if line.startswith("ATOM"):
            res = int(line[22:26])
            line = f"{line[:60]}{plddt_by_residue[res - 1]:6.2f}{line[66:]}"
        out.append(line)
    return "\n".join(out) + "\n"


def fake_scores(base, damp, sites):
    """Invented pLDDT: lower everywhere near the given sites, scaled by damp (0 = untouched)."""
    scores = []
    for i, p in enumerate(base, start=1):
        near = min(abs(i - s) for s in sites)
        drop = damp * max(0.0, 40.0 - 6.0 * near)
        scores.append(round(max(20.0, p - drop - 8.0 * damp), 2))
    return scores


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    healthy = fold(healthy_sequence())  # must already be in data/cache/
    (OUT / "fold_result.json").write_text(json.dumps(healthy, indent=1) + "\n")

    sites = [26, 30, 43, 50, 61, 67]
    seq = healthy_sequence()
    start_plddt = fake_scores(healthy["plddt"], 1.0, sites)
    start = {"sequence": seq, "mean": sum(start_plddt) / len(start_plddt),
             "pdb": with_bfactors(healthy["pdb"], start_plddt), "plddt": start_plddt}

    plan = [  # (position, new letter, damp after the change, reason)
        (26, "I", 0.75, "Example: position 26 sits in a low-confidence stretch, so try an oily letter to pack the core."),
        (30, "V", 0.85, "Example: a smaller oily letter at 30 might relieve crowding in the core."),
        (43, "I", 0.55, "Example: 43 faces the core, so a bulkier oily letter might pack it better."),
    ]
    state = {"best_sequence": seq, "best_mean": start["mean"], "best_plddt": start_plddt, "history": []}
    rounds = []
    for rnd, (pos, letter, damp, reason) in enumerate(plan, start=1):
        edit = apply_mutation(state["best_sequence"], pos, letter)
        plddt = fake_scores(healthy["plddt"], damp, sites)
        mean = sum(plddt) / len(plddt)
        candidate = {"round": rnd, "mutation": f"{state['best_sequence'][pos - 1]}{pos}{letter}",
                     "reason": reason, "sequence": edit["sequence"], "mean": mean, "plddt": plddt}
        state = commit_or_revert(state, candidate)
        rounds.append({"entry": state["history"][-1], "sequence": edit["sequence"],
                       "pdb": with_bfactors(healthy["pdb"], plddt), "plddt": plddt})

    run = {"model": "fake-example", "fake": True, "start": start, "rounds": rounds,
           "best_sequence": state["best_sequence"], "best_mean": state["best_mean"]}
    (OUT / "fake_run.json").write_text(json.dumps(run) + "\n")
    (OUT / "round_entry.json").write_text(json.dumps(rounds[0]["entry"], indent=1) + "\n")
    print("wrote", ", ".join(p.name for p in sorted(OUT.iterdir())))


if __name__ == "__main__":
    main()
