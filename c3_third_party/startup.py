"""Keep the original three's first-boot setup visible before the 1.0 UI is built."""
from contextlib import contextmanager
from pathlib import Path
import select
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
DOWNLOAD_FAILED = 75


def panel_command(mode: str) -> list[str]:
  return [sys.executable, "-B", str(Path(__file__).resolve()), mode]


@contextmanager
def pending_panel():
  # A missing display should never stop a dependency installation. Run the
  # system Wayland bindings separately, without the new renderer on the path.
  with subprocess.Popen(panel_command("pending"), stdin=subprocess.PIPE) as panel:
    try:
      yield
    finally:
      if panel.stdin is not None:
        panel.stdin.close()
      try:
        panel.wait(timeout=3)
      except subprocess.TimeoutExpired:
        panel.kill()


def prepare() -> int:
  while True:
    with subprocess.Popen(["bash", str(ROOT / "setup_c3_preap.sh")], cwd=ROOT) as setup:
      try:
        status = setup.wait(timeout=2)
      except subprocess.TimeoutExpired:
        with pending_panel():
          status = setup.wait()
    if status == 0:
      return 0
    mode = "packages" if status == DOWNLOAD_FAILED else "checks"
    print(f"C3 setup failed ({status}). Check the launch log before retrying.", file=sys.stderr)
    # Retry only on an actual tap. A failed graphics backend, closed window,
    # or interrupted install must never appear to be a successful setup.
    if status < 0 or subprocess.call(panel_command(mode)) != 0:
      return status


def show_panel(rl, mode: str) -> int:
  title, detail = {
    "pending": ("Preparing openpilot 1.0", "Keep your comma three powered on and connected to Wi-Fi."),
    "packages": ("Package installation failed", "Check Wi-Fi and available storage, then tap to retry."),
    "checks": ("Setup checks failed", "Check the installation files. Tap to run setup again."),
  }[mode]
  rl.init_window(2160, 1080, "NAP setup")
  if not rl.is_window_ready():
    return 1
  try:
    rl.set_target_fps(15)
    pressed = False
    while not rl.window_should_close():
      if mode == "pending" and select.select([sys.stdin], [], [], 0)[0]:
        return 0
      rl.poll_input_events()
      if mode != "pending":
        pressed |= rl.is_mouse_button_pressed(0)
        if pressed and rl.is_mouse_button_released(0):
          return 0
      rl.begin_drawing()
      rl.clear_background(rl.BLACK)
      for line, y, size, color in ((title, 432, 80, rl.WHITE), (detail, 565, 40, rl.LIGHTGRAY)):
        rl.draw_text(line, (2160 - rl.measure_text(line, size)) // 2, y, size, color)
      rl.end_drawing()
    return 1
  finally:
    rl.close_window()


if __name__ == "__main__":
  if len(sys.argv) == 1:
    sys.exit(prepare())

  import pyray
  sys.exit(show_panel(pyray, sys.argv[1]))
