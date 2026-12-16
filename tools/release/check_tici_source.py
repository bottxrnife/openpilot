#!/usr/bin/env python3
"""Audit a fresh original comma three source package before bench testing."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess

CHANNEL = "1-tici"
MODULES = {"panda", "msgq_repo", "opendbc_repo", "rednose_repo", "teleoprtc_repo", "tinygrad_repo",
           "openpilot/sunnypilot/neural_network_data"}
MODEL_DIR = "openpilot/selfdrive/modeld/models/"
OPTIONAL = MODEL_DIR + "big_driving_tinygrad.pkl"


def verify(root: Path, source: str | None = None):
  def git(*args):
    return subprocess.check_output(["git", "-C", root, *args]).decode().strip()

  manifest = json.loads(git("show", "HEAD:c3_release.json"))
  if not re.fullmatch(r"[0-9a-f]{40}", manifest["source"]) or (source and manifest["source"] != source):
    raise ValueError("Unexpected source revision")
  if manifest["channel"] != CHANNEL or git("branch", "--show-current") != CHANNEL:
    raise ValueError("C3 source requires its own tici channel")
  if git("status", "--porcelain", "--untracked-files=no"):
    raise ValueError("Tracked release files have local changes")
  if git("ls-files", ":(attr:filter=lfs)") or git("submodule", "status"):
    raise ValueError("Unexpected LFS dependency or submodule")
  if set(manifest["submodules"]) != MODULES:
    raise ValueError("Incomplete submodule set")
  for name, info in manifest["submodules"].items():
    if not re.fullmatch(r"[0-9a-f]{40}", info["commit"]) or git("rev-parse", f"HEAD:{name}") != info["tree"]:
      raise ValueError(f"Invalid bundled source at {name}")
  for name in ["launch_openpilot.sh", "launch_chffrplus.sh", "openpilot/system/manager/build.py", "openpilot/system/manager/manager.py"]:
    if not os.access(root / name, os.X_OK):
      raise ValueError(f"Missing executable {name}")
  if (root / "prebuilt").exists() or (root / ".gitmodules").exists() or (root / OPTIONAL).exists():
    raise ValueError("Expected a clean source-only C3 package")
  if set(manifest["excluded_lfs"]) != {OPTIONAL} or not re.fullmatch("[a-f0-9]{64}", manifest["excluded_lfs"][OPTIONAL]):
    raise ValueError("Unexpected excluded assets")
  assets = manifest["assets"]
  required = {MODEL_DIR + name for name in ("driving_supercombo.onnx", "dmonitoring_model.onnx")}
  if not required <= assets.keys():
    raise ValueError("Missing model hashes")
  tracked = set(git("ls-files", "-z").rstrip("\0").split("\0"))
  for name, digest in assets.items():
    if name not in tracked or (root / name).is_symlink():
      raise ValueError(f"Untracked or indirect asset {name}")
    with (root / name).open("rb") as f:
      if hashlib.file_digest(f, "sha256").hexdigest() != digest:
        raise ValueError(f"Checksum mismatch at {name}")
  for name in tracked:
    path = root / name
    if path.is_symlink():
      if not path.resolve().is_relative_to(root.resolve()):
        raise ValueError(f"External link at {name}")
    elif path.stat().st_size < 1024 and path.read_bytes().startswith(b"version https://git-lfs.github.com/spec/v1\n"):
      raise ValueError(f"Unresolved LFS pointer at {name}")
  print(f"C3 release {git('rev-parse', '--short', 'HEAD')} from {manifest['source']} passed " +
        f"({len(tracked)} files, {len(MODULES)} dependency trees, {len(assets)} asset digests).")


if __name__ == "__main__":
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument("checkout", type=Path, nargs="?", default=Path.cwd())
  parser.add_argument("--source", help="Require this full source commit ID")
  args = parser.parse_args()
  verify(args.checkout, args.source)
