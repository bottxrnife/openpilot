# Pre-AP Model S integration for openpilot 1.0

## Source and scope

| Component | Pinned source |
| --- | --- |
| NAP host | [NotAutopilot naponsp-dev at 1fab2c5](https://github.com/NotAutopilot/openpilot/tree/1fab2c559b905f38ef8405c583b3a8171200a2e5) |
| Upstream release | [commaai 1.0 at 5df3948](https://github.com/commaai/openpilot/commit/5df3948e31e94c423a7402d06a19d7c3cf64383d) |
| Vehicle interface | [NAP opendbc at 9908716](https://github.com/NotAutopilot/opendbc/tree/990871660fedbb6c4ee36ce42b192051d2284c76) |
| Panda interface | [NAP panda at 5d86342](https://github.com/NotAutopilot/panda/tree/5d86342e8a504974cb19c1861b1c8a42af3b822f) |

The host port uses the upstream changes from [bcb9f1f to 5df3948](https://github.com/commaai/openpilot/compare/bcb9f1f...5df3948).
The baseline is the closest matching upstream source snapshot in the NAP tree. The fork keeps NAP's pinned submodules,
sunnypilot integrations, dependency lock, CI configuration, and model store. The openpilot header reports 1.0.
The separate sunnypilot interface version remains 2026.003.000. The OS target is AGNOS 20.8.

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

## Reproduce on an Apple silicon Mac

Use a clean developer checkout with Git, Python 3, uv, and the Xcode command-line tools. The checkout uses
the repository's LFS client. The large optional Chestnut artifact is unnecessary for this test.

```sh
GIT_LFS_SKIP_SMUDGE=1 git clone --depth=1 --branch nap-openpilot-1.0 https://github.com/bottxrnife/openpilot.git nap-1.0
cd nap-1.0
GIT_LFS_SKIP_SMUDGE=1 git submodule update --init --recursive --depth=1 --jobs=4
python3 lfs.py pull --exclude='openpilot/selfdrive/modeld/models/big_driving_tinygrad.pkl'
uv sync --frozen --extra tools --extra testing
uv pip install --python .venv/bin/python pytest hypothesis parameterized
source .venv/bin/activate
scons -j6 --minimal
python -m openpilot.tools.nap_model_smoke
```

The smoke test checks the two ONNX digests and sends synthetic frames at 1344×760 and 1928×1208 through the compiled
model, the output parser, the model message builder, and a synthetic pre-AP planner. It checks state-buffer swaps and
finite, changing predictions. It does not launch the manager or connect to vehicle hardware.

## Limits of validation

A desktop test cannot establish roadworthiness, control timing, or hardware compatibility. In particular, the
[pre-AP braking limits](https://notautopilot.com/wiki/getting-started/safety-and-limitations) still apply. The project
describes [research use in controlled environments](https://notautopilot.com/safety). The upstream release notes
describe features on supported vehicles and do not validate them on a pre-AP Tesla.
