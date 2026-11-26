"""B4 Agent run: the saved scripted run is a real, consistent run that recovers >= 50% of the gap.

Every candidate score is checked against a real cached fold of that exact sequence,
and every proposed mutation is traced back to a logged Gemma tool call.
"""
import json
import re

import jsonschema

from conftest import BACKUP, PROMPT_LOG, ROUND_ENTRY_KEYS, cached_fold, interface_schema, read_fasta

MAX_ROUNDS = 10
MIN_RECOVERY = 0.5
MUTATION = re.compile(r"^([A-Z])(\d+)([A-Z])$")


def load_backup():
    assert BACKUP.exists(), "data/backup_run.json missing"
    return json.loads(BACKUP.read_text())


def test_b4_round_entry_schema_is_real():
    schema = interface_schema("round_entry")
    assert ROUND_ENTRY_KEYS <= set(schema.get("required", [])), schema
    good = {"round": 1, "mutation": "L45D", "reason": "why", "mean_before": 60.0, "mean_after": 61.0, "kept": True}
    jsonschema.validate(good, schema)
    for bad in ({k: v for k, v in good.items() if k != "kept"}, {**good, "kept": "yes"},
                {**good, "round": "one"}, {**good, "mean_after": "high"}):
        try:
            jsonschema.validate(bad, schema)
        except jsonschema.ValidationError:
            continue
        raise AssertionError(f"schema accepted an invalid entry: {bad}")


def test_b4_run_is_consistent_and_recovers_half_the_gap():
    run = load_backup()
    schema = interface_schema("round_entry")
    records = read_fasta()
    healthy_mean = cached_fold(records["healthy"])["mean"]
    damaged = records["damaged"]
    damaged_mean = cached_fold(damaged)["mean"]

    assert run["model"].startswith("gemma4"), run["model"]
    assert run["start"]["sequence"] == damaged
    assert abs(run["start"]["mean"] - damaged_mean) < 1e-6

    rounds = run["rounds"]
    assert 1 <= len(rounds) <= MAX_ROUNDS
    best_seq, best_mean = damaged, damaged_mean
    reverted = 0
    for i, record in enumerate(rounds, start=1):
        entry = record["entry"]
        jsonschema.validate(entry, schema)
        assert entry["round"] == i
        assert abs(entry["mean_before"] - best_mean) < 1e-6, f"round {i} mean_before is not the current best"
        if entry["mutation"] == "":  # skipped round
            assert entry["kept"] is False and record["sequence"] is None
            assert abs(entry["mean_after"] - entry["mean_before"]) < 1e-9
            continue
        assert entry["reason"].strip(), f"round {i} has no reason"
        old, pos, new = MUTATION.match(entry["mutation"]).groups()
        pos = int(pos)
        assert best_seq[pos - 1] == old, f"round {i}: {entry['mutation']} does not match the current best"
        candidate = best_seq[:pos - 1] + new + best_seq[pos:]
        assert record["sequence"] == candidate
        fold = cached_fold(candidate)
        assert abs(fold["mean"] - entry["mean_after"]) < 1e-6, f"round {i} score is not the real cached fold"
        assert entry["kept"] == (entry["mean_after"] > entry["mean_before"])
        if entry["kept"]:
            best_seq, best_mean = candidate, entry["mean_after"]
        else:
            reverted += 1

    assert reverted >= 1, "no reverted round in the saved run"
    assert run["best_sequence"] == best_seq
    assert abs(run["best_mean"] - best_mean) < 1e-6
    recovery = (best_mean - damaged_mean) / (healthy_mean - damaged_mean)
    print(f"B4 start {damaged_mean:.2f} end {best_mean:.2f} healthy {healthy_mean:.2f} recovered {recovery:.1%}")
    assert recovery >= MIN_RECOVERY, f"recovered {recovery:.1%} < {MIN_RECOVERY:.0%}"


def test_b4_prompts_logged_and_never_contain_healthy():
    run = load_backup()
    healthy = read_fasta()["healthy"]
    assert PROMPT_LOG.exists(), "data/backup_run_prompts.jsonl missing"
    text = PROMPT_LOG.read_text()
    assert healthy not in text, "a logged prompt contains the healthy sequence"
    lines = [json.loads(line) for line in text.splitlines() if line.strip()]
    assert lines
    for line in lines:
        assert {"round", "request", "response"} <= set(line)
        assert 1 <= line["round"] <= len(run["rounds"])
    for record in run["rounds"]:
        entry = record["entry"]
        if entry["mutation"] == "":
            continue
        old, pos, new = MUTATION.match(entry["mutation"]).groups()
        found = any(
            call["name"] == "propose_mutation"
            and int(call["arguments"]["position"]) == int(pos)
            and str(call["arguments"]["new_letter"]).upper() == new
            for line in lines if line["round"] == entry["round"]
            for call in line["response"].get("tool_calls") or []
        )
        assert found, f"round {entry['round']} mutation {entry['mutation']} has no logged Gemma tool call"
