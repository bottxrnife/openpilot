"""Read-only, network-free checks for the original comma three's additional wheels and models."""
import hashlib
from pathlib import Path
import sys
import tomllib

RUNTIME = Path('c3_third_party/requirements-c3.txt')
BUILD = Path('c3_build_deps/requirements-build.txt')
MODELS = {
  'driving_supercombo.onnx': '586696c9557db8523c1bf47d21e6dcb6bfd7a6076eab39e550dbaa21cf80840c',
  'dmonitoring_model.onnx': '107163fb8f7846310db4e4b1a2354dd9cd19ef707647463225c8049c3b5c2af0',
}


def check_wheels(manifest: Path, locked: dict) -> set[str]:
  names = set()
  for line in manifest.read_text().splitlines():
    if not line or line.startswith('#'):
      continue
    pin, *hashes = line.split()
    name, version = pin.split('==')
    package = locked[name]
    allowed = {'--hash=' + w['hash'] for w in package['wheels']
               if w['url'].endswith('none-any.whl') or ('manylinux' in w['url'] and w['url'].endswith('_aarch64.whl')
               and any(tag in w['url'] for tag in ('-py3-none-', '-cp312-', '-abi3-')))}
    if name in names or version != package['version'] or not hashes or not set(hashes) <= allowed:
      raise SystemExit(f'Invalid or stale C3 wheel in {manifest}: {pin}')
    names.add(name)
  return names


def main(require_models: bool) -> None:
  locked = {p['name']: p for p in tomllib.loads(Path('uv.lock').read_text())['package']}
  runtime = check_wheels(RUNTIME, locked)
  build = check_wheels(BUILD, locked)
  native = {'acados', 'capnproto', 'eigen', 'ffmpeg', 'gcc-arm-none-eabi', 'json11', 'libusb', 'ncurses', 'raylib', 'zstd'}
  required = {'comma-deps-' + name for name in native} | {'nanobind', 'scons', 'jeepney', 'pycapnp', 'libdatachannel-py'}
  if missing := required - runtime:
    raise SystemExit(f'Missing C3 runtime wheels: {sorted(missing)}')
  if 'cython' not in build or build & runtime:
    raise SystemExit('C3 build wheels need Cython and must be separate from the runtime wheels')
  print(f'C3 manifests match uv.lock ({len(runtime)} runtime, {len(build)} build).')

  for name, expected in MODELS.items():
    path = Path('openpilot/selfdrive/modeld/models') / name
    with path.open('rb') as model:
      if not require_models and path.stat().st_size < 1024 and f'oid sha256:{expected}'.encode() in path.read_bytes().splitlines():
        print(f'{name} is an LFS pointer. Model contents have not been checked.')
      elif hashlib.file_digest(model, 'sha256').hexdigest() != expected:
        raise SystemExit(f'Check the LFS download for {path}.')
      else:
        print(f'{name} SHA-256 verified.')


if __name__ == '__main__':
  main('--require-models' in sys.argv[1:])
