import json
from pathlib import Path

import pealang
from pealang import host_bindings

ROOT = Path(__file__).parents[1]
VERSION = pealang.__version__


def _json(path):
    return json.loads((ROOT / path).read_text(encoding='utf-8'))


def test_runtime_manifest_and_active_metadata_are_aligned():
    assert VERSION == '5.28.0'
    manifest = _json('RELEASE_MANIFEST.json')
    assert manifest['version'] == VERSION
    assert manifest['previous_version'] == '5.27.0'
    assert manifest['release_line'] == f'tagged release v{VERSION}'
    pyproject = (ROOT / 'pyproject.toml').read_text(encoding='utf-8')
    assert f'version="{VERSION}"' in pyproject
    container = (ROOT / 'Containerfile').read_text(encoding='utf-8')
    assert f'COPY pealang-{VERSION}-py3-none-any.whl' in container
    assert f'image.version="{VERSION}"' in container
    package_info = (ROOT / 'pealang.egg-info/PKG-INFO').read_text(
        encoding='utf-8')
    assert f'Version: {VERSION}' in package_info
    assert 'Version: 0.99.6' not in package_info
    assert '**Version: 5.0.0** is the current tagged release' not in package_info


def test_tracked_sdk_metadata_matches_runtime_version():
    typescript = _json('typescript-sdk/package.json')
    browser = _json('browser-sdk/package.json')
    react = _json('react-sdk/package.json')
    assert typescript['version'] == VERSION
    assert browser['version'] == VERSION
    assert react['version'] == VERSION
    assert react['peerDependencies']['@pealang/client'] == VERSION
    for rel in ('typescript-sdk/package-lock.json',
                'react-sdk/package-lock.json'):
        lock = _json(rel)
        assert lock['packages']['']['version'] == VERSION
    pom = (ROOT / 'java-sdk/pom.xml').read_text(encoding='utf-8')
    assert f'<version>{VERSION}</version>' in pom
    cargo = (ROOT / 'rust-sdk/Cargo.toml').read_text(encoding='utf-8')
    assert f'version = "{VERSION}"' in cargo


def test_generated_sdk_manifests_use_runtime_version(tmp_path):
    node = host_bindings.scaffold_node_sdk(str(tmp_path / 'node'))
    assert _json_node(node['root'])['version'] == VERSION
    python = host_bindings.scaffold_python_sdk(str(tmp_path / 'python'))
    assert f'version = "{VERSION}"' in (
        Path(python['root']) / 'pyproject.toml').read_text(encoding='utf-8')
    browser = host_bindings.scaffold_browser_sdk(str(tmp_path / 'browser'))
    assert _json_node(browser['root'])['version'] == VERSION
    rust = host_bindings.scaffold_rust_sdk(str(tmp_path / 'rust'))
    assert f'version = "{VERSION}"' in (
        Path(rust['root']) / 'Cargo.toml').read_text(encoding='utf-8')
    php = host_bindings.scaffold_php_sdk(str(tmp_path / 'php'))
    assert f'"version": "{VERSION}"' in (
        Path(php['root']) / 'composer.json').read_text(encoding='utf-8')

    source = 'function add(a, b) { return a + b }'
    for language, rel, needle in (
        ('node', 'package.json', f'"version": "{VERSION}"'),
        ('python', 'pyproject.toml', f'version = "{VERSION}"'),
        ('rust', 'Cargo.toml', f'version = "{VERSION}"'),
        ('php', 'composer.json', f'"version": "{VERSION}"'),
    ):
        out = host_bindings.generate_sdk_from_source(
            source, language, str(tmp_path / f'generated-{language}'))
        text = (Path(out['root']) / rel).read_text(encoding='utf-8')
        assert needle in text, language


def _json_node(root):
    return json.loads((Path(root) / 'package.json').read_text(encoding='utf-8'))


def test_current_release_dist_artifacts_are_tracked():
    wheels = sorted((ROOT / 'dist').glob('pealang-*-py3-none-any.whl'))
    sdists = sorted((ROOT / 'dist').glob('pealang-*.tar.gz'))
    assert [item.name for item in wheels] == [
        f'pealang-{VERSION}-py3-none-any.whl']
    assert [item.name for item in sdists] == [f'pealang-{VERSION}.tar.gz']


def test_stale_current_release_claims_are_labelled_historical():
    readme = (ROOT / 'README.md').read_text(encoding='utf-8')
    assert f'**Version: {VERSION}**' in readme
    assert f'`{VERSION}` is the unified release identifier' in readme
    assert '**Version: 5.0.0** is the current tagged release' not in readme
    assert 'historical notes' in readme.lower()
    assert pealang.CERTIFIED_PACK_VERSION == '5.0.0'
