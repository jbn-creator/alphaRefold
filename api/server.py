"""alphaRefold web API: start a live agent run, stream its rounds, or replay a saved run.

Run with: uvicorn api.server:app --port 8000. The contract is in INTERFACE.md.
"""
import asyncio
import json
import sys
import threading
import uuid
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
BACKUP = ROOT / "data" / "backup_run.json"
FAKE_RUN = ROOT / "data" / "examples" / "fake_run.json"
TARGET = ROOT / "data" / "target.fasta"

app = FastAPI(title="alphaRefold")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

RUNS: dict[str, dict] = {}
LOCK = threading.Lock()


def read_target(name="damaged"):
    records, header = {}, None
    for line in TARGET.read_text().splitlines():
        line = line.strip()
        if line.startswith(">"):
            header = line[1:].split()[0].lower()
            records[header] = ""
        elif line and header:
            records[header] += line
    return records[name]


class RunRequest(BaseModel):
    rounds: int = Field(10, ge=1, le=10)


def _emit(run, event):
    with LOCK:
        run["events"].append(event)
        if event["type"] in ("done", "error"):
            run["status"] = event["type"] if event["type"] == "error" else "done"


def _live(run, rounds):
    """Run the real agent with the real tools in a background thread."""
    try:
        import agent
        from tools.commit import commit_or_revert
        from tools.fold import fold
        from tools.mutate import apply_mutation
        from tools.weak_regions import find_weak_regions

        sequence = read_target()
        start = fold(sequence)
        _emit(run, {"type": "start", "source": "live", "model": agent.MODEL, "sequence": sequence,
                    "mean": start["mean"], "pdb": start["pdb"], "plddt": start["plddt"]})

        last_fold = {}

        def recording_fold(seq):
            result = fold(seq)
            last_fold.update(sequence=seq, result=result)
            return result

        tools = {"fold": recording_fold, "find_weak_regions": find_weak_regions,
                 "apply_mutation": apply_mutation, "commit_or_revert": commit_or_revert}
        best_seq, best_mean = sequence, start["mean"]
        for entry in agent.run(sequence, tools, rounds=rounds):
            if entry["mutation"]:
                seq, result = last_fold["sequence"], last_fold["result"]
                if entry["kept"]:
                    best_seq, best_mean = seq, entry["mean_after"]
                _emit(run, {"type": "round", "entry": entry, "sequence": seq,
                            "pdb": result["pdb"], "plddt": result["plddt"]})
            else:
                _emit(run, {"type": "round", "entry": entry, "sequence": None, "pdb": None, "plddt": None})
        _emit(run, {"type": "done", "best_sequence": best_seq, "best_mean": best_mean})
    except Exception as exc:  # report every failure to the stream instead of hanging it
        _emit(run, {"type": "error", "message": f"{type(exc).__name__}: {exc}"})


def _sse(event):
    return f"data: {json.dumps(event)}\n\n"


@app.get("/api/health")
def health():
    return {"ok": True, "backup": BACKUP.exists()}


@app.post("/api/runs", status_code=202)
def start_run(req: RunRequest | None = None):
    req = req or RunRequest()
    run_id = uuid.uuid4().hex[:12]
    run = {"run_id": run_id, "status": "running", "events": []}
    with LOCK:
        RUNS[run_id] = run
    threading.Thread(target=_live, args=(run, req.rounds), daemon=True).start()
    return {"run_id": run_id}


def _get_run(run_id):
    run = RUNS.get(run_id)
    if run is None:
        raise HTTPException(404, f"unknown run {run_id}")
    return run


@app.get("/api/runs/{run_id}")
def run_status(run_id: str):
    run = _get_run(run_id)
    with LOCK:
        return {"run_id": run_id, "status": run["status"], "events": list(run["events"])}


@app.get("/api/runs/{run_id}/stream")
async def run_stream(run_id: str):
    run = _get_run(run_id)

    async def events():
        sent = 0
        while True:
            with LOCK:
                pending = run["events"][sent:]
            for event in pending:
                yield _sse(event)
                if event["type"] in ("done", "error"):
                    return
            sent += len(pending)
            await asyncio.sleep(0.2)

    return StreamingResponse(events(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@app.get("/api/replay")
async def replay(source: str | None = None, delay: float = 0.8):
    if source is None:
        source = "backup" if BACKUP.exists() else "fake"
    path = {"backup": BACKUP, "fake": FAKE_RUN}.get(source)
    if path is None or not path.exists():
        raise HTTPException(404, f"no {source} run to replay")
    saved = json.loads(path.read_text())
    delay = min(max(delay, 0.0), 5.0)

    async def events():
        start = saved["start"]
        yield _sse({"type": "start", "source": source, "model": saved["model"], "sequence": start["sequence"],
                    "mean": start["mean"], "pdb": start["pdb"], "plddt": start["plddt"]})
        for record in saved["rounds"]:
            await asyncio.sleep(delay)
            yield _sse({"type": "round", "entry": record["entry"], "sequence": record["sequence"],
                        "pdb": record["pdb"], "plddt": record["plddt"]})
        yield _sse({"type": "done", "best_sequence": saved["best_sequence"], "best_mean": saved["best_mean"]})

    return StreamingResponse(events(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})
