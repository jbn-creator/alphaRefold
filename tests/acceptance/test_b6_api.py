"""B6 API: start a run, stream round_entries, and replay the backup with outbound network blocked.

Contract (see INTERFACE.md): POST /api/runs -> {"run_id"}; GET /api/runs/{id}/stream and
GET /api/replay are Server-Sent Events whose data lines are JSON with "type" one of
start | round | done | error. A round event carries "entry" (a round_entry), "pdb" and "plddt".
GET /api/runs/{id} returns {"run_id", "status", "events"}.
"""
import json

import httpx
import jsonschema
import pytest

from conftest import BACKUP, blocked_env, interface_schema, sse_events, start_api, stop


def check_stream(events, expected_rounds):
    schema = interface_schema("round_entry")
    types = [e["type"] for e in events]
    assert "error" not in types, events[-1]
    assert types[0] == "start" and types[-1] == "done", types
    start = events[0]
    assert isinstance(start["pdb"], str) and start["pdb"].startswith(("ATOM", "HEADER", "MODEL", "PARENT", "REMARK"))
    assert len(start["plddt"]) > 0 and isinstance(start["mean"], (int, float))
    rounds = [e for e in events if e["type"] == "round"]
    assert len(rounds) == expected_rounds
    for i, event in enumerate(rounds, start=1):
        jsonschema.validate(event["entry"], schema)
        assert event["entry"]["round"] == i
        if event["entry"]["mutation"]:
            assert "ATOM" in event["pdb"]
            assert len(event["plddt"]) == len(start["plddt"])
    assert isinstance(events[-1]["best_mean"], (int, float))
    return rounds


@pytest.fixture(scope="module")
def live_api():
    proc, base = start_api()
    yield base
    stop(proc)


@pytest.fixture(scope="module")
def offline_api(block_dir):
    proc, base = start_api(blocked_env(block_dir))
    yield base
    stop(proc)


def test_b6_live_run_streams_valid_round_entries(live_api):
    resp = httpx.post(f"{live_api}/api/runs", json={"rounds": 1}, timeout=30)
    assert resp.status_code in (200, 201, 202), resp.text
    run_id = resp.json()["run_id"]
    events = sse_events(f"{live_api}/api/runs/{run_id}/stream")
    check_stream(events, expected_rounds=1)
    status = httpx.get(f"{live_api}/api/runs/{run_id}", timeout=10).json()
    assert status["run_id"] == run_id
    assert [e["type"] for e in status["events"]] == [e["type"] for e in events]


def test_b6_replay_works_offline(offline_api):
    backup = json.loads(BACKUP.read_text())
    events = sse_events(f"{offline_api}/api/replay", timeout=300)
    rounds = check_stream(events, expected_rounds=len(backup["rounds"]))
    assert [e["entry"] for e in rounds] == [r["entry"] for r in backup["rounds"]]
