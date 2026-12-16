"""Exercise alert gain without opening an audio device or reading vehicle settings."""
import runpy

import pytest

from openpilot.common.hardware import HARDWARE
from openpilot.selfdrive.ui import soundd


@pytest.mark.parametrize(("device", "ambient_db", "base"), [("tici", 30, 10), ("tizi", 30, 10), ("mici", 26, 20)])
def test_alert_volume_curve(monkeypatch, device, ambient_db, base):
  # Calibration is selected on import. Keep each board's globals isolated.
  monkeypatch.setattr(HARDWARE, "get_device_type", lambda: device)
  cls = runpy.run_path(soundd.__file__)["Soundd"]
  sound = cls.__new__(cls)
  assert sound.calculate_volume(0) == pytest.approx(base ** -0.9)
  assert sound.calculate_volume(ambient_db) == pytest.approx(base ** -0.9)
  assert sound.calculate_volume(ambient_db + 15) == pytest.approx(base ** -0.45)
  assert sound.calculate_volume(ambient_db + 30) == pytest.approx(1.0)
  assert sound.calculate_volume(100) == pytest.approx(1.0)
