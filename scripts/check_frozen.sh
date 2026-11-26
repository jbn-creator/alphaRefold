#!/usr/bin/env bash
# Fail if the frozen acceptance tests differ from the acceptance-frozen tag.
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"
git rev-parse -q --verify acceptance-frozen >/dev/null || { echo "tag acceptance-frozen missing"; exit 1; }
if ! git diff --quiet acceptance-frozen -- tests/acceptance; then
  echo "FROZEN TESTS CHANGED:"; git diff --stat acceptance-frozen -- tests/acceptance; exit 1
fi
if ! git diff --cached --quiet acceptance-frozen -- tests/acceptance; then
  echo "FROZEN TESTS CHANGED (staged):"; git diff --cached --stat acceptance-frozen -- tests/acceptance; exit 1
fi
extra=$(git ls-files --others --exclude-standard tests/acceptance)
if [ -n "$extra" ]; then echo "UNTRACKED FILES IN tests/acceptance:"; echo "$extra"; exit 1; fi
echo "acceptance tests frozen: OK"
