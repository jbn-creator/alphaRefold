"""B9 Docs: INTERFACE.md and fake-data examples exist, README and issues.md are current,
fold scores are committed, and wording says confidence, never accuracy."""
import json
import re

import jsonschema

from conftest import FRONTEND, INTERFACE, ROOT, cache_path, git, interface_schema, read_fasta

DOCS = ["README.md", "idea.md", "DEMO.md", "INTERFACE.md", "issues.md"]
BANNED = [re.compile(r"accuracy", re.I), re.compile(r"AlphaFold['’]s software", re.I)]


def test_b9_interface_and_examples():
    assert INTERFACE.exists()
    entry = json.loads((ROOT / "data" / "examples" / "round_entry.json").read_text())
    jsonschema.validate(entry, interface_schema("round_entry"))
    fold = json.loads((ROOT / "data" / "examples" / "fold_result.json").read_text())
    assert isinstance(fold["pdb"], str) and fold["pdb"]
    assert fold["plddt"] and abs(fold["mean"] - sum(fold["plddt"]) / len(fold["plddt"])) < 1e-6
    text = INTERFACE.read_text()
    for name in ("fold(", "find_weak_regions(", "apply_mutation(", "commit_or_revert("):
        assert name in text, f"INTERFACE.md does not describe {name}"


def test_b9_readme_is_current():
    readme = (ROOT / "README.md").read_text()
    for stale in ("Known blocker", "not folding new sequences", "app.py is empty", "streamlit run"):
        assert stale.lower() not in readme.lower(), f"README still says {stale!r}"
    assert "ESMFold" in readme
    assert "confidence" in readme.lower()


def test_b9_issues_match_nextjs_plan():
    issues = (ROOT / "issues.md").read_text()
    assert "Next.js" in issues
    assert "streamlit" not in issues.lower()


def test_b9_fold_scores_committed():
    records = read_fasta()
    for name in ("healthy", "damaged"):
        rel = cache_path(records[name]).relative_to(ROOT).as_posix()
        assert git("ls-files", "--error-unmatch", rel).returncode == 0, f"{rel} ({name}) is not committed"
        assert git("diff", "--quiet", "HEAD", "--", rel).returncode == 0, f"{rel} has uncommitted changes"


def test_b9_wording():
    files = [ROOT / d for d in DOCS]
    files += [p for p in (FRONTEND / "src").rglob("*") if p.suffix in (".ts", ".tsx", ".js", ".jsx")]
    problems = []
    for path in files:
        for n, line in enumerate(path.read_text().splitlines(), start=1):
            for pattern in BANNED:
                if pattern.search(line):
                    problems.append(f"{path.relative_to(ROOT)}:{n}: {line.strip()}")
    assert not problems, "\n".join(problems)
    page = (FRONTEND / "src" / "app" / "page.tsx").read_text()
    assert "confidence" in page.lower(), "the page never explains the score as confidence"
