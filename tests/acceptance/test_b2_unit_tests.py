"""B2 Existing unit tests: the 9 original tests pass and the file is unmodified."""
import subprocess
import sys

from conftest import ROOT, git

BASE_COMMIT = "1052c75"


def test_b2_test_file_unmodified():
    result = git("diff", "--quiet", BASE_COMMIT, "--", "tests/test_tools.py")
    assert result.returncode == 0, "tests/test_tools.py differs from the original"


def test_b2_nine_tests_pass():
    run = subprocess.run([sys.executable, "tests/test_tools.py"], cwd=ROOT, capture_output=True, text=True)
    print(run.stdout, run.stderr)
    assert run.returncode == 0
    assert "9 tests passed" in run.stdout
