"""Offline C3 setup progress and retry checks. No GUI or physical input."""
import subprocess
import sys
from unittest.mock import Mock, call

import pytest

from c3_third_party import startup


def setup_process(*outcomes):
  proc = Mock()
  proc.__enter__ = Mock(return_value=proc)
  proc.__exit__ = Mock(return_value=False)
  proc.wait.side_effect = outcomes
  return proc


def test_cached_setup_never_opens_window(monkeypatch):
  run = Mock(return_value=setup_process(0))
  monkeypatch.setattr(subprocess, "Popen", run)
  assert startup.prepare() == 0
  run.assert_called_once_with(["bash", str(startup.ROOT / "setup_c3_preap.sh")], cwd=startup.ROOT)


@pytest.mark.parametrize("stalled", [False, True])
def test_progress_closed_before_handoff(monkeypatch, stalled):
  slow = subprocess.TimeoutExpired("setup", 2)
  setup = setup_process(slow, 0)
  panel = setup_process(subprocess.TimeoutExpired("panel", 3) if stalled else 0)
  run = Mock(side_effect=[setup, panel])
  monkeypatch.setattr(subprocess, "Popen", run)
  assert startup.prepare() == 0
  assert run.call_args_list[-1] == call(startup.panel_command("pending"), stdin=subprocess.PIPE)
  panel.stdin.close.assert_called_once()
  assert panel.kill.called == stalled


@pytest.mark.parametrize(("status", "mode"), [(75, "packages"), (1, "checks")])
@pytest.mark.parametrize("tap", [True, False])
def test_retry_requires_confirmation(monkeypatch, status, mode, tap):
  run = Mock(side_effect=[setup_process(status), setup_process(0)])
  ask = Mock(return_value=0 if tap else 1)
  monkeypatch.setattr(subprocess, "Popen", run)
  monkeypatch.setattr(subprocess, "call", ask)
  assert startup.prepare() == (0 if tap else status)
  ask.assert_called_once_with(startup.panel_command(mode))
  assert run.call_count == (2 if tap else 1)


def test_interrupted_setup_does_not_restart(monkeypatch):
  monkeypatch.setattr(subprocess, "Popen", Mock(return_value=setup_process(-15)))
  ask = Mock()
  monkeypatch.setattr(subprocess, "call", ask)
  assert startup.prepare() == -15
  ask.assert_not_called()


def test_panel_requires_press_then_release():
  rl = Mock()
  rl.window_should_close.side_effect = [False] * 3
  rl.is_mouse_button_pressed.side_effect = [False, True, False]
  rl.is_mouse_button_released.side_effect = [False, True]
  rl.measure_text.return_value = 124
  assert startup.show_panel(rl, "packages") == 0
  assert rl.end_drawing.call_count == 2
  rl.close_window.assert_called_once()


def test_pending_stops_when_parent_closes_pipe(monkeypatch):
  rl = Mock()
  rl.window_should_close.return_value = False
  monkeypatch.setattr(startup.select, "select", lambda *_: ([sys.stdin], [], []))
  assert startup.show_panel(rl, "pending") == 0
  rl.begin_drawing.assert_not_called()
  rl.close_window.assert_called_once()


@pytest.mark.parametrize("ready", [False, True])
def test_lost_window_is_not_retry(ready):
  rl = Mock()
  rl.is_window_ready.return_value = ready
  rl.window_should_close.return_value = True
  assert startup.show_panel(rl, "checks") != 0
  assert rl.close_window.called == ready
