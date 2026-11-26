"""API tests against the fake-data examples, with outbound network blocked.

Run with: python3 -m pytest tests/test_api.py
The frozen acceptance test (tests/acceptance/test_b6_api.py) covers live runs and the real backup.
"""
import json
import os
import re
import socket
import subprocess
import sys
import time
from pathlib import Path

import httpx
import jsonschema
import pytest

ROOT = Path(__file__).resolve().parents[1]
FAKE_RUN = ROOT / "data" / "examples" / "fake_run.json"

BLOCK = '''
import socket
_LOCAL = {"127.0.0.1", "::1", "localhost", "0.0.0.0", None, ""}
_connect, _getaddrinfo = socket.socket.connect, socket.getaddrinfo
def connect(self, address):
    if isinstance(address, tuple) and address[0] not in _LOCAL:
        raise OSError("network blocked by test: %r" % (address,))
    return _connect(self, address)
def getaddrinfo(host, *a, **k):
    if host not in _LOCAL:
        raise socket.gaierror("network blocked by test: %r" % (host,))
    return _getaddrinfo(host, *a, **k)
socket.socket.connect, socket.getaddrinfo = connect, getaddrinfo
'''


def schema(name):
    text = (ROOT / "INTERFACE.md").read_text()
    return json.loads(re.search(r"```json " + name + r"\n(.*?)```", text, re.S).group(1))


@pytest.fixture(scope="module")
def offline_api(tmp_path_factory):
    block = tmp_path_factory.mktemp("block")
    (block / "sitecustomize.py").write_text(BLOCK)
    env = dict(os.environ, PYTHONPATH=str(block))
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    proc = subprocess.Popen([sys.executable, "-m", "uvicorn", "api.server:app", "--port", str(port)],
                            cwd=ROOT, env=env)
    base = f"http://127.0.0.1:{port}"
    for _ in range(60):
        try:
            httpx.get(f"{base}/api/health", timeout=2)
            break
        except httpx.HTTPError:
            time.sleep(0.5)
    yield base
    proc.terminate()
    proc.wait(timeout=10)


def read_stream(url):
    events = []
    with httpx.stream("GET", url, timeout=60) as resp:
        assert resp.status_code == 200
        for line in resp.iter_lines():
            if line.startswith("data:"):
                events.append(json.loads(line[5:]))
    return events


def test_fake_run_matches_backup_schema():
    jsonschema.validate(json.loads(FAKE_RUN.read_text()), schema("backup_run"))


def test_health(offline_api):
    assert httpx.get(f"{offline_api}/api/health").json()["ok"] is True


def test_fake_replay_streams_valid_round_entries_offline(offline_api):
    fake = json.loads(FAKE_RUN.read_text())
    events = read_stream(f"{offline_api}/api/replay?source=fake&delay=0")
    assert [e["type"] for e in events] == ["start"] + ["round"] * len(fake["rounds"]) + ["done"]
    assert events[0]["source"] == "fake" and events[0]["pdb"].startswith(("ATOM", "HEADER", "PARENT", "REMARK"))
    entry_schema = schema("round_entry")
    for i, event in enumerate(events[1:-1], start=1):
        jsonschema.validate(event["entry"], entry_schema)
        assert event["entry"]["round"] == i
        assert len(event["plddt"]) == len(events[0]["plddt"])
    assert [e["entry"] for e in events[1:-1]] == [r["entry"] for r in fake["rounds"]]
    assert events[-1]["best_mean"] == fake["best_mean"]


def test_unknown_run_is_404(offline_api):
    assert httpx.get(f"{offline_api}/api/runs/nope").status_code == 404


def test_rounds_are_capped_at_ten(offline_api):
    assert httpx.post(f"{offline_api}/api/runs", json={"rounds": 11}).status_code == 422
    assert httpx.post(f"{offline_api}/api/runs", json={"rounds": 0}).status_code == 422


def test_unknown_replay_source_is_404(offline_api):
    assert httpx.get(f"{offline_api}/api/replay?source=nope").status_code == 404
