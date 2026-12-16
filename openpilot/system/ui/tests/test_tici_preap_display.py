"""Check the original comma three Wayland boundary without a display or physical inputs."""
import sys
from types import SimpleNamespace
from unittest.mock import Mock

import numpy as np
import pytest
from cffi import FFI

from openpilot.system.ui.lib.tici_display import TiciDisplay


@pytest.fixture
def client(monkeypatch):
  monkeypatch.setenv('RAYLIB_BACKEND', 'headless')
  client = Mock(ffi=FFI())
  client.window_should_close.return_value = False
  client.load_texture_from_image.return_value = SimpleNamespace(id=1)
  monkeypatch.setitem(sys.modules, 'pyray', client)
  return client


def test_legacy_upload(client):
  renderer = Mock()
  frame = np.zeros((1080, 2160, 4), np.uint8)
  frame[0, 0] = (10, 20, 30, 255)
  renderer.cpu.screen.return_value = frame

  def upload(texture, pixels):
    # AGNOS pyray 5.5.0.2 rejects CFFI arrays passed as void pointers.
    assert client.ffi.typeof(pixels) == client.ffi.typeof('void *')
    assert int(client.ffi.cast('uintptr_t', pixels)) == frame.ctypes.data
    assert bytes(client.ffi.buffer(pixels, 4)) == bytes(frame[0, 0])

  client.update_texture.side_effect = upload
  display = TiciDisplay(renderer, 2160, 1080, 'test', vsync=True)
  try:
    display.present()
    client.set_config_flags.assert_called_once_with(client.ConfigFlags.FLAG_VSYNC_HINT)
    client.Rectangle.assert_called_once_with(0, 0, 2160, -1080)
    client.update_texture.assert_called_once()
    client.draw_texture_rec.assert_called_once_with(display.texture, display.source, display.origin, client.WHITE)
    client.end_drawing.assert_called_once()
    for invalid in (frame[..., :3], frame[::-1], frame.view(np.int8)):
      renderer.cpu.screen.return_value = invalid
      with pytest.raises(RuntimeError, match='framebuffer layout'):
        display.present()
    renderer.cpu.screen.return_value = frame
    client.window_should_close.return_value = True
    with pytest.raises(RuntimeError, match='Lost'):
      display.present()
    client.update_texture.assert_called_once()
  finally:
    display.close()
  display.close()
  client.unload_texture.assert_called_once()
  client.close_window.assert_called_once()


def test_legacy_touch(client):
  renderer = Mock()
  renderer.Vector2.side_effect = lambda x, y: (x, y)
  client.get_touch_position.side_effect = lambda slot: SimpleNamespace(x=250 + slot, y=150 + slot)
  client.get_mouse_position.return_value = SimpleNamespace(x=14, y=80)
  client.is_mouse_button_pressed.side_effect = lambda slot: slot == 1
  client.is_mouse_button_released.side_effect = lambda slot: slot == 0
  client.is_mouse_button_down.side_effect = lambda slot: slot == 1
  original = renderer.poll_input_events
  display = TiciDisplay(renderer, 2160, 1080, 'test')
  try:
    renderer.set_mouse_scale(2, 2)
    client.set_mouse_scale.assert_called_once_with(2, 2)
    renderer.poll_input_events()
    client.poll_input_events.assert_called_once()
    assert renderer.get_touch_position(0) == (250, 150)
    assert renderer.get_touch_position(1) == (251, 151)
    assert renderer.get_mouse_position() == (14, 80)
    for slot in (0, 1):
      assert renderer.is_mouse_button_pressed(slot) == (slot == 1)
      assert renderer.is_mouse_button_down(slot) == (slot == 1)
      assert renderer.is_mouse_button_released(slot) == (slot == 0)
  finally:
    display.close()
  assert renderer.poll_input_events is original


def test_failed_texture_initialization(client):
  renderer = Mock()
  original = renderer.poll_input_events
  client.load_texture_from_image.return_value = SimpleNamespace(id=0)
  with pytest.raises(RuntimeError, match='display texture'):
    TiciDisplay(renderer, 2160, 1080, 'test')
  assert renderer.poll_input_events is original
  client.unload_image.assert_called_once()
  client.unload_texture.assert_not_called()
  client.close_window.assert_called_once()


def test_missing_touch_api(client):
  del client.get_touch_position
  renderer = Mock()
  original = renderer.poll_input_events
  with pytest.raises(AttributeError):
    TiciDisplay(renderer, 2160, 1080, 'test')
  assert renderer.poll_input_events is original
  client.init_window.assert_not_called()
