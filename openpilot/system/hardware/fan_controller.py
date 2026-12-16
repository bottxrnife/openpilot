#!/usr/bin/env python3
import numpy as np

from openpilot.common.pid import PIDController
from openpilot.common.hardware import HARDWARE


class FanController:
  def __init__(self, rate: int) -> None:
    # The warmer tizi curve depends on the higher LMH threshold in AGNOS 18.1.
    # Original tici devices stay on AGNOS 12.x with the 75 °C setpoint.
    self.offset = 0 if HARDWARE.get_device_type() in ("mici", "tici") else 5
    self.last_ignition = False
    self.controller = PIDController(k_p=0, k_i=4e-3, rate=rate)

  def update(self, cur_temp: float, ignition: bool) -> int:
    self.controller.pos_limit = 100 if ignition else 30
    self.controller.neg_limit = 30 if ignition else 0

    if ignition != self.last_ignition:
      self.controller.reset()
    self.last_ignition = ignition

    return int(self.controller.update(
                 error=(cur_temp - (75 + self.offset)),  # temperature setpoint in C
                 feedforward=np.interp(cur_temp, [60.0 + self.offset, 100.0 + self.offset], [0, 100])
              ))
