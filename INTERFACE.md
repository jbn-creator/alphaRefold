# alphaRefold interface

The shapes every part of the project builds against. Positions are 1-indexed. Scores are
ESMFold pLDDT, a per-bead confidence from 0 to 100, not a stability measurement.

Fake-data examples for building the UI without a model or the fold API live in
[`data/examples/`](data/examples/).

## Python tools

```python
fold(sequence: str) -> {"pdb": str, "plddt": list[float], "mean": float}
# ESMFold via the ESM Atlas API. Cached on disk in data/cache/<sha256(sequence)[:16]>.json.

find_weak_regions(plddt: list[float], threshold: float = 70) -> list[{"start": int, "end": int, "mean": float}]

apply_mutation(sequence: str, position: int, new_letter: str) -> {"ok": bool, "sequence": str, "error": str | None}

commit_or_revert(state: dict, candidate: dict) -> dict
# state     = {"best_sequence": str, "best_mean": float, "best_plddt": list[float], "history": list[round_entry]}
# candidate = {"round": int, "mutation": "L45D", "reason": str, "sequence": str, "mean": float, "plddt": list[float]}
# Keeps the candidate only if candidate["mean"] > state["best_mean"]; always appends one round_entry.
```

The agent (`agent.py`) emits one `round_entry` per round; the UI renders from that list.

## round_entry

One per round. `mutation` is written old letter, position, new letter (`L45D`). A skipped round
(the model failed to make a valid call twice) has `mutation: ""`, `kept: false` and
`mean_after == mean_before`.

```json round_entry
{
  "$schema": "https://json-schema.org/draft/2020-12/schema",
  "title": "round_entry",
  "type": "object",
  "required": ["round", "mutation", "reason", "mean_before", "mean_after", "kept"],
  "additionalProperties": false,
  "properties": {
    "round": {"type": "integer", "minimum": 1, "maximum": 10},
    "mutation": {"type": "string", "pattern": "^([ACDEFGHIKLMNPQRSTVWY][0-9]+[ACDEFGHIKLMNPQRSTVWY])?$"},
    "reason": {"type": "string"},
    "mean_before": {"type": "number", "minimum": 0, "maximum": 100},
    "mean_after": {"type": "number", "minimum": 0, "maximum": 100},
    "kept": {"type": "boolean"}
  }
}
```

## backup_run

A saved run (`data/backup_run.json`) that the API and `agent.py --replay` play back with no
network. Each round keeps the candidate's sequence and structure so the 3D view can show it;
skipped rounds have `sequence`, `pdb` and `plddt` set to `null`. The prompts sent to Gemma and
its replies are logged next to it in `data/backup_run_prompts.jsonl`, one JSON object per model
call: `{"round": int, "request": {...}, "response": {"content": str, "tool_calls": [{"name": str, "arguments": {...}}]}}`.

```json backup_run
{
  "$schema": "https://json-schema.org/draft/2020-12/schema",
  "title": "backup_run",
  "type": "object",
  "required": ["model", "start", "rounds", "best_sequence", "best_mean"],
  "properties": {
    "model": {"type": "string"},
    "fake": {"type": "boolean"},
    "start": {
      "type": "object",
      "required": ["sequence", "mean", "pdb", "plddt"],
      "properties": {
        "sequence": {"type": "string", "pattern": "^[ACDEFGHIKLMNPQRSTVWY]+$"},
        "mean": {"type": "number"},
        "pdb": {"type": "string"},
        "plddt": {"type": "array", "items": {"type": "number"}}
      }
    },
    "rounds": {
      "type": "array",
      "minItems": 1,
      "maxItems": 10,
      "items": {
        "type": "object",
        "required": ["entry", "sequence", "pdb", "plddt"],
        "properties": {
          "entry": {"type": "object"},
          "sequence": {"type": ["string", "null"]},
          "pdb": {"type": ["string", "null"]},
          "plddt": {"type": ["array", "null"], "items": {"type": "number"}}
        }
      }
    },
    "best_sequence": {"type": "string"},
    "best_mean": {"type": "number"}
  }
}
```

## Web API (`api/server.py`, FastAPI)

Run with `uvicorn api.server:app --port 8000`.

| Method and path | Returns |
| --- | --- |
| `GET /api/health` | `{"ok": true, "backup": bool}` |
| `POST /api/runs` body `{"rounds": 1..10}` (default 10) | `{"run_id": str}`; starts a live run on the damaged sequence in `data/target.fasta` |
| `GET /api/runs/{run_id}/stream` | Server-Sent Events for that run, from the beginning |
| `GET /api/runs/{run_id}` | `{"run_id", "status": "running" \| "done" \| "error", "events": [...]}` |
| `GET /api/replay?source=backup\|fake&delay=seconds` | Server-Sent Events replaying `data/backup_run.json` (default when it exists) or `data/examples/fake_run.json`. No network needed |

Every SSE `data:` line is one JSON event with a `type`:

| type | Fields |
| --- | --- |
| `start` | `source` (`live`, `backup` or `fake`), `model`, `sequence`, `mean`, `pdb`, `plddt` |
| `round` | `entry` (a `round_entry`), `sequence`, `pdb`, `plddt` (all `null` for a skipped round) |
| `done` | `best_sequence`, `best_mean` |
| `error` | `message` |

The stream ends after `done` or `error`. Events of a replay with `source: "fake"` are invented
example data and the UI labels them as such.

## Frontend contract (`frontend/`)

- The API base URL comes from `NEXT_PUBLIC_API_URL` (default `http://127.0.0.1:8000`).
- A button whose name starts with "Run" starts a live run; one starting with "Replay" plays the backup.
- Each round is an element with `data-testid="round-entry"`, `data-round` and `data-mutation`.
- The 3D view is `data-testid="structure-view"` with `data-round` (the round whose structure is
  shown, `0` for the start) and `data-color-by="plddt"`, rendered with 3Dmol.js.
