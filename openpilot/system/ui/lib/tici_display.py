"""Present raylib_nb CPU frames through the Wayland client shipped on comma three."""
import os

import numpy as np


class TiciDisplay:
  def __init__(self, renderer, width: int, height: int, title: str, *, vsync: bool = False):
    # The application still draws all widgets and camera frames using the 1.0 API.
    # Only the original AGNOS Wayland client owns a native window and touch input.
    if os.getenv('RAYLIB_BACKEND') != 'headless':
      raise RuntimeError('The C3 presenter requires the offscreen raylib_nb backend')
    import pyray as wayland

    self.renderer = renderer
    self.client = wayland
    self.size = (height, width, 4)
    self.texture = None
    self._closed = False
    # Resolve both APIs before changing any renderer hooks or opening the native window.
    names = ('poll_input_events', 'set_mouse_scale', 'get_mouse_position', 'get_touch_position', 'is_mouse_button_pressed',
             'is_mouse_button_released', 'is_mouse_button_down')
    self._input = {name: getattr(renderer, name) for name in names}
    hooks = {name: getattr(wayland, name) for name in names}
    hooks.update(get_mouse_position=self.get_mouse_position, get_touch_position=self.get_touch_position)
    # The software renderer stores the first row at the bottom of the screen.
    self.source = wayland.Rectangle(0, 0, width, -height)
    self.origin = wayland.Vector2(0, 0)
    if vsync:
      wayland.set_config_flags(wayland.ConfigFlags.FLAG_VSYNC_HINT)
    wayland.init_window(width, height, title)
    try:
      if not wayland.is_window_ready():
        raise RuntimeError('Could not open the C3 Wayland window')
      image = wayland.gen_image_color(width, height, wayland.BLACK)
      try:
        self.texture = wayland.load_texture_from_image(image)
      finally:
        wayland.unload_image(image)
      if not self.texture.id:
        raise RuntimeError('Could not allocate the C3 display texture')
      # The application polls input on its own thread, including during screen blanking.
      for name, hook in hooks.items():
        setattr(renderer, name, hook)
    except BaseException:
      self.close()
      raise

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
    # AGNOS pyray 5 rejects the array from ffi.from_buffer() as a void *.
    # Keep the zero-copy view alive until the native upload returns.
    pixels = self.client.ffi.from_buffer(screen)
    self.client.update_texture(self.texture, self.client.ffi.cast('void *', pixels))
    self.client.begin_drawing()
    self.client.draw_texture_rec(self.texture, self.source, self.origin, self.client.WHITE)
    self.client.end_drawing()

  def close(self):
    if self._closed:
      return
    self._closed = True
    for name, original in self._input.items():
      setattr(self.renderer, name, original)
    try:
      if self.texture is not None and self.texture.id:
        self.client.unload_texture(self.texture)
    finally:
      self.client.close_window()
