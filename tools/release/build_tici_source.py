#!/usr/bin/env python3
"""Create an unpublished C3 installer checkout from a pinned NAP source tree.

The original C3 installer recursively clones submodules before starting the
launcher. Flatten the pinned inputs here to avoid fetching full histories and
optional GPU fixtures on a device. Only committed blobs and verified LFS
objects can enter this checkout. This command never pushes or runs a launcher.
"""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import lfs

C3_BRANCH = '1-tici'
CHESTNUT = 'openpilot/selfdrive/modeld/models/big_driving_tinygrad.pkl'
AMD_FIXTURES = 'tinygrad_repo/test/mockgpu/amd/gfx1200_hw/'
MODULES = {'msgq_repo', 'opendbc_repo', 'panda', 'rednose_repo', 'teleoprtc_repo', 'tinygrad_repo',
           'openpilot/sunnypilot/neural_network_data'}


def git(root, *args, data=None):
  return subprocess.check_output(['git', '-C', str(root), *args], input=data)


def rev(root, ref):
  return git(root, 'rev-parse', '--verify', ref).decode().strip()


def tree(repo, commit):
  for entry in git(repo, 'ls-tree', '-rz', commit).split(b'\0'):
    if not entry:
      continue
    meta, path = entry.split(b'\t', 1)
    mode, kind, oid = meta.decode().split()
    yield os.fsdecode(path), mode, kind, oid


def include(name):
  path = Path(name)
  if path.name in {'.gitmodules', '.gitattributes', '.lfsconfig'} or name.startswith(AMD_FIXTURES):
    return False
  return '/.github/workflows/' not in '/' + name


def verified_object(oid, size):
  obj = lfs.object_path(oid)
  if not obj.is_file() or obj.stat().st_size != size or lfs.hash_file(obj) != oid:
    raise RuntimeError(f'Missing or corrupt LFS object {oid}. Populate the source LFS cache first.')
  return obj


def copy_source(repo, commit, prefix, dest, metadata, files):
  entries = list(tree(repo, commit))
  # Read the Git objects without build outputs, local configuration or checkout filters.
  with tempfile.TemporaryFile() as queries:
    for path, _, kind, oid in entries:
      if kind == 'blob' and include(prefix + path):
        queries.write((oid + '\n').encode())
    queries.seek(0)
    with subprocess.Popen(['git', '-C', str(repo), 'cat-file', '--batch'], stdin=queries, stdout=subprocess.PIPE) as objects:
      assert objects.stdout is not None
      for relative, mode, kind, oid in entries:
        name = prefix + relative
        if kind == 'commit':
          if name not in MODULES or rev(repo / relative, 'HEAD') != oid:
            raise RuntimeError(f'Unexpected submodule or incorrect checkout at {name}')
          metadata['submodules'][name] = {'commit': oid}
          continue
        if not include(name):
          continue
        header = objects.stdout.readline().split()
        if len(header) != 3 or header[:2] != [oid.encode(), b'blob']:
          raise RuntimeError(f'Cannot read pinned blob at {name}')
        blob = objects.stdout.read(int(header[2]))
        if objects.stdout.read(1) != b'\n':
          raise RuntimeError(f'Truncated blob at {name}')
        pointer = lfs.parse_pointer(blob)
        if name == CHESTNUT:
          if pointer is None:
            raise RuntimeError('Expected a pointer for the optional Chestnut artifact')
          metadata['excluded_lfs'][name] = pointer[0]
          continue
        target = dest / name
        target.parent.mkdir(parents=True, exist_ok=True)
        if mode == '120000':
          if not (target.parent / os.fsdecode(blob)).resolve().is_relative_to(dest):
            raise RuntimeError(f'Symlink leaves release at {name}')
          target.symlink_to(os.fsdecode(blob))
        elif mode in ('100644', '100755'):
          if pointer:
            shutil.copyfile(verified_object(*pointer), target)
            metadata['assets'][name] = pointer[0]
          else:
            target.write_bytes(blob)
          target.chmod(int(mode, 8) & 0o777)
          if target.stat().st_size >= 100 * 1024 * 1024:
            raise RuntimeError(f'Oversized release file at {name}')
        else:
          raise RuntimeError(f'Unsupported Git mode {mode} at {name}')
        files.add(name)
      if objects.wait() != 0:
        raise RuntimeError(f'Cannot export {repo}')


def build(dest):
  dest = dest.resolve()
  if dest.is_relative_to(ROOT) or dest.exists():
    raise ValueError('Use a new destination outside the source tree')
  commit = rev(ROOT, 'HEAD')
  metadata = {'source': commit, 'channel': C3_BRANCH, 'submodules': {}, 'assets': {}, 'excluded_lfs': {}}
  files = set()
  dest.parent.mkdir(parents=True, exist_ok=True)
  with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
    stage = Path(tmp).resolve() / 'tree'
    stage.mkdir()
    copy_source(ROOT, commit, '', stage, metadata, files)
    if set(metadata['submodules']) != MODULES:
      raise ValueError('Incomplete input tree')
    for name, info in metadata['submodules'].items():
      copy_source(ROOT / name, info['commit'], name + '/', stage, metadata, files)
    if (stage / 'prebuilt').exists() or not (stage / 'launch_openpilot.sh').stat().st_mode & 0o111:
      raise RuntimeError('Missing executable launcher or unexpected prebuilt marker')
    git(stage, 'init', '-q', '-b', C3_BRANCH)
    git(stage, '-c', 'core.autocrlf=false', '-c', 'core.attributesFile=/dev/null', 'add', '--force', '--all')
    for name, info in metadata['submodules'].items():
      info['tree'] = git(stage, 'write-tree', '--prefix=' + name + '/').decode().strip()
    (stage / 'c3_release.json').write_text(json.dumps(metadata, sort_keys=True, indent=2) + '\n')
    git(stage, 'add', '--force', 'c3_release.json')
    tracked = {os.fsdecode(p) for p in git(stage, 'ls-files', '-z').split(b'\0') if p}
    if tracked != files | {'c3_release.json'}:
      raise RuntimeError('Release index does not match the pinned input set')
    subprocess.run([sys.executable, 'c3_third_party/check.py', '--require-models'], cwd=stage, check=True)
    name = git(ROOT, 'config', 'user.name').decode().strip()
    email = git(ROOT, 'config', 'user.email').decode().strip()
    git(stage, '-c', 'user.name=' + name, '-c', 'user.email=' + email, 'commit', '-q', '-m',
        f'Original comma three bench source from {commit}')
    if git(stage, 'submodule', 'status') or git(stage, 'status', '--porcelain'):
      raise RuntimeError('Unexpected gitlinks or uncommitted files')
    stage.rename(dest)
  print(f"Built {rev(dest, 'HEAD')} with {len(files)} inputs and {len(metadata['assets'])} verified assets at {dest}")


if __name__ == '__main__':
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument('destination', type=Path)
  build(parser.parse_args().destination)
