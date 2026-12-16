"""Synthetic USB and DFU identities. No devices are opened."""
import struct
import unittest
from unittest.mock import Mock, patch

from panda import McuType, Panda, PandaDFU
from panda.python.usb import STBootloaderUSBHandle

UID = "010002000300040005000600"
F4_DFU = "000800100004"
H7_DFU = "000800060004"
HASHES = struct.pack("<II", Panda.HEALTH_PACKET_VERSION, Panda.CAN_PACKET_VERSION)


def connect_mock(hw=Panda.HW_TYPE_DOS, versions=HASHES, serial=UID):
  handle = Mock()
  handle.controlRead.side_effect = lambda _, request, *args: {0xc1: hw, 0xdd: versions}[request]
  with patch.object(Panda, "usb_connect", return_value=(None, handle, serial, False)), \
       patch.object(Panda, "spi_connect", side_effect=AssertionError("unexpected SPI access")):
    return Panda(serial, disable_checks=False, cli=False), handle


class TestDOSUSB(unittest.TestCase):
  def test_serial_mapping(self):
    self.assertEqual(PandaDFU.st_serial_to_dfu_serial(UID, McuType.F4), F4_DFU)
    self.assertEqual(PandaDFU.st_serial_to_dfu_serial(UID, McuType.H7), H7_DFU)
    self.assertEqual(PandaDFU.st_serial_to_dfu_serial(UID), H7_DFU)
    for serial in (None, "none", "0102"):
      self.assertIsNone(PandaDFU.st_serial_to_dfu_serial(serial, McuType.F4))
    with self.assertRaises(ValueError):
      PandaDFU.st_serial_to_dfu_serial("invalid uid", McuType.F4)

  def test_identity_after_disconnect(self):
    for hw, mcu, serial in ((Panda.HW_TYPE_DOS, McuType.F4, F4_DFU), (Panda.HW_TYPE_TRES, McuType.H7, H7_DFU)):
      panda, handle = connect_mock(hw)
      self.assertEqual(panda.get_mcu_type(), mcu)
      self.assertEqual((panda.health_version, panda.can_version), (Panda.HEALTH_PACKET_VERSION, Panda.CAN_PACKET_VERSION))
      self.assertTrue(panda.is_internal())
      canfd = [call for call in handle.controlWrite.call_args_list if call.args[1] == 0xe8]
      self.assertEqual(len(canfd), 3 if mcu == McuType.H7 else 0)
      handle.controlRead.side_effect = AssertionError("application transport already disconnected")
      self.assertEqual(panda.get_dfu_serial(), serial)

  def test_legacy_protocol_is_not_decoded_as_current(self):
    for versions in (b"", b"\x0d\x04\x03", HASHES[:7]):
      panda, handle = connect_mock(versions=versions)
      self.assertEqual((panda.health_version, panda.can_version), (0, 0))
      with self.assertRaisesRegex(RuntimeError, "health packet version mismatch"):
        panda.health()
      with self.assertRaisesRegex(RuntimeError, "CAN packet version mismatch"):
        panda.can_send_many([])
      handle.bulkWrite.assert_not_called()

  def test_unknown_hardware_rejected(self):
    with self.assertRaisesRegex(ValueError, "Unknown panda hardware"):
      connect_mock(Panda.HW_TYPE_UNKNOWN)

  def test_flash_layout(self):
    handle = Mock()
    for layout, expected in (("04*016Kg,01*064Kg,011*128Kg", McuType.F4), ("08*128Kg", McuType.H7)):
      handle.getStringDescriptor.return_value = f"@Internal Flash  /0x08000000/{layout}"
      self.assertEqual(STBootloaderUSBHandle(None, handle).get_mcu_type(), expected)
    for layout in (None, "@Internal Flash  /0x08000000/02*128Kg"):
      handle.getStringDescriptor.return_value = layout
      with self.assertRaises(ValueError):
        STBootloaderUSBHandle(None, handle)
    handle.controlWrite.assert_not_called()

  def test_recovery_rejects_unmatched_target(self):
    panda, _ = connect_mock(serial="0102")
    with patch.object(panda, "reset") as reset, self.assertRaisesRegex(ValueError, "matching DFU serial"):
      panda.recover()
    reset.assert_not_called()

    panda, _ = connect_mock()
    with patch.object(panda, "wait_for_dfu", return_value=True), patch("panda.python.PandaDFU") as dfu:
      dfu.st_serial_to_dfu_serial.side_effect = PandaDFU.st_serial_to_dfu_serial
      target = dfu.return_value.__enter__.return_value
      target.get_mcu_type.return_value = McuType.H7
      with self.assertRaisesRegex(ValueError, "does not match"):
        panda.recover(reset=False)
      dfu.assert_called_once_with(F4_DFU)
      target.recover.assert_not_called()
