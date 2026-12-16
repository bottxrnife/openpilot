"""Original comma three cooling on AGNOS 12.6 and 12.8."""
from unittest.mock import patch

import pytest

from openpilot.common.hardware import HARDWARE
from openpilot.system.hardware.fan_controller import FanController


@pytest.mark.parametrize(("device", "setpoint"), [("tici", 75), ("tizi", 80), ("mici", 75)])
def test_fan_setpoint(monkeypatch, device, setpoint):
  monkeypatch.setattr(HARDWARE, "get_device_type", lambda: device)
  fan = FanController(rate=2)
  with patch.object(fan.controller, "update", wraps=fan.controller.update) as update:
    fan.update(setpoint, ignition=True)
    update.assert_called_once_with(error=0, feedforward=37.5)


def test_tici_cooling_across_ignition(monkeypatch):
  monkeypatch.setattr(HARDWARE, "get_device_type", lambda: "tici")
  fan = FanController(rate=2)
  assert fan.update(70, ignition=False) == 25
  assert fan.update(60, ignition=True) == 30
  assert 75 <= fan.update(90, ignition=True) <= 100
  assert fan.update(100, ignition=False) == 30
  assert fan.update(60, ignition=False) == 0
