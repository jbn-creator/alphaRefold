"""B5 Backup replay: data/backup_run.json validates against INTERFACE.md and replays with no network."""
import json
import subprocess
import sys

import jsonschema

from conftest import BACKUP, ROOT, blocked_env, interface_schema


def test_b5_backup_validates():
    run = json.loads(BACKUP.read_text())
    jsonschema.validate(run, interface_schema("backup_run"))
    entry_schema = interface_schema("round_entry")
    for record in run["rounds"]:
        jsonschema.validate(record["entry"], entry_schema)


def test_b5_network_block_really_blocks(block_dir):
    probe = "import socket; socket.create_connection(('1.1.1.1', 443), timeout=5)"
    run = subprocess.run([sys.executable, "-c", probe], env=blocked_env(block_dir), capture_output=True, text=True)
    assert run.returncode != 0 and "network blocked" in run.stderr


def test_b5_replay_offline(block_dir):
    run = json.loads(BACKUP.read_text())
    out = subprocess.run([sys.executable, "agent.py", "--replay", str(BACKUP)], cwd=ROOT,
                         env=blocked_env(block_dir), capture_output=True, text=True, timeout=120)
    assert out.returncode == 0, out.stderr
    lines = [json.loads(line) for line in out.stdout.splitlines() if line.strip()]
    assert lines == [record["entry"] for record in run["rounds"]]
