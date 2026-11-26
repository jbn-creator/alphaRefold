# alphaRefold: GitHub issues

---

## Issue 0: Agree the shared interface (everyone, 0:00 to 0:10)

**Labels:** `blocker`, `core`  
**Assignee:** whole team

Before anyone codes, agree these function shapes so every role can build and test against fake data. Positions are 1-indexed.

```python
fold(sequence: str) -> {"pdb": str, "plddt": list[float], "mean": float}

find_weak_regions(plddt: list[float], threshold: float = 70) -> list[{"start": int, "end": int, "mean": float}]

apply_mutation(sequence: str, position: int, new_letter: str) -> {"ok": bool, "sequence": str, "error": str | None}

commit_or_revert(state: dict, candidate: dict) -> dict
# state = {"best_sequence": str, "best_mean": float, "history": list[round_entry]}
# round_entry = {"round": int, "mutation": "L45D", "reason": str,
#                "mean_before": float, "mean_after": float, "kept": bool}
```

The agent emits one `round_entry` per round; the UI renders from that list.

**Done when**
- [x] Shapes pasted into `INTERFACE.md` in the repo, with JSON Schemas and the API contract
- [ ] Everyone has read it and agrees
- [x] A fake-data example of one `fold()` result and one `round_entry` is committed in `data/examples/`

---

## Issue 1: Agent loop with Gemma 4 function calling (Joshua)

**Labels:** `core`  
**Owner:** Agent lead  
**Depends on:** Issue 0

Run Gemma 4 locally with Ollama and build the loop that lets it choose tools, read results and repeat.

**Tasks**
- [x] `gemma4:12b` working through Ollama on the demo laptop
- [x] One tool call end to end: smoke test in `tests/acceptance/test_b3_model.py`
- [x] System prompt: investigate before proposing, one mutation per round, always explain why in 1 to 2 sentences, never invent scores
- [x] Loop with a hard cap of 10 rounds; our code holds state, not the model
- [x] Validate every tool call; retry once on a malformed call, then skip the round
- [x] Emit one `round_entry` per round for the UI

**Done when:** a full run completes with the real tools and every round produces a valid `round_entry`.

---

## Issue 2: `fold()` tool and result caching

**Labels:** `core`, `blocker`  
**Owner:** Fold tool  
**Depends on:** Issue 0

**Tasks**
- [ ] First 10 minutes: check the ESMFold API address, sequence length limit and response format against its documentation (not yet verified)
- [x] Implement `fold(sequence)` returning the PDB text, per-bead pLDDT and the mean
- [x] Confirm the scale of the pLDDT values (0 to 1 or 0 to 100) and normalise to 0 to 100
- [x] Cache every result on disk, keyed by sequence, so repeated folds are instant and a backup run works offline
- [x] Handle timeouts and rate limits with one retry and a clear error

**Done when:** `fold()` returns a valid score for the healthy and damaged sequences, and a second call for the same sequence returns from cache.

---

## Issue 3: Logic tools (`find_weak_regions`, `apply_mutation`, `commit_or_revert`)

**Labels:** `core`  
**Owner:** Logic tools  
**Depends on:** Issue 0

Plain Python, no AI needed. Test each one from a script.

**Tasks**
- [x] `find_weak_regions()` groups consecutive beads below the threshold into stretches
- [x] `apply_mutation()` rejects invalid positions and letters outside the 20 amino acids, and refuses no-op mutations
- [x] `commit_or_revert()` keeps a change only if the mean score rose, and appends a `round_entry`
- [x] Unit tests with fake `fold()` results
- [x] Do not allow the same failed mutation to be retried (track it in history)

**Done when:** all three pass their tests and can be imported by the agent loop.

---

## Issue 4: Web API (Tobi)

**Labels:** `core`  
**Owner:** Web API  
**Depends on:** Issue 0

FastAPI app in `api/server.py`; the contract is in `INTERFACE.md`.

**Tasks**
- [x] `POST /api/runs` starts a live agent run on the damaged sequence
- [x] `GET /api/runs/{id}/stream` streams each `round_entry` with its structure as Server-Sent Events
- [x] `GET /api/replay` plays a saved run with no network (fake example until the backup exists)
- [x] Tests: `tests/test_api.py` (fake data, network blocked) and `tests/acceptance/test_b6_api.py`

