"""B1 Damage: damaged sequence is valid and scores at least 15 points below healthy (real cached folds)."""
from conftest import VALID, cached_fold, read_fasta

MIN_GAP = 15.0


def test_b1_sequences_are_valid_and_different():
    records = read_fasta()
    healthy, damaged = records["healthy"], records["damaged"]
    assert len(healthy) == len(damaged)
    assert set(healthy) <= VALID and set(damaged) <= VALID
    assert healthy != damaged


def test_b1_gap_is_at_least_15():
    records = read_fasta()
    healthy = cached_fold(records["healthy"])["mean"]
    damaged = cached_fold(records["damaged"])["mean"]
    gap = healthy - damaged
    print(f"B1 healthy {healthy:.2f} damaged {damaged:.2f} gap {gap:.2f}")
    assert gap >= MIN_GAP, f"gap {gap:.2f} < {MIN_GAP}"
