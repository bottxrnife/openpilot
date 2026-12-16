"""Verify debug image layout and signatures offline. No hardware I/O."""
import base64
import hashlib
import struct
import zlib
from pathlib import Path

BOARD = Path(__file__).resolve().parents[2] / "board"


def public_key() -> tuple[int, int]:
  key = base64.b64decode((BOARD / "crypto/certs/debug.pub").read_bytes().split()[1])
  parts = []
  for _ in range(3):
    size = int.from_bytes(key[:4], "big")
    parts.append(key[4:4+size])
    key = key[4+size:]
  assert parts[0] == b"ssh-rsa"
  return int.from_bytes(parts[1], "big"), int.from_bytes(parts[2], "big")


def verify(name: str, offset: int) -> None:
  boot = (BOARD / f"obj/bootstub.{name}.bin").read_bytes()
  app = (BOARD / f"obj/{name}.bin.signed").read_bytes()
  assert 0 < len(boot) <= offset
  start = 0x08000000 + offset
  sp, boot_pc = struct.unpack_from("<II", boot)
  assert sp % 8 == 0 and 0x08000000 < boot_pc < start and boot_pc & 1
  length, pc = struct.unpack_from("<II", app)
  assert len(app) == length + 128 and start < pc < start + length and pc & 1
  assert app[length-8:length] == b"VERS\x02\x00\x00\x00"
  assert zlib.crc32(app[:length-12]) == struct.unpack_from("<I", app, length-12)[0]
  e, n = public_key()
  recovered = pow(int.from_bytes(app[length:], "big"), e, n).to_bytes(128, "big")
  expected = b"\x00\x01" + b"\xff" * 105 + b"\x00" + hashlib.sha1(app[4:length]).digest()
  assert recovered == expected
  print(f"{name} passed, bootstub {len(boot)} bytes, debug image {len(app)} bytes")


if __name__ == "__main__":
  if not __debug__:
    raise RuntimeError("Re-run without Python optimization so all checks execute")
  verify("panda", 0x4000)
  verify("panda_h7", 0x20000)
