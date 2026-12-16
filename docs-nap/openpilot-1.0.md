# Pre-AP Model S and openpilot 1.0 on the original comma three

**Bench research only.** This port targets the 2012–2014 pre-AP Model S and the original comma three.
The host and firmware build on a development Mac. No physical device or vehicle has been tested.
The normal launcher can update internal Panda firmware. Keep it off a vehicle. The desktop commands below use no attached hardware.

Use the `nap-openpilot-1.0-tici` branch. The generic `nap-openpilot-1.0` branch lacks C3 hardware support.
[Comma lists 0.10.0 as the original three's last supported release](https://github.com/commaai/hardware/blob/master/comma_three/README.md).

## Source and scope

| Component | Pinned source |
| --- | --- |
| NAP host | [NotAutopilot naponsp-dev at 1fab2c5](https://github.com/NotAutopilot/openpilot/tree/1fab2c559b905f38ef8405c583b3a8171200a2e5) |
| Upstream release | [commaai 1.0 at 5df3948](https://github.com/commaai/openpilot/commit/5df3948e31e94c423a7402d06a19d7c3cf64383d) |
| Vehicle interface | [NAP opendbc at 9908716](https://github.com/NotAutopilot/opendbc/tree/990871660fedbb6c4ee36ce42b192051d2284c76) |
| C3 hardware reference | [MagZu naponsp-C3-alpha at d568246](https://github.com/MagZu/openpilot/tree/d568246fb3990c7bd7a2dcd5950453c003c04206) |
| Panda interface | [Original three build at b06046c](https://github.com/bottxrnife/panda/tree/b06046ce729dfc839d0070fd14a37cee3abfd792) based on [NAP 5d86342](https://github.com/NotAutopilot/panda/tree/5d86342e8a504974cb19c1861b1c8a42af3b822f) |

The host port uses the upstream changes from [bcb9f1f to 5df3948](https://github.com/commaai/openpilot/compare/bcb9f1f...5df3948).
The source is the December 15 release commit on comma's master branch. Its driving-model pointer differs from
the earlier [v1.0 tag](https://github.com/commaai/openpilot/tree/v1.0). The model digest in this fork matches the December 15 source.
The baseline is the closest matching upstream source snapshot in the NAP tree. The fork keeps the NAP vehicle interface,
sunnypilot integrations, dependency lock, CI configuration, and model store. The openpilot header reports 1.0.
The separate sunnypilot interface version remains 2026.003.000. The original three keeps its existing AGNOS 12.6 or 12.8 system.

- **Inference.** Scarab is the bundled small model. The upstream ONNX differs from Crumbly Cheddar only by an empty
  protobuf description. The same weights retain their previous sunnypilot catalog reference. The runtime now swaps
  separate recurrent input and output buffers after each successful inference. An existing custom model selection can
  still choose a different runtime. The desktop test exercises the bundled model only.
- **Planning.** The updated cruise calculation uses filtered speed and retains NAP's previous target before the
  sunnypilot update. The planner includes both leads when reporting lead presence and preserves the driver monitoring
  deceleration request. Pre-AP control still depends on installed equipment.
- **Events.** NAP already uses ordinals 106 through 113 for pedal and cruise events. The sleep warning uses 114 here.
  Decode logs with the schema from this fork. Stock 1.0 assigns 106 to the sleep warning.
- **Hardware.** NAP's vehicle and panda interfaces are coupled. Keep the submodule revisions together. The desktop
  tests do not exercise device boot, OS updates, a vehicle bus, steering, pedal hardware, or braking.

## How the original three differs

- The launcher checks for the original `comma tici` device and an existing legacy OS. The controller keeps the
  upstream channel check. The updater refuses background OS changes. The OS manifests are from
  [release-tici](https://github.com/commaai/openpilot/tree/release-tici/system/hardware/tici).
- The camera driver restores AR0231 sensors and the matching image-processing data. OX03C10 uses the 1.0 timing.
  Automatic exposure samples each NV12 row using its actual stride. For a 1928-pixel image, that is 2048 bytes per row.
  The microphone, IR illumination, speakers and camera synchronization still need physical checks.
- The display code renders the 1.0 interface into a CPU buffer. The older AGNOS Wayland client presents that
  buffer and handles touch. The new renderer and the legacy window library must coexist. A mock test covers the
  interface between them. Weston, the display orientation and touch latency remain unverified.
- The pinned [Panda build](https://github.com/bottxrnife/panda/blob/b06046ce729dfc839d0070fd14a37cee3abfd792/DOS.md)
  uses USB and the DOS STM32F413 board. Both F4 and H7 use the same NAP safety registry. The original F4 has
  one ADC and lacks H7 ECC monitoring. An H7 firmware image cannot pass the C3 signature check. Automatic USB
  DFU recovery is disabled on the C3 to avoid selecting an unidentified board. The ordinary firmware update path
  remains active for an identified internal DOS board.

- Original three devices use the legacy 75 °C cooling setpoint and 60–100 °C fan ramp with the 1.0
  controller and fan limits. Alert gain uses the original three's ambient sound calibration.
- AGNOS 12.x hosts ModemManager. When the later shared-memory modem state is missing, this build
  queries that service without changing its configuration. Responses are cached for one second, and
  callers wait up to 250 ms. The modem may still be unavailable at registration time.
- The DOS board reports zero current in `peripheralState`. The power monitor uses the separate
  INA231 sensor. Actual battery measurements and shutdown behavior require a physical device.

## Reproduce the desktop checks

These commands require Git, Python 3.12, uv, Xcode command-line tools, an Apple silicon Mac and a clean checkout.
The two model files and native dependencies must be available from the project's external stores. The optional
Chestnut file can stay as an LFS pointer. The full tinygrad test fixtures can take several gigabytes.

```sh
export GIT_LFS_SKIP_SMUDGE=1
git clone --depth=1 --branch nap-openpilot-1.0-tici https://github.com/bottxrnife/openpilot.git nap-1.0-c3
cd nap-1.0-c3
git submodule update --init --recursive --depth=1 --jobs=4
unset GIT_LFS_SKIP_SMUDGE
uv sync --frozen --extra tools
uv pip install --python .venv/bin/python pytest==9.2.0 hypothesis==6.176.0 parameterized==0.9.0
source .venv/bin/activate
python lfs.py pull --exclude='openpilot/selfdrive/modeld/models/big_driving_tinygrad.pkl'
bash setup_c3_preap.sh --check
scons -j6 --minimal
scons -j4 openpilot/selfdrive/pandad/tests/test_pandad_canprotocol
bash tools/nap_preap_tests.sh
python -m openpilot.tools.nap_model_smoke
```

The `--check` option is read-only. It checks the dependency lists against the lockfile and distinguishes
downloaded ONNX data from pointers. Running setup with no arguments is device-specific and changes the
software environment. It requires the legacy AGNOS CPython 3.12 environment and downloads pinned dependencies.

## Original comma three source package

The development branch uses Git submodules and LFS. The `1-tici` bench branch exports the same source as a
single shallow clone, which avoids fetching the history of seven dependencies during setup. It bundles the
standard model and driver monitoring model. It omits the optional Chestnut payload, large AMD test fixtures,
repository-specific checkout metadata and GitHub Actions workflows. It has no prebuilt marker.

To produce a local test checkout, start in the development checkout above with the LFS cache populated.
The destination must be new. These commands neither publish a branch nor start a device.

```sh
python tools/release/build_tici_source.py ../nap-c3-package
git clone --branch 1-tici --depth=1 --recurse-submodules "file://$(cd ../nap-c3-package && pwd)" ../nap-c3-test
python tools/release/check_tici_source.py ../nap-c3-test --source "$(git rev-parse HEAD)"
```

The release audit checks the branch, file modes, pinned dependency trees and all 281 asset digests.
The package still requires internet access on first boot for 17 hash-pinned ARM64 wheels
(about 65 MiB to download, 220 MiB unpacked). It keeps the
[AGNOS USB Python binding](https://github.com/commaai/agnos-builder/blob/1a63095a4932/userspace/uv/pyproject.toml)
and its Wayland client. The additional packages and temporary build files stay on the writable
[data partition](https://github.com/commaai/agnos-builder/blob/1a63095a4932/userspace/files/fstab).
After two seconds of setup, the launcher requests a progress screen through the existing AGNOS
graphics library. If installation or validation fails, tapping the error screen runs setup again.
Setup must succeed before the launcher continues to the local native, firmware and model build. A successful installer download alone
does not demonstrate a working build. The installer can replace an existing checkout before the first build.

## Offline validation on December 16, 2026

A fresh shallow clone of the package passed the release audit. A clean Apple silicon build used the
verified model files and cached dependencies. The tests do not require production signing keys.

| Check | Result |
| --- | --- |
| Desktop SCons minimal build | Passed |
| C3 bootstrap and manifest tests | 33 passed |
| Panda USB and build tests | 15 passed |
| NAP vehicle and safety tests | 465 passed, 44 skipped |
| Host, radar, monitoring, pre-AP integration and C3 tests | 427 passed |
| Tesla settings, pedal wizard, manager preparation and power monitoring and cooling | 60 passed |
| Native CAN protocol test | Passed with DOS and H7 frames, including one-byte fragments |
| Firmware | F4 and H7 debug images passed size, address, checksum and test-key signature checks |
| ARM64 Linux cross-compilation | Linked camerad, pandad and the CAN protocol test. The Ubuntu 24.04 ARM64 loader resolved dependencies for all three. Only the synthetic CAN test was executed. |
| Padded NV12 exposure | The regression failed before the fix and passed under ARM64 emulation and desktop sanitizers. The explicit SCons target is `openpilot/system/camerad/test/test_exposure`. |
| Sensor simulation | Geometry, exposure and gain checks passed under AddressSanitizer and UndefinedBehaviorSanitizer |
| Apple Metal inference | 16 driving and six driver-monitoring predictions across 1928×1208 and 1344×760 frames |

In an isolated ARM64 QEMU guest, the AGNOS 5.5.0.2 Wayland bindings and the 1.0 software renderer
loaded together. The guest passed the bootstrap module checks and a dry run of the SCons build graph.
Tests exercised a 2160×1080 frame upload, spinner, home screen, sidebar, two-slot input
and a simulated settings tap. Padded synthetic camera frames exercised the road, wide and mirrored cabin views.
The last GPU upload, hardware and UI state were substituted. The font loader
reported partial glyph coverage. The original Qualcomm compiler produced two small test kernels for the
Adreno 630. There was no GPU execution. These are additional experiments outside the desktop script.

The launcher also ran in an isolated ARM64 guest with simulated device files and hardware calls.
Withholding the wheel files caused the setup panel to report a package failure. Restoring the files
and simulating a tap retried the installation. The real build script then opened the spinner and
reached a substitute for the manager after an SCons dry run. No driving services started. Separate
ARM64 checks linked the logger, encoder and bootlog binaries and loaded the messaging, vision,
state estimation and longitudinal solver modules.

The checks ran 1,000 Python tests successfully. The 44 skips include hardware-specific inherited test cases
and a missing recorded route. The model test checks both ONNX digests, state-buffer swaps, predictions,
driver-state messages and finite results from the synthetic pre-AP planner. Synthetic frames do not measure
real driving quality or detection accuracy.

## Validation still required

An isolated, unconnected device bench is needed to confirm boot, USB enumeration, firmware compatibility,
safety faults and relay behavior, camera timing, audio alerts, display and touch, driver monitoring,
thermal stability and the 100 Hz control loop. A successful desktop build establishes none of these.

The [pre-AP braking limits](https://notautopilot.com/wiki/getting-started/safety-and-limitations) apply.
A stock 2012 Model S has no NAP-controlled friction brakes. The optional pedal does not add them.
In some pedal configurations, braking can leave lateral assistance active. The project describes
[research use in controlled environments](https://notautopilot.com/safety).
