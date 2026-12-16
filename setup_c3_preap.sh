#!/usr/bin/env bash
# Adapted from MagZu/openpilot naponsp-C3-alpha at d568246.
# Use --check on a desktop with Python 3.11+ to verify the source checkout offline.
# With no arguments, prepare a source build on an original comma three only.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")"

if [[ $# == 1 && $1 == --check ]]; then
  # macOS can put a Python without tomllib ahead of the project interpreter.
  for py in .venv/bin/python python3.12 python3.11 python3; do
    if command -v "$py" >/dev/null && "$py" -B -c 'import tomllib' 2>/dev/null; then
      exec "$py" -B c3_third_party/check.py
    fi
  done
  echo "Offline C3 checks require Python 3.11 or newer." >&2
  exit 1
fi
if [[ $# != 0 ]]; then
  echo "Usage: bash setup_c3_preap.sh [--check]" >&2
  exit 2
fi

model_file=/sys/firmware/devicetree/base/model
if [[ ! -f /AGNOS || ! -r /VERSION || ! -r "$model_file" || $(uname -m) != aarch64 ]]; then
  echo "This setup requires an original comma three. Use --check for offline desktop checks." >&2
  exit 1
fi
case "$(tr -d '\000' < "$model_file")" in
  "comma tici") ;;
  *) echo "Unsupported device. Expected an original comma three (tici)." >&2; exit 1 ;;
esac
case "$(< /VERSION)" in
  12.6|12.8) ;;
  *) echo "Expected an existing AGNOS 12.6 or 12.8 installation. No OS changes were made." >&2; exit 1 ;;
esac
py=/usr/local/venv/bin/python
"$py" -B -c 'import sys
if not (3, 12, 3) <= sys.version_info < (3, 13):
  sys.exit("NAP requires the AGNOS CPython 3.12 venv, version 3.12.3 or later in that series.")'

deps=/data/c3_deps/nap-1.0
runtime=c3_third_party/requirements-c3.txt
build=c3_build_deps/requirements-build.txt
models=openpilot/selfdrive/modeld/models
if [[ -f c3_release.json ]]; then
  # Installers supply a complete source tree. Never ask Git or LFS to fetch
  # developer fixtures here. Check the bundled models even on a cached boot.
  "$py" -B c3_third_party/check.py --require-models
  stamp="$deps/nap-c3-release"
  revision=$(sha256sum c3_release.json | cut -d ' ' -f1)
else
  stamp=$(git rev-parse --git-path nap-c3-setup)
  revision=$(git rev-parse HEAD)
fi
wheels=$(sha256sum "$runtime" "$build" setup_c3_preap.sh | sha256sum | cut -d ' ' -f1)
key="$revision $wheels $(< /VERSION)"
if [[ -f "$stamp" && $(< "$stamp") == "$key" &&
      "$deps/runtime" -ef "$deps/$wheels/runtime" && "$deps/build" -ef "$deps/$wheels/build" &&
      -x "$deps/runtime/bin/scons" && -x "$deps/build/bin/cython" &&
      -f panda/SConscript && -f msgq_repo/SConscript && -f opendbc_repo/opendbc/__init__.py &&
      -f rednose_repo/pyproject.toml && -f teleoprtc_repo/pyproject.toml && -f tinygrad_repo/pyproject.toml &&
      $(stat -c %s "$models/driving_supercombo.onnx" 2>/dev/null) == 69699274 &&
      $(stat -c %s "$models/dmonitoring_model.onnx" 2>/dev/null) == 7844470 ]]; then
  exit 0
fi

# /tmp on AGNOS is too small for unpacking native wheels. Keep the venv untouched.
export TMPDIR=/data/tmp
mkdir -p "$TMPDIR" "$deps"
if [[ ! -f c3_release.json ]]; then
  git submodule sync --recursive
  if ! git submodule update --init --recursive --depth 1; then
    git submodule update --init --recursive
  fi

  # The standard model and driver monitoring model are required. Chestnut is optional.
  "$py" -B lfs.py pull --exclude="$models/big_driving_tinygrad.pkl"
  "$py" -B c3_third_party/check.py --require-models
fi

# Install into a new directory to avoid mixing partially installed or obsolete wheels.
if [[ ! -d "$deps/$wheels" ]]; then
  stage=$(mktemp -d "$deps/.install.XXXXXXXX")
  trap 'rm -rf -- "$stage"' EXIT
  for target in runtime build; do
    "$py" -m pip install --no-deps --only-binary=:all: --require-hashes \
      --target "$stage/$target" -r "${!target}" || exit 75
  done
  # The AGNOS pyray 5 client speaks Weston. The 1.0 renderer lives in its
  # independent raylib_nb package. Keep the newer CFFI bindings build-only.
  mv "$stage/runtime/pyray" "$stage/runtime/raylib" "$stage/build/"
  mv -T "$stage" "$deps/$wheels"
  trap - EXIT
fi
for target in runtime build; do
  ln -sfnT "$wheels/$target" "$deps/$target"
done

# Check that the executable paths used by SCons exist before caching setup success.
for tool in runtime/bin/scons runtime/capnproto/install/bin/capnp runtime/gcc_arm_none_eabi/toolchain/bin/arm-none-eabi-gcc build/bin/cython; do
  [[ -x "$deps/$tool" ]] || { echo "Missing C3 build tool: $tool" >&2; exit 1; }
done
PYTHONPATH="$deps/runtime" RAYLIB_BACKEND=headless "$py" -B -c 'import capnp, libdatachannel, raylib_nb, pyray, usb1
if usb1.__version__ != "3.1.0":
  raise SystemExit("C3 requires the AGNOS libusb1 3.1.0 Python binding")
if not raylib_nb.cpu.software or not hasattr(pyray, "poll_input_events"):
  raise SystemExit("C3 graphics backends unavailable")'
printf '%s\n' "$key" > "$stamp"
echo "C3 dependencies and model files are ready for a source build."
