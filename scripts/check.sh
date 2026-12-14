#!/usr/bin/env bash
# Fast local verification, the same gates CI runs: lint, then the test suite. About 2 seconds.
#   scripts/check.sh            # everything
#   scripts/check.sh -k settle  # extra arguments go to pytest
set -euo pipefail
cd "$(dirname "$0")/.."
python -m ruff check .
python -m pytest tests "$@"
