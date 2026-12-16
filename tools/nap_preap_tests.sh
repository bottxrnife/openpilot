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

bash setup_c3_preap.sh --check
if [ -f c3_release.json ]; then
  python tools/release/check_tici_source.py
fi
python -m pytest -q --tb=short -o addopts='' c3_third_party/test_check.py c3_third_party/test_startup.py
python panda/tests/dos/verify_build.py
openpilot/selfdrive/pandad/tests/test_pandad_canprotocol
python -m pytest -q --tb=short -o addopts='' panda/tests/usbprotocol panda/tests/test_build.py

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
  openpilot/selfdrive/pandad/tests/test_panda_health_pin.py \
  openpilot/selfdrive/monitoring/test_monitoring.py \
  openpilot/sunnypilot/models/tests/test_default_model.py \
  openpilot/sunnypilot/modeld_v2/tests/test_parse_model_outputs.py

# Exercise UI and startup in a separate process with device discovery disabled.
export SCALE=1 FAKEUPLOAD=1 PREPAREONLY=1 NOBOARD=1 TMPDIR="$tmp"
python -c '
import sys
from openpilot.common.prefix import OpenpilotPrefix
import pytest
with OpenpilotPrefix():
  sys.exit(pytest.main(sys.argv[1:]))
' -q --tb=short \
  openpilot/selfdrive/ui/tests/test_nap_follow_distance.py \
  openpilot/selfdrive/ui/tests/test_tesla_hands_on_settings.py \
  openpilot/sunnypilot/selfdrive/car/tesla/preap/tools/tests/test_pedal_wizard_ui.py \
  openpilot/sunnypilot/selfdrive/car/tests/test_tesla_settings_pedal_bus.py \
  openpilot/system/manager/test/test_manager.py \
  openpilot/system/hardware/tests/test_fan_controller.py \
  openpilot/system/hardware/tests/test_power_monitoring.py
