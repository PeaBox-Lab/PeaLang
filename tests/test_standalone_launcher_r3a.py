import os
import subprocess
import sys
from pathlib import Path

import pytest

import pealang

ROOT = Path(__file__).parents[1]
VERSION = pealang.__version__
EXECUTABLE = ROOT / 'build' / 'standalone' / (
    'pea.exe' if os.name == 'nt' else 'pea')


def test_builder_is_reproducible_and_pinned():
    builder = (ROOT / 'scripts/build_standalone.py').read_text(encoding='utf-8')
    entry = (ROOT / 'scripts/pea_standalone.py').read_text(encoding='utf-8')
    assert 'sys.executable' in builder
    assert "'-m', 'PyInstaller'" in builder
    assert "'--onefile'" in builder
    assert "'--collect-all', 'pealang'" in builder
    assert "'--name', 'pea'" in builder
    assert "'pea.exe' if os.name == 'nt' else 'pea'" in builder
    assert 'from pealang.cli import main' in entry
    assert 'raise SystemExit(main())' in entry


def test_roadmap_separates_packaged_and_native_runtime():
    text = (ROOT / 'docs/ONE_LANGUAGE_ROADMAP.md').read_text(encoding='utf-8')
    assert 'R3a - Packaged launcher' in text
    assert 'R3b - Native standalone runtime (core unfreeze decision required)' in text
    assert 'python scripts/build_standalone.py' in text
    assert 'bundling Python' in text
    assert 'R1-R3a can proceed under the current freeze' in text
    assert 'R3b is the explicit unfreeze gate' in text


def test_standalone_guide_is_copy_pasteable():
    text = (ROOT / 'docs/STANDALONE.md').read_text(encoding='utf-8')
    assert 'pip install PyInstaller==6.11.1' in text
    assert 'python scripts/build_standalone.py' in text
    assert 'pea.exe --help' in text
    assert './build/standalone/pea --help' in text
    assert 'does **not** change the frozen language core' in text
    assert 'R3b' in text


def test_ci_workflow_builds_and_smoke_tests_launcher():
    workflow = (ROOT / '.github/workflows/standalone-build.yml').read_text(
        encoding='utf-8')
    assert 'PyInstaller==6.11.1' in workflow
    assert 'python scripts/build_standalone.py' in workflow
    assert 'ubuntu-latest' in workflow
    assert 'windows-latest' in workflow
    assert 'macos-latest' in workflow
    assert 'build/standalone/pea*' in workflow
    assert 'pea.exe --help' in workflow
    assert './build/standalone/pea --help' in workflow


@pytest.mark.skipif(not EXECUTABLE.is_file(),
                    reason='run scripts/build_standalone.py to build the launcher')
def test_built_launcher_runs_real_program():
    result = subprocess.run([str(EXECUTABLE), '--help'],
                            capture_output=True, text=True, cwd=str(ROOT))
    assert result.returncode == 0, (result.stdout, result.stderr)
    assert f'PeaLang {VERSION}' in result.stdout
    assert 'pea run FILE' in result.stdout

    result = subprocess.run(
        [str(EXECUTABLE), 'run', 'examples/getting_started/hello.pea'],
        capture_output=True, text=True, cwd=str(ROOT))
    assert result.returncode == 0, (result.stdout, result.stderr)
    assert 'Hello from PeaLang!' in result.stdout
    assert 'x + 1 = 6' in result.stdout


def test_release_metadata_still_unchanged():
    import json
    manifest = json.loads(
        (ROOT / 'RELEASE_MANIFEST.json').read_text(encoding='utf-8'))
    assert manifest['version'] == VERSION
    assert manifest['status'] == 'PASS'
