"""Static release boundary: no models, provider calls or deploy credentials."""
from hashlib import sha256
import json
from pathlib import Path
import shutil
import subprocess

import pytest

from scripts.release import package_local


ROOT = Path(__file__).resolve().parents[1]
SOURCES = (
    'src/campusai/ui/pages/admissions.html',
    'src/campusai/ui/styles/admissions.css',
    'src/campusai/ui/scripts/admissions.js',
)
BUILDER = 'scripts/release/build_uet_frontend.mjs'


@pytest.fixture
def checkout(tmp_path):
    if not shutil.which('node'):
        pytest.skip('Node required; installed in CI')
    for name in (*SOURCES, BUILDER):
        target = tmp_path / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / name, target)
    return tmp_path


def build(root, origin='https://api.fixture.invalid', output='dist'):
    return subprocess.run(['node', BUILDER, '--api-origin', origin, '--output', str(output)],
        cwd=root, text=True, encoding='utf-8', capture_output=True, timeout=15)


def test_build_contains_only_existing_ui_and_exact_origin(checkout):
    result = build(checkout)
    assert result.returncode == 0, result.stderr
    output = checkout / 'dist'
    assert sorted(p.relative_to(output).as_posix() for p in output.rglob('*') if p.is_file()) == [
        'index.html', 'uet-assets/admissions.css', 'uet-assets/admissions.js']
    html = (output / 'index.html').read_text(encoding='utf-8')
    assert 'data-api-origin="https://api.fixture.invalid"' in html
    assert "connect-src 'self' https://api.fixture.invalid;" in html
    manifest = json.loads((checkout / 'dist.build.json').read_text())
    assert not manifest['deployed'] and not manifest['inference_verified']
    for name, entry in manifest['files'].items():
        assert sha256((output / name).read_bytes()).hexdigest() == entry['sha256']
        assert sha256((checkout / entry['source']).read_bytes()).hexdigest() == entry['source_sha256']
        if name != 'index.html':
            assert (output / name).read_bytes() == (checkout / entry['source']).read_bytes()
    assert build(checkout, output='second').returncode == 0
    assert (checkout / 'second.build.json').read_bytes() == (checkout / 'dist.build.json').read_bytes()


@pytest.mark.parametrize('origin', ['', 'http://api.fixture.invalid', 'https://api.fixture.invalid/',
    'https://user:password@api.fixture.invalid', 'https://api.fixture.invalid/path',
    'https://api.fixture.invalid?x=1', 'https://api.fixture.invalid#fragment',
    'https://API.fixture.invalid', "https://bad'host.fixture.invalid", 'https://bad;host.fixture.invalid'])
def test_invalid_origins_fail_before_writing(checkout, origin):
    assert build(checkout, origin).returncode != 0
    assert not (checkout / 'dist').exists()
    assert not (checkout / 'dist.build.json').exists()


@pytest.mark.parametrize('collision', ['dist', 'dist.build.json'])
def test_existing_artifact_is_preserved(checkout, collision):
    path = checkout / collision
    path.write_bytes(b'keep original artifact')
    assert build(checkout).returncode != 0
    assert path.read_bytes() == b'keep original artifact'
    if collision.endswith('.json'):
        assert not (checkout / 'dist').exists()


@pytest.mark.parametrize('output', ['.', '..', '../outside-fixture-build'])
def test_output_stays_inside_checkout(checkout, output):
    assert build(checkout, output=output).returncode != 0
    assert not (checkout.parent / 'outside-fixture-build').exists()


def test_symlink_cannot_redirect_build_outside_checkout(checkout):
    outside = checkout.parent / (checkout.name + '-external')
    outside.mkdir()
    try:
        (checkout / 'linked').symlink_to(outside, target_is_directory=True)
    except OSError:
        pytest.skip('Symlink creation unavailable for this local Windows account')
    assert build(checkout, output='linked/build').returncode != 0
    assert not list(outside.iterdir())


def test_source_bundle_selects_uet_entrypoints_and_excludes_state():
    required = {BUILDER, 'compose.uet.yaml', 'compose.uet.public.yaml', 'vercel.json',
        'configs/uet_index_release.json', 'scripts/operations/serve_uet.py',
        'scripts/operations/uet_public.py', 'scripts/operations/serve_uet_public.py',
        'docs/UET_PUBLIC_RUNTIME.md'}
    assert required <= package_local.EXACT
    assert all(package_local.selected(name) for name in required)
    assert not any(package_local.selected(name) for name in (
        '.env', '.local_artifacts/results.json', 'data/uet/dense.json', 'models/encoder.bin'))