**Done when:** the page can run and replay through it, and replay works with wifi off.

---

## Issue 5: Next.js screen and 3D view (Mish, Evan)

**Labels:** `ui`  
**Owner:** Screen and 3D view  
**Depends on:** Issues 0 and 4

The page is the Next.js app in `frontend/`, using 3Dmol.js for the structure.

**Tasks**
- [x] Layout: 3D view on the left, score chart and commentary feed on the right
- [x] Run button that starts the agent through the API and streams rounds as they finish
- [x] Commentary feed shows each round: mutation, the agent's reason, score before and after, kept or reverted
- [x] Chart of mean pLDDT by round, reverted attempts shown as hollow dots
- [x] Build against the fake data from Issue 0 until the real loop is ready, labelled as example data on screen
- [x] "Replay saved run" button that plays a cached run with no network
- [x] 3Dmol.js view of each round's predicted structure, coloured by pLDDT with a legend, mutated bead highlighted
- [ ] Side-by-side or toggle view of the damaged start and the current best
- [x] No timer-driven fake progress and no hard-coded scores; the RMSD display is removed until Issue 9 provides a reference structure
- [x] Browser test: `tests/test_frontend.py` and `tests/acceptance/test_b7_b8_frontend.py`

**Done when:** one click runs the whole thing on screen, the view updates every round, and the replay button works with wifi off.

---

## Issue 6: Target protein, baseline check and demo story

**Labels:** `science`, `blocker`  
**Owner:** Science and story  
**Depends on:** Issue 2 (needs a working `fold()`)

**Tasks**
- [x] Confirm the target sequence (first choice: ubiquitin, 76 beads) against UniProt
- [x] Find 4 to 6 buried oily positions in the core and swap them for charged or polar letters to create the damaged sequence
- [ ] **By 0:15:** fold healthy and damaged, report the score gap. Aim for 15+ points. If smaller, damage more or scramble a whole stretch
- [x] Commit both sequences to `data/target.fasta`
- [ ] After the first good run, save it as the backup replay
- [x] Write the 3-minute demo script (rehearsal still to do)
- [x] Finish the README: team names, license, accurate setup commands
- [x] Prepare plain answers to: what is a protein, what does pLDDT mean, why does the agent revert changes, what is not claimed (a lab test would be next)

**Done when:** the baseline gap is confirmed, a backup run exists, and everyone can give the demo.

---

## Issue 7: Integration (1:00)

**Labels:** `core`  
**Owners:** Agent lead and Logic tools, with help from Fold tool  
**Depends on:** Issues 1, 2, 3

**Tasks**
- [ ] Connect the agent loop to the real `fold()` and logic tools
- [ ] Run a full 10-round run and check the score trends up
- [ ] Fix prompt or tool-call problems found (invalid mutations, repeated guesses)
- [ ] Hand the working loop to the Screen and 3D view owners

**Done when:** a complete run works from a script with real tools.

---

## Issue 8: Run the full demo end to end (1:30 to 1:50)

**Labels:** `core`, `ui`  
**Owners:** Screen and 3D view  
**Depends on:** Issues 4, 5, 7

**Tasks**
- [x] 3D view part of the Next.js page
- [x] Connect the page to the real agent loop through the API
- [ ] Test the full run three times; save the best as the backup
- [ ] Check the page on the demo laptop at presentation resolution

**Done when:** one click runs the full demo and the replay works offline.

---

## Issue 9 (stretch): Compare to the AlphaFold reference

**Labels:** `stretch`  
**Owner:** whoever is free after 1:30  
**Depends on:** Issue 8 done

Only start once the core demo works end to end.

**Tasks**
- [ ] Download the healthy protein's structure from the AlphaFold DB and cache it (URL and format not yet verified)
- [ ] Add `compare_to_reference(candidate_pdb)` returning RMSD (lower = closer), using Biopython
- [ ] Show RMSD as a second line on the chart and give it to the agent each round (the page shows no RMSD until this exists)
- [ ] If it does not land, drop it and do not mention AlphaFold as part of the pipeline in the demo

**Done when:** the agent sees RMSD each round and the chart shows it falling as the score rises.
