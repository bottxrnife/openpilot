"""Present raylib_nb CPU frames through the Wayland client shipped on comma three."""
import os

import numpy as np


class TiciDisplay:
  def __init__(self, renderer, width: int, height: int, title: str):
    # The application still draws all widgets and camera frames using the 1.0 API.
    # Only the original AGNOS Wayland client owns a native window and touch input.
    if os.getenv('RAYLIB_BACKEND') != 'headless':
      raise RuntimeError('The C3 presenter requires the offscreen raylib_nb backend')
    import pyray as wayland

    self.renderer = renderer
    self.client = wayland
    self.size = (height, width, 4)
    wayland.init_window(width, height, title)
    if not wayland.is_window_ready():
      raise RuntimeError('Could not open the C3 Wayland window')
    image = wayland.gen_image_color(width, height, wayland.BLACK)
    try:
      self.texture = wayland.load_texture_from_image(image)
    finally:
      wayland.unload_image(image)
    if not self.texture.id:
      wayland.close_window()
      raise RuntimeError('Could not allocate the C3 display texture')
    # The software renderer stores the first row at the bottom of the screen.
    self.source = wayland.Rectangle(0, 0, width, -height)
    self.origin = wayland.Vector2(0, 0)
    # The application polls input on its own thread, including during screen blanking.
    self._input = {}
    for name in ('poll_input_events', 'get_mouse_position', 'get_touch_position', 'is_mouse_button_pressed',
                 'is_mouse_button_released', 'is_mouse_button_down'):
      self._input[name] = getattr(renderer, name)
      setattr(renderer, name, getattr(self, name, getattr(wayland, name)))

  def get_mouse_position(self):
    pos = self.client.get_mouse_position()
    return self.renderer.Vector2(pos.x, pos.y)

  def get_touch_position(self, slot):
    pos = self.client.get_touch_position(slot)
    return self.renderer.Vector2(pos.x, pos.y)

  def present(self):
    screen = self.renderer.cpu.screen()
    if screen.dtype != np.uint8 or screen.shape != self.size or not screen.flags.c_contiguous:
      raise RuntimeError('Unexpected C3 framebuffer layout')
    if self.client.window_should_close():
      raise RuntimeError('Lost the C3 Wayland window')
    # Upload directly from the existing RGBA buffer, without a per-frame Python copy.
    self.client.update_texture(self.texture, self.client.ffi.from_buffer(screen))
    self.client.begin_drawing()
    self.client.draw_texture_rec(self.texture, self.source, self.origin, self.client.WHITE)
    self.client.end_drawing()

  def close(self):
    for name, original in self._input.items():
      setattr(self.renderer, name, original)
    self.client.unload_texture(self.texture)
    self.client.close_window()
