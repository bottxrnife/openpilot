"""Read cellular status from the existing ModemManager on the original comma three."""
import threading
import time

from jeepney import DBusAddress, MessageFlag, new_method_call
from jeepney.io.blocking import open_dbus_connection
from jeepney.wrappers import Properties, unwrap_msg

MM = "org.freedesktop.ModemManager1"
MODEM = MM + ".Modem"
SIM = MM + ".Sim"
MANAGER = DBusAddress("/org/freedesktop/ModemManager1", bus_name=MM, interface="org.freedesktop.DBus.ObjectManager")
CALL_TIMEOUT = 0.1
WAIT_TIMEOUT = 0.25
CACHE_SECONDS = 1.0

# MMModemState (starting at 0) and MMModemAccessTechnology from ModemManager-enums.h.
STATES = ("UNKNOWN", "INITIALIZING", "LOCKED", "DISABLED", "DISABLING", "ENABLING", "ENABLED",
          "SEARCHING", "REGISTERED", "DISCONNECTING", "CONNECTING", "CONNECTED")


def _network_type(flags: int) -> str:
  if flags & (1 << 14):
    return "lte"
  if flags & 0x3e0:  # UMTS through HSPA+
    return "umts"
  if flags & 0x1e:   # GSM through EDGE
    return "gsm"
  return "unknown"


def _query(bus, message):
  message.header.flags |= MessageFlag.no_auto_start
  return unwrap_msg(bus.send_and_get_reply(message, timeout=CALL_TIMEOUT))[0]


def _properties(props):
  return {key: value for key, (_, value) in props.items()}


def _read_state() -> dict:
  with open_dbus_connection(bus="SYSTEM", auth_timeout=CALL_TIMEOUT) as bus:
    objects = _query(bus, new_method_call(MANAGER, "GetManagedObjects"))
    interfaces = next((v for v in objects.values() if MODEM in v), None)
    if interfaces is None:
      return {}
    modem = _properties(interfaces[MODEM])
    cellular = _properties(interfaces.get(MODEM + ".Modem3gpp", {}))
    code = modem.get("State", 0)
    state = "FAILED" if code == -1 else STATES[code] if 0 <= code < len(STATES) else "UNKNOWN"
    result = {
      "imei": modem.get("EquipmentIdentifier", ""),
      "state": state,
      "connected": state == "CONNECTED",
      "network_type": _network_type(modem.get("AccessTechnologies", 0)),
      "signal_quality": modem.get("SignalQuality", (0, False))[0],
      "operator": cellular.get("OperatorName") or cellular.get("OperatorCode", ""),
    }
    # The SIM may be absent or disappear between queries. Keep modem data for registration.
    path = modem.get("Sim", "/")
    if path.startswith("/org/freedesktop/ModemManager1/SIM/"):
      try:
        props = objects.get(path, {}).get(SIM)
        if props is None:
          props = _query(bus, Properties(DBusAddress(path, bus_name=MM, interface=SIM)).get_all())
        sim = _properties(props)
        result.update(iccid=sim.get("SimIdentifier", ""), mcc_mnc=sim.get("OperatorIdentifier", ""))
      except Exception:
        pass
    return result


class TiciModem:
  def __init__(self):
    self._lock = threading.Lock()
    self._worker: threading.Thread | None = None
    self._state: dict = {}
    self._expires = 0.0

  def _refresh(self):
    try:
      state = _read_state()
    except Exception:
      # ModemManager may still be starting. Never log a reply containing identifiers.
      state = {}
    with self._lock:
      self._state = state
      self._expires = time.monotonic() + CACHE_SECONDS

  def read(self) -> dict:
    # Bound the full call, including the D-Bus Hello handshake. A stalled bus
    # cannot block manager startup or cause repeated polls to spawn more workers.
    with self._lock:
      if time.monotonic() < self._expires:
        return self._state.copy()
      if self._worker is not None and self._worker.is_alive():
        return {}
      self._worker = worker = threading.Thread(target=self._refresh, daemon=True)
      worker.start()
    worker.join(WAIT_TIMEOUT)
    return {} if worker.is_alive() else self._state.copy()
