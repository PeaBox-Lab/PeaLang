import json
from pathlib import Path

ROOT = Path(__file__).parents[1]


def read(relative: str) -> str:
    return (ROOT / relative).read_text(encoding='utf-8')


def test_windows_start_script_sets_up_and_forwards_arguments():
    text = read('start.bat')
    for marker in (
        '@echo off',
        'py -3 -c',
        '.venv\\Scripts\\python.exe',
        '%PY% -m venv .venv',
        'dist\\pealang-*-py3-none-any.whl',
        'pip install --disable-pip-version-check -e .',
        '-m pealang.cli --help',
        'examples\\getting_started\\hello.pea',
        '-m pealang.cli %*',
    ):
        assert marker in text, marker


def test_posix_start_script_sets_up_and_forwards_arguments():
    text = read('start.sh')
    for marker in (
        '#!/usr/bin/env sh',
        'set -eu',
        'PYTHON="${PYTHON:-python3}"',
        '.venv/bin/python',
        '.venv/Scripts/python.exe',
        '"$PYTHON" -m venv .venv',
        "find dist -maxdepth 1 -type f -name 'pealang-*-py3-none-any.whl'",
        'pip install --disable-pip-version-check -e .',
        '-m pealang.cli --help',
        'examples/getting_started/hello.pea',
        'exec "$PY" -m pealang.cli "$@"',
    ):
        assert marker in text, marker


def test_docs_point_new_users_at_the_start_scripts():
    readme_install = read('README.md').split('## Installation', 1)[1].split(
        '## Your First PeaLang Program', 1)[0]
    assert 'start.bat' in readme_install
    assert './start.sh' in readme_install
    assert 'docs/LOCAL_START.md' in readme_install

    guide = read('docs/GETTING_STARTED.md')
    assert 'start.bat run examples\\getting_started\\hello.pea' in guide
    assert './start.sh run examples/getting_started/hello.pea' in guide
    assert 'docs/LOCAL_START.md' in guide

    local = read('docs/LOCAL_START.md')
    for marker in (
        'start.bat',
        './start.sh',
        'PYTHON=python3.11',
        '.venv\\Scripts\\activate.bat',
        '. .venv/bin/activate',
        'GA is still `NO-GO`',
    ):
        assert marker in local, marker


def test_roadmap_marks_r2b_as_distribution_convenience_only():
    roadmap = read('docs/ONE_LANGUAGE_ROADMAP.md')
    assert 'R2b - One-command local start (done here)' in roadmap
    assert 'No new CLI command or language surface is added' in roadmap
    assert 'start.bat run examples\\getting_started\\hello.pea' in roadmap
    assert './start.sh run examples/getting_started/hello.pea' in roadmap


def test_ci_smokes_both_start_scripts():
    workflow = read('.github/workflows/start-scripts.yml')
    for marker in (
        'ubuntu-latest',
        'windows-latest',
        'chmod +x start.sh',
        './start.sh --help',
        './start.sh run examples/getting_started/hello.pea',
        'start.bat --help',
        'start.bat run examples\\getting_started\\hello.pea',
    ):
        assert marker in workflow, marker


def test_release_provenance_excludes_local_virtualenvs():
    builder = read('scripts/build_release_bundle.py')
    assert "'.venv'" in builder
    assert "'node_modules'" in builder


def test_release_metadata_still_unchanged():
    manifest = json.loads(read('RELEASE_MANIFEST.json'))
    assert manifest['version'] == '5.46.0'
    assert manifest['status'] == 'PASS'
