"""Exercise the AGNOS 12.x modem fallback without accessing a bus or a device."""
import threading
from unittest.mock import MagicMock

import pytest
from jeepney import HeaderFields, MessageFlag, new_method_return

from openpilot.common.hardware.comma import hardware, tici_modem as mm

MODEM_PATH = "/org/freedesktop/ModemManager1/Modem/8"
SIM_PATH = "/org/freedesktop/ModemManager1/SIM/4"


@pytest.fixture
def modem(monkeypatch, tmp_path):
  path = tmp_path / "modem"
  monkeypatch.setattr(hardware, "MODEM_STATE_PATH", path)
  monkeypatch.setattr(hardware, "get_default_route_iface", lambda: "wwan0")
  device = hardware.HardwareComma()
  monkeypatch.setattr(device, "get_device_type", lambda: "tici")
  connection = MagicMock()
  monkeypatch.setattr(mm, "open_dbus_connection", connection)
  bus = connection.return_value.__enter__.return_value
  objects = {
    SIM_PATH: {mm.SIM: {"SimIdentifier": ("s", "fake-sim"), "OperatorIdentifier": ("s", "fake-carrier")}},
    MODEM_PATH: {
      mm.MODEM: {"EquipmentIdentifier": ("s", "fake-device"), "State": ("i", 11), "AccessTechnologies": ("u", 1 << 14),
                 "SignalQuality": ("(ub)", (81, True)), "Sim": ("o", SIM_PATH)},
      mm.MODEM + ".Modem3gpp": {"OperatorName": ("s", "test carrier")},
    },
  }
  bus.send_and_get_reply.side_effect = lambda msg, timeout: new_method_return(msg, "a{oa{sa{sv}}}", (objects,))
  return device, path, connection, bus, objects


@pytest.mark.parametrize("content", [None, b"{", b"null", b"[]", b"{}", b"\xff"])
def test_registration_and_cellular_status(modem, content):
  device, path, connection, bus, _ = modem
  if content is not None:
    path.write_bytes(content)
  assert device.get_imei() == "fake-device"
  assert device.get_network_type() == hardware.NetworkType.cell4G
  assert device.get_network_info()["operator"] == "test carrier"
  assert device.get_network_strength(hardware.NetworkType.cell4G) == hardware.NetworkStrength.great
  assert device.get_sim_info() == {"sim_id": "fake-sim", "mcc_mnc": "fake-carrier", "network_type": ["Unknown"],
                                   "sim_state": ["READY"], "data_connected": True}
  connection.assert_called_once_with(bus="SYSTEM", auth_timeout=mm.CALL_TIMEOUT)
  bus.send_and_get_reply.assert_called_once()
  args, kwargs = bus.send_and_get_reply.call_args
  assert kwargs == {"timeout": mm.CALL_TIMEOUT}
  assert args[0].header.fields[HeaderFields.member] == "GetManagedObjects"
  assert args[0].header.flags & MessageFlag.no_auto_start


@pytest.mark.parametrize("model", ["tizi", "mici"])
def test_no_fallback_on_other_devices(monkeypatch, modem, model):
  device, path, connection, _, _ = modem
  monkeypatch.setattr(device, "get_device_type", lambda: model)
  assert device.get_modem_state() == {}
  path.write_text("{")
  assert device.get_modem_state() == {}
  connection.assert_not_called()


def test_primary_sources_take_precedence(monkeypatch, modem):
  device, path, connection, _, _ = modem
  for iface, expected in (("wlan0", hardware.NetworkType.wifi), ("eth0", hardware.NetworkType.ethernet)):
    monkeypatch.setattr(hardware, "get_default_route_iface", lambda iface=iface: iface)
    assert device.get_network_type() == expected
  path.write_text('{"imei":"preferred"}')
  assert device.get_imei() == "preferred"
  connection.assert_not_called()
  path.unlink()
  assert device.get_imei() == "fake-device"
  path.write_text('{"imei":"restored"}')
  assert device.get_imei() == "restored"


def test_expiry_and_recovery(monkeypatch, modem):
  device, _, _, bus, objects = modem
  now = 1.0
  monkeypatch.setattr(mm, "time", MagicMock(monotonic=lambda: now))
  good_reply = bus.send_and_get_reply.side_effect
  bus.send_and_get_reply.side_effect = TimeoutError
  assert device.get_imei() == ""
  assert device.get_network_type() == hardware.NetworkType.none
  bus.send_and_get_reply.assert_called_once()
  now += mm.CACHE_SECONDS
  bus.send_and_get_reply.side_effect = good_reply
  assert device.get_imei() == "fake-device"
  device.get_modem_state().clear()
  assert device.get_imei() == "fake-device"
  del objects[MODEM_PATH]
  now += mm.CACHE_SECONDS
  assert device.get_modem_state() == {}


@pytest.mark.parametrize("available", [True, False])
def test_secondary_sim_read_is_optional(modem, available):
  device, _, _, bus, objects = modem
  props = objects.pop(SIM_PATH)[mm.SIM]
  parent = mm.new_method_call(mm.MANAGER, "GetManagedObjects")
  bus.send_and_get_reply.side_effect = [new_method_return(parent, "a{oa{sa{sv}}}", (objects,)),
                                        new_method_return(parent, "a{sv}", (props,)) if available else TimeoutError()]
  assert device.get_imei() == "fake-device"
  assert device.get_sim_info()["sim_state"] == (["READY"] if available else ["ABSENT"])
  msg = bus.send_and_get_reply.call_args.args[0]
  assert msg.header.fields[HeaderFields.member] == "GetAll"
  assert msg.header.fields[HeaderFields.path] == SIM_PATH
  assert msg.header.flags & MessageFlag.no_auto_start


@pytest.mark.parametrize(("code", "flags", "network"), [(8, 1 << 14, "none"), (11, 1 << 5, "cell3G"), (11, 1 << 4, "cell2G"), (11, 0, "none")])
def test_network_type(modem, code, flags, network):
  device, _, _, _, objects = modem
  objects[MODEM_PATH][mm.MODEM].update(State=("i", code), AccessTechnologies=("u", flags), Sim=("o", "/"))
  assert device.get_network_type() == getattr(hardware.NetworkType, network)
  assert device.get_sim_info()["sim_state"] == ["ABSENT"]


def test_stalled_bus_does_not_start_multiple_workers(monkeypatch, modem):
  device, _, connection, _, _ = modem
  release = threading.Event()
  monkeypatch.setattr(mm, "WAIT_TIMEOUT", 0.01)
  connection.side_effect = lambda **kwargs: release.wait(2)
  try:
    assert device.get_modem_state() == {}
    assert device.get_modem_state() == {}
    assert not release.is_set()
    connection.assert_called_once()
  finally:
    release.set()
    device._tici_modem._worker.join(1)
