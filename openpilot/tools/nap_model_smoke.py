"""Offline openpilot 1.0 inference through NAP's model parser and pre-AP planner.

Run with python -m openpilot.tools.nap_model_smoke after a desktop build.
Only synthetic camera frames and in-memory messages are used.
"""
import hashlib
import os
from pathlib import Path
import sys

import numpy as np


def verify_sources():
  models = Path(__file__).resolve().parents[1] / 'selfdrive/modeld/models'
  expected = {
    'driving_supercombo.onnx': '586696c9557db8523c1bf47d21e6dcb6bfd7a6076eab39e550dbaa21cf80840c',
    'dmonitoring_model.onnx': '107163fb8f7846310db4e4b1a2354dd9cd19ef707647463225c8049c3b5c2af0',
  }
  for name, sha in expected.items():
    with (models / name).open('rb') as model:
      if hashlib.file_digest(model, 'sha256').hexdigest() != sha:
        raise ValueError(f'Unexpected {name}. Check the LFS download and rebuild before testing.')


def check_model(width: int, height: int):
  from openpilot.cereal import log, messaging
  from openpilot.selfdrive.controls.lib.longitudinal_planner import LongitudinalPlanner
  from openpilot.selfdrive.controls.tests.test_longitudinal_planner_preap import make_preap_params, make_planner_inputs
  from openpilot.selfdrive.modeld.constants import ModelConstants
  from openpilot.selfdrive.modeld.fill_model_msg import PublishState, fill_model_msg
  from openpilot.selfdrive.modeld.modeld import ModelState, get_action_from_model

  model = ModelState(width, height, chestnut=False)
  model.warmup()
  assert len(model.state_pairs) == 3
  transforms = {key: np.eye(3, dtype=np.float32) for key in model.vision_input_names}
  frames = {key: np.zeros(model.frame_copy_size, np.uint8) for key in model.vision_input_names}
  inputs = {
    'desire_pulse': np.zeros(ModelConstants.DESIRE_LEN, np.float32),
    'traffic_convention': np.array([1., 0.], np.float32),
    'action_t': np.array([0.3, 0.3], np.float32),
  }
  prev_action = log.ModelDataV2.Action()
  state = PublishState()
  planner = LongitudinalPlanner(*make_preap_params(), init_v=15.)
  assert planner._is_preap
  messages = make_planner_inputs(v_ego=15., v_cruise=20., pitch=0., throttle_probability=1.)
  previous = None
  for index in range(1, 9):
    for frame in frames.values():
      frame.fill(16 + 23 * index)
    old = {key: model.input_queues[key] for key in model.state_pairs}
    result = model.run(frames, transforms, inputs)
    for key, next_key in model.state_pairs.items():
      assert model.outputs[next_key] is old[key] and model.input_queues[key] is not old[key]
    for key in ('raw_pred', 'plan', 'lane_lines', 'lead', 'desire_state'):
      assert np.isfinite(result[key]).all(), f'Nonfinite {key} on frame {index}'
    assert result['plan'].shape == (1, ModelConstants.IDX_N, ModelConstants.PLAN_WIDTH)
    assert previous is None or not np.array_equal(previous, result['raw_pred']), 'Stale prediction buffers'
    previous = result['raw_pred'].copy()
    prev_action = get_action_from_model(result, prev_action, 0.3, 0.3, messages['carState'].vEgo)
    msg = messaging.new_message('modelV2')
    fill_model_msg(msg, result, prev_action, state, index, index, index, 0., 50_000_000 * index, 0., True)
    messages['modelV2'] = msg.modelV2
    planner.update(messages)
    assert np.isfinite([prev_action.desiredCurvature, prev_action.desiredAcceleration, planner.output_a_target]).all()
  print(f'{width}x{height}: {model.model_device}, 8 changing predictions and finite pre-AP plans')


def main():
  if Path('/AGNOS').exists() or not __debug__:
    raise SystemExit('Run on a desktop with Python assertions enabled.')
  if sys.platform == 'darwin':
    os.environ.setdefault('DEV', 'METAL')
    os.environ.setdefault('HCQ_RUNTIME_DEV', 'CPU:CLANG')
    os.environ.setdefault('JIT', '2')
  os.environ['SEND_RAW_PRED'] = '1'
  verify_sources()
  from openpilot.common.prefix import OpenpilotPrefix
  with OpenpilotPrefix():
    for width, height in [(1344, 760), (1928, 1208)]:
      check_model(width, height)


if __name__ == '__main__':
  main()
