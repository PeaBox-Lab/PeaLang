import json
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).parents[1]
SCRIPTS = ROOT / 'scripts'
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import verify_clean_install as evidence  # noqa: E402

VERSION = '5.40.0'
WHEEL = ROOT / 'dist' / f'pealang-{VERSION}-py3-none-any.whl'


def read(relative: str) -> str:
    return (ROOT / relative).read_text(encoding='utf-8')


def test_harness_records_real_commands_and_refuses_fake_help():
    source = read('scripts/verify_clean_install.py')
    for marker in (
        "'-m', 'venv'",
        "'-m', 'pip', 'install'",
        "'-m', 'pealang.cli', '--help'",
        'pealang.cli', 'doctor',
        'console_script',
        'ga_status', 'NO-GO',
        "never synthesizes PASS results",
    ):
        assert marker in source, marker

    help_record = {'returncode': 0, 'stdout': f'PeaLang {VERSION}\npea run FILE\n'}
    assert evidence.check_help(help_record)
    assert not evidence.check_help({'returncode': 0, 'stdout': 'unrelated'})
    assert evidence.check_hello({
        'returncode': 0,
        'stdout': 'Hello from PeaLang!\nx + 1 = 6\n',
    })
    assert evidence.excerpt('x' * 9000).endswith('... truncated 5000 characters ...\n')

    good_doctor = {
        'returncode': 0,
        'stdout': json.dumps({
            'pealang': VERSION,
            'optional_dependencies': {'cryptography': '50.0.0'},
        }),
    }
    assert evidence.check_doctor(good_doctor)[0] is True
    bad_doctor = {
        'returncode': 0,
        'stdout': json.dumps({
            'pealang': VERSION,
            'optional_dependencies': {'cryptography': 'missing'},
        }),
    }
    assert evidence.check_doctor(bad_doctor)[0] is False


def test_tracked_wheel_matches_current_cli_help_behavior():
    assert WHEEL.is_file()
    with zipfile.ZipFile(WHEEL) as archive:
        cli = archive.read('pealang/cli.py').decode('utf-8')
    assert "if argv[0] in ('--help','-h')" in cli


def test_retained_evidence_is_genuine_and_scoped():
    directory = ROOT / 'release-evidence' / '1.0' / 'install'
    files = sorted(directory.glob(f'CLEAN_INSTALL_{VERSION}_*.json'))
    assert files
    for path in files:
        payload = json.loads(path.read_text(encoding='utf-8'))
        assert payload['format'] == 'pealang-clean-install-evidence-v1'
        assert payload['version'] == VERSION
        assert payload['status'] == 'PASS'
        assert payload['ga_status'] == 'NO-GO'
        assert 'not a public-index or clean-machine claim' in payload['scope']
        assert payload['artifact']['name'] == WHEEL.name
        assert payload['artifact']['sha256'] == evidence.sha256(WHEEL)
        assert all(payload['checks'].values())
        assert set(payload['commands']) == {
            'venv', 'pip_install', 'module_help', 'console_script',
            'pe_alias', 'doctor', 'hello_program',
        }
        assert payload['checks']['pe_alias'] is True
        assert payload['doctor_report']['pealang'] == VERSION


def test_ci_repeats_install_evidence_across_os_and_python():
    workflow = read('.github/workflows/clean-install.yml')
    for marker in (
        'ubuntu-latest',
        'windows-latest',
        'macos-latest',
        "'3.10'",
        "'3.12'",
        'python scripts/verify_clean_install.py --python python --output clean-install-evidence.json',
        'path: clean-install-evidence.json',
    ):
        assert marker in workflow, marker


def test_docs_and_roadmap_scope_r2c_correctly():
    roadmap = read('docs/ONE_LANGUAGE_ROADMAP.md')
    assert 'R2c - Isolated clean-install evidence (done here)' in roadmap
    assert 'refresh the tracked\nwheel so it matches current source' in roadmap
    assert 'not a public-index or clean-machine\nclaim' in roadmap

    guide = read('docs/CLEAN_INSTALL_EVIDENCE.md')
    for marker in (
        'python scripts/verify_clean_install.py',
        'ga_status` is always `NO-GO',
        'does **not** prove installation from a\npublic index',
    ):
        assert marker in guide, marker

    install_readme = read('release-evidence/1.0/install/README.md')
    assert 'Do not create synthetic PASS results' in install_readme
    assert 'do not claim public-index installation or a clean machine' in install_readme


def test_release_metadata_still_unchanged():
    manifest = json.loads(read('RELEASE_MANIFEST.json'))
    assert manifest['version'] == VERSION
    assert manifest['status'] == 'PASS'
