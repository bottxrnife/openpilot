"""Exercise the C3 bootstrap's offline checks without a device, Git, LFS or pip."""
import hashlib
import json
from pathlib import Path
import shutil
import tomllib

import pytest

from c3_third_party import check


@pytest.fixture
def checkout(tmp_path, monkeypatch):
  root = Path(__file__).resolve().parents[1]
  monkeypatch.chdir(tmp_path)
  for path in (check.RUNTIME, check.BUILD, Path('uv.lock')):
    path.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(root / path, path)
  models = Path('openpilot/selfdrive/modeld/models')
  models.mkdir(parents=True)
  for name in check.MODELS:
    data = f'local test model {name}'.encode()
    (models / name).write_bytes(data)
    monkeypatch.setitem(check.MODELS, name, hashlib.sha256(data).hexdigest())
  return models


@pytest.fixture
def release(checkout):
  check.RELEASE.write_text(json.dumps({'source': 'synthetic'}))
  for name in check.RELEASE_SOURCES:
    path = Path(name)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text('source')
  return checkout


def test_release_without_git(release):
  assert not Path('.git').exists()
  check.main(require_models=True)


def test_source_allows_pointers_only_for_desktop_checks(checkout, capsys):
  name = 'driving_supercombo.onnx'
  (checkout / name).write_text(f'version https://git-lfs.github.com/spec/v1\noid sha256:{check.MODELS[name]}\nsize 69699274\n')
  check.main(require_models=False)
  assert 'is an LFS pointer' in capsys.readouterr().out
  with pytest.raises(SystemExit, match='Check the LFS download'):
    check.main(require_models=True)


@pytest.mark.parametrize('name', check.MODELS)
def test_release_rejects_corrupt_model_even_on_desktop(release, name):
  (release / name).write_bytes(b'corrupt')
  with pytest.raises(SystemExit, match=name):
    check.main(require_models=False)


@pytest.mark.parametrize('name', ['.gitattributes', '.gitmodules'])
def test_reject_mixed_checkout(release, name):
  Path(name).touch()
  with pytest.raises(SystemExit, match='Mixed C3 release'):
    check.main(require_models=True)


@pytest.mark.parametrize('name', check.RELEASE_SOURCES)
def test_release_needs_bundled_sources(release, name):
  Path(name).unlink()
  with pytest.raises(SystemExit, match='Incomplete C3 release'):
    check.main(require_models=True)


@pytest.mark.parametrize('data', ['{', '{}', '[]'])
def test_reject_invalid_release_metadata(release, data):
  check.RELEASE.write_text(data)
  with pytest.raises(SystemExit, match='c3_release.json'):
    check.main(require_models=True)


@pytest.mark.parametrize('name', ['libusb1', 'libusb-package'])
def test_preserve_agnos_usb_binding(checkout, name):
  packages = tomllib.loads(Path('uv.lock').read_text())['package']
  package = next(p for p in packages if p['name'] == name)
  wheel = next(w for w in package['wheels'] if 'manylinux' in w['url'] and 'aarch64' in w['url'] or w['url'].endswith('none-any.whl'))
  with check.RUNTIME.open('a') as stream:
    stream.write(f"{name}=={package['version']} --hash={wheel['hash']}\n")
  with pytest.raises(SystemExit, match='AGNOS libusb1'):
    check.main(require_models=True)


def test_stale_wheel_hash(checkout):
  check.BUILD.write_text(check.BUILD.read_text().replace('sha256:', 'sha256:0'))
  with pytest.raises(SystemExit, match='Invalid or stale C3 wheel'):
    check.main(require_models=True)
