"""An original comma three must never receive a newer device's OS from this fork."""
from unittest.mock import Mock

import pytest

from openpilot.common.hardware.comma import agnos
from openpilot.common.version import build_metadata_from_dict
from openpilot.system.updated import updated


def test_install_channel():
  assert build_metadata_from_dict({'channel': '1-tici'}).channel_type == 'tici'


@pytest.mark.parametrize('installed', ['12.6', '12.8'])
@pytest.mark.parametrize('same_version', [True, False])
def test_tici_stays_on_installed_os(monkeypatch, installed, same_version):
  board = Mock()
  board.get_os_version.return_value = installed
  board.get_device_type.return_value = 'tici'
  incoming = installed if same_version else '20.8'
  monkeypatch.setattr(updated, 'HARDWARE', board)
  monkeypatch.setattr(updated, 'run', Mock(return_value=incoming + '\n'))
  mark = Mock()
  monkeypatch.setattr(updated, 'set_consistent_flag', mark)
  slot = Mock(side_effect=AssertionError('Unexpected boot slot access'))
  flash = Mock(side_effect=AssertionError('Unexpected OS update'))
  monkeypatch.setattr(agnos, 'get_target_slot_number', slot)
  monkeypatch.setattr(agnos, 'flash_agnos_update', flash)

  if same_version:
    updated.handle_agnos_update()
    mark.assert_not_called()
  else:
    with pytest.raises(RuntimeError, match='Refusing a background OS change'):
      updated.handle_agnos_update()
    mark.assert_called_once_with(False)
  slot.assert_not_called()
  flash.assert_not_called()
