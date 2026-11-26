# alphaRefold

An AI agent that repairs a broken protein by trial and error, using a structure predictor as its lab bench. Built for the Gemma hackathon with Gemma 4 and native function calling.

We take a small, well-known protein (ubiquitin, 76 beads), deliberately damage its core, then let a Gemma 4 agent repair it one mutation at a time for up to 10 rounds. Each round it folds the sequence, finds the floppiest stretch, proposes one swap and explains why. If the score rose the change is kept, otherwise it is undone and the agent is told.

- **[idea.md](idea.md)** — what a protein is, how the loop works, architecture, limitations
- **[DEMO.md](DEMO.md)** — the 3-minute demo script and plain answers to likely questions
- **[issues.md](issues.md)** — the task breakdown and who owns what

## Setup

```bash
# 1. Python dependencies (agent, tools, API, tests)
pip install -r requirements.txt
python3 -m playwright install chromium   # only needed for the browser tests

# 2. Gemma 4 through Ollama (several GB, start it early)
ollama pull gemma4:12b

# 3. The API, from the repo root
uvicorn api.server:app --port 8000

# 4. The web page, in a second terminal
cd frontend
npm ci
npm run dev        # http://localhost:3000, talks to the API at NEXT_PUBLIC_API_URL (default http://127.0.0.1:8000)
```

The agent talks to Ollama at `localhost:11434`. To use a model on another machine instead, forward that port over SSH and leave the window open:

```bash
ssh -L 11434:localhost:11434 user@their-ip
```

`ollama list` in a second terminal confirms the model is reachable. `python3 tools/fold.py` checks that the ESMFold API (ESM Atlas) is folding new sequences.

## How it fits together

| Piece | What it does |
| --- | --- |
| `tools/fold.py` | Folds a sequence with ESMFold through the ESM Atlas API and caches the result in `data/cache/` |
| `tools/` logic tools | `find_weak_regions`, `apply_mutation`, `commit_or_revert` |
| `agent.py` | Gemma 4 picks one mutation per round with native function calling; our code keeps the state |
| `api/server.py` | FastAPI: start a run, stream its rounds as Server-Sent Events, replay a saved run offline |
| `frontend/` | Next.js page: Run and Replay buttons, 3Dmol.js view coloured by pLDDT, score chart, commentary |
| [INTERFACE.md](INTERFACE.md) | The shared shapes, JSON Schemas and API contract; fake-data examples are in `data/examples/` |

The score is ESMFold's pLDDT, a per-bead confidence from 0 to 100 in its own prediction. It is a proxy for how well a chain folds, not a lab measurement of stability, so a repaired sequence only resembles the healthy one in the predictor's eyes.

## Status

Hackathon project in progress. Checked on 26 Nov 2026.

| Piece | State |
| --- | --- |
| `fold()` | Working. The ESM Atlas API is folding new sequences again; results are cached in `data/cache/` |
| Logic tools | Working, 9 tests in `tests/test_tools.py` |
| Model | `gemma4:12b` via Ollama returns structured tool calls (smoke test in `tests/acceptance/test_b3_model.py`) |
| Agent loop | Runs against the real model and tools through the API; a full scripted 10-round run has not been done yet |
| API | Working: live runs, streaming and replay (`tests/test_api.py`) |
| Web page | Working against the API, with a 3Dmol.js view (`tests/test_frontend.py`). Replay uses the fake example run, clearly labelled, until a real backup run is saved |
| Target sequences | In `data/target.fasta`; healthy checked against UniProt P0CG48. Measured 26 Nov 2026: healthy mean pLDDT 90.54, damaged 87.24, a gap of 3.30. The demo needs a gap of at least 15, so the damaged sequence needs more damage before a full run |
| Backup run | Not saved yet (`data/backup_run.json`) |

## Team

| Name | Role |
| --- | --- |
| Joshua | Agent loop |
| Charles | `fold()` and tools |
| Louis | Logic tools |
| Tobi | Web API |
| Mish | Frontend and printing |
| Evan | Frontend |

## Tests

```bash
python3 tests/test_tools.py                    # the 9 logic tool tests
python3 -m pytest tests/test_api.py tests/test_frontend.py
python3 -m pytest tests/acceptance             # the frozen acceptance benchmarks B1 to B9
bash scripts/check_frozen.sh                   # fails if the acceptance tests were changed
```

## License

MIT, see [LICENSE](LICENSE). Note that Gemma's weights carry their own terms, so check them before redistributing anything that includes the model.
