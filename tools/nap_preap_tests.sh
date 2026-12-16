#!/usr/bin/env bash
# Run after a desktop build. Use per-run paths for parameters and logs.
set -euo pipefail
cd "$(dirname "$0")/.."
if [ -e /AGNOS ]; then
  echo 'Run the regression suite on a development computer.' >&2
  exit 1
fi

tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
export HOME="$tmp" PARAMS_ROOT="$tmp/params"
export HYPOTHESIS_STORAGE_DIRECTORY="$tmp/hypothesis"
export PYTHONPATH="$PWD:$PWD/msgq_repo:$PWD/opendbc_repo:$PWD/tinygrad_repo:$PWD/rednose_repo:$PWD/teleoprtc_repo"
unset LOG_ROOT COMMA_CACHE
mkdir -p "$PARAMS_ROOT"
ulimit -c 0

# Include the legacy cases that the submodule's own pytest config deselects.
python -m pytest -q --tb=short -o addopts='' \
  opendbc_repo/opendbc/car/tesla/preap/tests \
  opendbc_repo/opendbc/safety/tests/test_tesla_preap*.py

tests=()
while IFS= read -r -d '' file; do tests+=("$file"); done < <(git ls-files -z 'openpilot/*/test*preap*.py')
if [ "${#tests[@]}" = 0 ]; then
  echo 'No tracked pre-AP regression tests found.' >&2
  exit 1
fi
python -c '
import sys
from openpilot.common.prefix import OpenpilotPrefix
import pytest
with OpenpilotPrefix():
  sys.exit(pytest.main(sys.argv[1:]))
' -q --tb=short "${tests[@]}" \
  openpilot/selfdrive/controls/lib/tests/test_desire_helper.py \
  openpilot/selfdrive/controls/tests/test_radard.py \
  openpilot/selfdrive/monitoring/test_monitoring.py \
  openpilot/sunnypilot/models/tests/test_default_model.py \
  openpilot/sunnypilot/modeld_v2/tests/test_parse_model_outputs.py
