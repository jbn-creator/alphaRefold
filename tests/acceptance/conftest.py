"""Shared helpers for the frozen acceptance benchmarks (B1 to B9).

FROZEN: do not edit after the `acceptance-frozen` tag. See scripts/check_frozen.sh.
"""
import hashlib
import json
import os
import re
import socket
import subprocess
import sys
import time
from pathlib import Path

import httpx
import pytest

ROOT = Path(__file__).resolve().parents[2]
CACHE_DIR = ROOT / "data" / "cache"
BACKUP = ROOT / "data" / "backup_run.json"
PROMPT_LOG = ROOT / "data" / "backup_run_prompts.jsonl"
INTERFACE = ROOT / "INTERFACE.md"
FRONTEND = ROOT / "frontend"
VALID = set("ACDEFGHIKLMNPQRSTVWY")
ROUND_ENTRY_KEYS = {"round", "mutation", "reason", "mean_before", "mean_after", "kept"}

THREE_TO_ONE = {
    "ALA": "A", "CYS": "C", "ASP": "D", "GLU": "E", "PHE": "F", "GLY": "G",
    "HIS": "H", "ILE": "I", "LYS": "K", "LEU": "L", "MET": "M", "ASN": "N",
    "PRO": "P", "GLN": "Q", "ARG": "R", "SER": "S", "THR": "T", "VAL": "V",
    "TRP": "W", "TYR": "Y",
}

# Loaded through PYTHONPATH as sitecustomize: refuses every non-loopback connection
# and every DNS lookup for a non-local host, so "works offline" is really tested.
BLOCK_NETWORK = '''
import socket
_LOCAL = {"127.0.0.1", "::1", "localhost", "0.0.0.0", None, ""}
_real_connect = socket.socket.connect
_real_connect_ex = socket.socket.connect_ex
_real_getaddrinfo = socket.getaddrinfo

def _host(address):
    if isinstance(address, tuple):
        return address[0]
    return None  # AF_UNIX path

def _check(sock, address):
    if sock.family == getattr(socket, "AF_UNIX", object()):
        return
    if _host(address) not in _LOCAL:
        raise OSError("network blocked by acceptance test: %r" % (address,))

def connect(self, address):
    _check(self, address)
    return _real_connect(self, address)

def connect_ex(self, address):
    _check(self, address)
    return _real_connect_ex(self, address)

def getaddrinfo(host, *args, **kwargs):
    if host not in _LOCAL:
        raise socket.gaierror("network blocked by acceptance test: %r" % (host,))
    return _real_getaddrinfo(host, *args, **kwargs)

socket.socket.connect = connect
socket.socket.connect_ex = connect_ex
socket.getaddrinfo = getaddrinfo
'''


# ---------- data helpers ----------

def read_fasta(path=ROOT / "data" / "target.fasta"):
    records, header = {}, None
    for line in Path(path).read_text().splitlines():
        line = line.strip()
        if not line:
            continue
        if line.startswith(">"):
            header = line[1:].split()[0].lower()
            records[header] = ""
        else:
            records[header] += line
    return records


def cache_path(seq):
    return CACHE_DIR / f"{hashlib.sha256(seq.encode()).hexdigest()[:16]}.json"


def pdb_ca(pdb_text):
    """(sequence, B-factors) read from the CA atoms of a PDB string."""
    letters, bfactors = [], []
    for line in pdb_text.splitlines():
        if line.startswith("ATOM") and line[12:16].strip() == "CA":
            letters.append(THREE_TO_ONE[line[17:20].strip()])
            bfactors.append(float(line[60:66]))
    return "".join(letters), bfactors


def cached_fold(seq):
    """Load a cached fold and check it is a real structure of exactly this sequence."""
    path = cache_path(seq)
    assert path.exists(), f"no cached fold for {seq} (expected {path.name})"
    data = json.loads(path.read_text())
    plddt = data["plddt"]
    assert len(plddt) == len(seq), "pLDDT length does not match the sequence"
    pdb_seq, bfac = pdb_ca(data["pdb"])
    assert pdb_seq == seq, "cached PDB residues do not match the sequence"
    scale = 100 if bfac and max(bfac) <= 1.0 else 1
    assert all(abs(b * scale - p) < 0.051 for b, p in zip(bfac, plddt)), \
        "cached pLDDT does not match the PDB B-factors"
    return {"pdb": data["pdb"], "plddt": plddt, "mean": sum(plddt) / len(plddt)}


def interface_schema(name):
    """JSON Schema from the ```json <name> fenced block in INTERFACE.md."""
    text = INTERFACE.read_text()
    match = re.search(r"```json[ \t]+" + re.escape(name) + r"[ \t]*\n(.*?)```", text, re.S)
    assert match, f"INTERFACE.md has no ```json {name} block"
    return json.loads(match.group(1))


def git(*args):
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True)


# ---------- process helpers ----------

def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture(scope="session")
def block_dir(tmp_path_factory):
    d = tmp_path_factory.mktemp("netblock")
    (d / "sitecustomize.py").write_text(BLOCK_NETWORK)
    return d


def blocked_env(block_dir):
    env = dict(os.environ)
    env["PYTHONPATH"] = str(block_dir) + os.pathsep + env.get("PYTHONPATH", "")
    for key in ("HTTP_PROXY", "HTTPS_PROXY", "http_proxy", "https_proxy", "ALL_PROXY", "all_proxy"):
        env.pop(key, None)
    return env


def wait_http(url, timeout=90, proc=None):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if proc is not None and proc.poll() is not None:
            raise RuntimeError(f"process exited early with code {proc.returncode}")
        try:
            if httpx.get(url, timeout=3).status_code < 500:
                return
        except httpx.HTTPError:
            pass
        time.sleep(0.5)
    raise TimeoutError(f"{url} did not come up")


def start_api(env=None):
    port = free_port()
    proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "api.server:app", "--host", "127.0.0.1", "--port", str(port)],
        cwd=ROOT, env=env or dict(os.environ),
    )
    try:
        wait_http(f"http://127.0.0.1:{port}/api/health", proc=proc)
    except Exception:
        proc.kill()
        raise
    return proc, f"http://127.0.0.1:{port}"


def stop(proc):
    proc.terminate()
    try:
        proc.wait(timeout=10)
    except subprocess.TimeoutExpired:
        proc.kill()


def sse_events(url, method="GET", timeout=900):
    """Read a Server-Sent Events stream until a done or error event; return all events."""
    events = []
    with httpx.stream(method, url, timeout=httpx.Timeout(timeout, connect=10)) as resp:
        assert resp.status_code == 200, f"{url} returned {resp.status_code}"
        for line in resp.iter_lines():
            if not line.startswith("data:"):
                continue
            event = json.loads(line[len("data:"):].strip())
            events.append(event)
            if event.get("type") in ("done", "error"):
                break
    return events
