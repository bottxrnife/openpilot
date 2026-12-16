"""C3 branch, MCU selection, and USB device isolation. No attached hardware."""
from pathlib import Path
from unittest.mock import Mock, patch

import pytest

from panda import Panda, FW_PATH, McuType
from openpilot.common.version import build_metadata_from_dict
from openpilot.selfdrive.pandad import pandad


def test_only_tici_channel_selected():
  assert build_metadata_from_dict({'channel': 'nap-openpilot-1.0-tici'}).channel_type == 'tici'
  assert build_metadata_from_dict({'channel': 'nap-openpilot-1.0'}).channel_type != 'tici'


@pytest.mark.parametrize('devices, expected', [
  ([], []), ([Panda.HW_TYPE_DOS], ['0']), ([Panda.HW_TYPE_TRES], []),
  ([Panda.HW_TYPE_RED_PANDA, Panda.HW_TYPE_DOS], ['1']),
  ([Panda.HW_TYPE_DOS, Panda.HW_TYPE_DOS], []),
])
def test_only_one_internal_dos(devices, expected):
  def connect(serial, disable_checks):
    assert not disable_checks
    board = object.__new__(Panda)
    board.get_type = Mock(return_value=devices[int(serial)])
    board.close = Mock()
    return board

  with patch.object(pandad, 'is_tici', return_value=True):
    with patch.object(pandad, 'Panda', side_effect=connect) as panda_class:
      panda_class.HW_TYPE_DOS = Panda.HW_TYPE_DOS
      assert pandad.check_panda_support([str(i) for i in range(len(devices))]) == expected
      panda_class.spi_list.assert_not_called()


@pytest.mark.parametrize('device, mcu', [(Panda.HW_TYPE_DOS, McuType.F4), (Panda.HW_TYPE_TRES, McuType.H7)])
def test_matching_image(device, mcu):
  board = object.__new__(Panda)
  board.get_type = Mock(return_value=device)
  assert board.get_mcu_type() == mcu
  fw = Path(FW_PATH, mcu.config.app_fn).read_bytes()
  assert pandad.get_expected_signature(board) == fw[-128:]


def test_unknown_board_rejected():
  board = object.__new__(Panda)
  board.get_type = Mock(return_value=b'\xff')
  with pytest.raises(ValueError):
    pandad.get_expected_signature(board)


def test_external_board_rejected_before_firmware_change():
  with patch.object(pandad, 'is_tici', return_value=True), patch.object(pandad, 'Panda') as cls:
    cls.HW_TYPE_DOS = Panda.HW_TYPE_DOS
    board = cls.return_value
    board.get_type.return_value = Panda.HW_TYPE_RED_PANDA
    with pytest.raises(RuntimeError):
      pandad.flash_panda('external')
    board.close.assert_called_once()
    board.flash.assert_not_called()
    board.recover.assert_not_called()
