import json
import subprocess
import sys
from pathlib import Path

import pealang

ROOT = Path(__file__).parents[1]
VERSION = pealang.__version__


def test_roadmap_defines_simple_one_language_program():
    text = (ROOT / 'docs/ONE_LANGUAGE_ROADMAP.md').read_text(encoding='utf-8')
    assert text.startswith('# One-language roadmap')
    for phase in range(1, 13):
        assert f'### R{phase} ' in text, phase
    assert 'One install' in text and 'One run' in text
    assert 'one run command' in text
    assert 'core unfreeze decision' in text
    assert 'NO-GO' in text
    assert 'No synthetic PASS records' in text


def test_cli_help_is_a_single_runnable_command():
    for flag in ('--help', '-h'):
        result = subprocess.run([sys.executable, '-m', 'pealang.cli', flag],
                                capture_output=True, text=True, cwd=str(ROOT))
        assert result.returncode == 0, (flag, result.stderr)
        assert f'PeaLang {VERSION}' in result.stdout
        assert 'usage: pea <command> [args]' in result.stdout
        assert 'pea run FILE' in result.stdout
        assert 'ONE_LANGUAGE_ROADMAP.md' in result.stdout


def test_container_build_uses_the_tracked_wheel():
    container = (ROOT / 'Containerfile').read_text(encoding='utf-8')
    wheel = f'dist/pealang-{VERSION}-py3-none-any.whl'
    assert f'COPY {wheel} /tmp/pealang.whl' in container
    assert (ROOT / wheel).is_file()
    assert f'version="{VERSION}"' in container


def test_install_docs_point_at_the_current_release():
    readme = (ROOT / 'README.md').read_text(encoding='utf-8')
    install_section = readme.split('## Installation', 1)[1].split(
        '## Your First PeaLang Program', 1)[0]
    assert f'pip install dist/pealang-{VERSION}-py3-none-any.whl' in install_section
    assert 'pealang-0.99.6-py3-none-any.whl' not in install_section
    assert 'docs/ONE_LANGUAGE_ROADMAP.md' in readme

    guide = (ROOT / 'docs/GETTING_STARTED.md').read_text(encoding='utf-8')
    assert 'pea cheatsheet' not in guide
    assert 'pea help' in guide


def test_hello_program_runs_from_the_documented_command():
    result = subprocess.run(
        [sys.executable, '-m', 'pealang.cli', 'run',
         'examples/getting_started/hello.pea'],
        capture_output=True, text=True, cwd=str(ROOT))
    assert result.returncode == 0, (result.stdout, result.stderr)
    assert 'Hello from PeaLang!' in result.stdout
    assert 'x + 1 = 6' in result.stdout


def test_release_metadata_still_unchanged():
    manifest = json.loads(
        (ROOT / 'RELEASE_MANIFEST.json').read_text(encoding='utf-8'))
    assert manifest['version'] == VERSION
    assert manifest['status'] == 'PASS'
