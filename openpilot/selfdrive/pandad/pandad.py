#!/usr/bin/env python3
# simple pandad wrapper that updates the panda first
import os
import usb1
import time
import signal
import subprocess

from panda import Panda, PandaDFU, PandaProtocolMismatch, FW_PATH
from openpilot.common.basedir import BASEDIR
from openpilot.common.params import Params
from openpilot.common.hardware import HARDWARE
from openpilot.common.swaglog import cloudlog

from openpilot.sunnypilot.selfdrive.pandad.rivian_long_flasher import flash_rivian_long


def is_tici() -> bool:
  return HARDWARE.get_device_type() == "tici"


def get_expected_signature(panda: Panda) -> bytes:
  mcu_type = panda.get_mcu_type()
  return Panda.get_signature_from_firmware(os.path.join(FW_PATH, mcu_type.config.app_fn))


def flash_panda(panda_serial: str):
  panda = Panda(panda_serial, disable_checks=False)

  if is_tici() and (panda.get_type() != Panda.HW_TYPE_DOS or not panda.is_internal()):
    panda.close()
    raise RuntimeError("Expected the original comma three's internal DOS panda")
  if panda.get_type() not in Panda.SUPPORTED_DEVICES:
    panda.close()
    raise RuntimeError("Unsupported Panda type")

  fw_signature = get_expected_signature(panda)  # C3_F4_PANDA
  internal_panda = panda.is_internal()

  panda_version = "bootstub" if panda.bootstub else panda.get_version()
  panda_signature = b"" if panda.bootstub else panda.get_signature()
  cloudlog.warning(f"Panda {panda_serial} connected, version: {panda_version}, signature {panda_signature.hex()[:16]}, expected {fw_signature.hex()[:16]}")

  if panda.bootstub or panda_signature != fw_signature:
    cloudlog.info("Panda firmware out of date, update required")
    panda.flash()
    cloudlog.info("Done flashing")

  if panda.bootstub:
    bootstub_version = panda.get_version()
    cloudlog.info(f"Flashed firmware not booting, flashing development bootloader. {bootstub_version=}, {internal_panda=}")
    if is_tici():
      panda.close()
      raise RuntimeError("DOS panda still in bootloader. Bench inspection required.")
    if internal_panda:
      HARDWARE.recover_internal_panda()
    panda.recover(reset=(not internal_panda))
    cloudlog.info("Done flashing bootstub")

  if panda.bootstub:
    cloudlog.info("Panda still not booting, exiting")
    raise AssertionError

  panda_signature = panda.get_signature()
  if panda_signature != fw_signature:
    cloudlog.info("Version mismatch after flashing, exiting")
    raise AssertionError

  panda.close()


def check_panda_support(panda_serials: list[str]) -> list[str]:
  if is_tici():
    # A comma three has no SPI panda. Never select a second, external USB board.
    internal = []
    for serial in panda_serials:
      with Panda(serial, disable_checks=False) as p:
        if p.get_type() == Panda.HW_TYPE_DOS and p.is_internal():
          internal.append(serial)
    return internal if len(internal) == 1 else []

  spi_serials = set(Panda.spi_list())
  for serial in panda_serials:
    if serial in spi_serials:
      return [serial]

  for serial in panda_serials:
    panda = Panda(serial)
    is_internal = panda.is_internal()
    panda.close()
    if is_internal:
      return [serial]

  return []


def main() -> None:
  # signal pandad to close the relay and exit
  def signal_handler(signum, frame):
    cloudlog.info(f"Caught signal {signum}, exiting")
    nonlocal do_exit
    do_exit = True
    if process is not None:
      process.send_signal(signal.SIGINT)

  process = None
  do_exit = False
  signal.signal(signal.SIGINT, signal_handler)

  # check health for lost heartbeat
  try:
    for s in Panda.list(usb_only=is_tici()):
      with Panda(s, disable_checks=False) as p:
        health = p.health()
        if p.is_internal() and health["heartbeat_lost"]:
          Params().put_bool("PandaHeartbeatLost", True, block=True)
          cloudlog.event("heartbeat lost", deviceState=health)
  except Exception:
    cloudlog.exception("pandad.uncaught_exception")

  count = 0
  no_panda_count = 0  # C3_F4_PANDA
  while not do_exit:
    try:
      cloudlog.event("pandad.flash_and_connect", count=count)
      # C3_F4_PANDA: the comma 3 internal panda is an F4 on USB and takes a few
      # seconds to re-enumerate after a reset. Upstream resets (and every other
      # pass forces DFU) on every iteration with no settle time, which an H7 on
      # SPI wins and an F4 never does, so the panda is never seen. Only reset
      # after an attempt that found nothing, wait for USB to come back, and
      # leave DFU recovery to an operator on the original three.
      if no_panda_count > 0:
        if not is_tici() and no_panda_count % 3 == 0:
          cloudlog.info("No pandas found, putting internal panda into DFU")
          HARDWARE.recover_internal_panda()
        else:
          cloudlog.info("No pandas found, resetting internal panda")
          HARDWARE.reset_internal_panda()
        time.sleep(3)  # wait to come back up
      count += 1

      # No automatic DFU on C3. A USB bootloader cannot establish that a
      # board is the internal DOS, and external hardware may also be attached.
      for serial in ([] if is_tici() else PandaDFU.list()):
        cloudlog.info(f"Panda in DFU mode found, flashing recovery {serial}")
        PandaDFU(serial).recover()
        time.sleep(1)

      panda_serials = Panda.list(usb_only=is_tici())
      if not len(panda_serials):
        no_panda_count += 1  # C3_F4_PANDA
      else:
        no_panda_count = 0  # C3_F4_PANDA
        # custom flasher for xnor's Rivian Longitudinal Upgrade Kit
        if not is_tici():
          flash_rivian_long(panda_serials)
        # find the internal supported panda (e.g. skip external Black Panda)
        panda_serials = check_panda_support(panda_serials)

        if len(panda_serials) != 1:
          time.sleep(1)
          continue
        cloudlog.info(f"{len(panda_serials)} panda found, connecting - {panda_serials}")
        flash_panda(panda_serials[0])

        # run real pandad
        os.environ['MANAGER_DAEMON'] = 'pandad'
        process = subprocess.Popen(["./pandad", panda_serials[0]], cwd=os.path.join(BASEDIR, "openpilot/selfdrive/pandad"))
        process.wait()
    # TODO: wrap all panda exceptions in a base panda exception
    except usb1.USBError:
      # a panda was disconnected while setting everything up. let's try again
      cloudlog.exception("Panda USB exception while setting up")
    except PandaProtocolMismatch:
      cloudlog.exception("pandad.protocol_mismatch")
    except Exception:
      cloudlog.exception("pandad.uncaught_exception")


if __name__ == "__main__":
  main()
