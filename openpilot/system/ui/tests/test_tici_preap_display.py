"""Synthetic checks for the C3 Wayland boundary, without a GUI or a driver."""
import sys
from types import SimpleNamespace
from unittest.mock import Mock

import numpy as np
import pytest

from openpilot.system.ui.lib.tici_display import TiciDisplay


def test_legacy_presenter_and_touch(monkeypatch):
  monkeypatch.setenv('RAYLIB_BACKEND', 'headless')
  client = Mock()
  monkeypatch.setitem(sys.modules, 'pyray', client)
  client.window_should_close.return_value = False
  client.get_touch_position.return_value = SimpleNamespace(x=250, y=150)
  client.get_mouse_position.return_value = SimpleNamespace(x=14, y=80)
  renderer = Mock()
  renderer.Vector2.side_effect = lambda x, y: (x, y)
  original = renderer.poll_input_events
  display = TiciDisplay(renderer, 2160, 1080, 'test')
  try:
    frame = np.zeros((1080, 2160, 4), np.uint8)
    renderer.cpu.screen.return_value = frame
    display.present()
    client.Rectangle.assert_called_once_with(0, 0, 2160, -1080)
    assert client.ffi.from_buffer.call_args.args[0] is frame
    client.update_texture.assert_called_once()
    client.end_drawing.assert_called_once()
    renderer.poll_input_events()
    client.poll_input_events.assert_called_once()
    assert renderer.get_touch_position(0) == (250, 150)
    assert renderer.get_mouse_position() == (14, 80)
    renderer.cpu.screen.return_value = frame[..., :3]
    with pytest.raises(RuntimeError):
      display.present()
    client.end_drawing.assert_called_once()
    renderer.cpu.screen.return_value = frame
    client.window_should_close.return_value = True
    with pytest.raises(RuntimeError):
      display.present()
  finally:
    display.close()
  assert renderer.poll_input_events is original
  client.close_window.assert_called_once()
