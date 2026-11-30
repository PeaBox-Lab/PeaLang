"""Run a real isolated install of the tracked wheel and retain evidence.

This creates a fresh virtual environment, installs the wheel, then exercises the
module CLI, the installed console script, `pea doctor`, and a real program. It
records actual commands and outputs; it never synthesizes PASS results.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from pealang import __version__ as VERSION  # noqa: E402

MAX_EXCERPT = 4000


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, 'rb') as handle:
        for block in iter(lambda: handle.read(65536), b''):
            digest.update(block)
    return digest.hexdigest()


def excerpt(text: str, limit: int = MAX_EXCERPT) -> str:
    if len(text) <= limit:
        return text
    return text[:limit] + f'\n... truncated {len(text) - limit} characters ...\n'


def scrub(value, work: Path):
    """Replace machine-specific paths in retained evidence."""
    replacements = ((str(ROOT), '<repo>'), (str(work), '<work>'))
    if isinstance(value, str):
        for original, replacement in replacements:
            value = value.replace(original, replacement)
        return value
    if isinstance(value, list):
        return [scrub(item, work) for item in value]
    if isinstance(value, dict):
        return {key: scrub(item, work) for key, item in value.items()}
    return value


def run_command(argv, work: Path, cwd: Path = ROOT) -> dict:
    args = [str(arg) for arg in argv]
    try:
        result = subprocess.run(args, cwd=str(cwd), capture_output=True,
                                text=True, check=False)
        return {
            'argv': scrub(args, work),
            'returncode': result.returncode,
            'stdout': excerpt(scrub(result.stdout, work)),
            'stderr': excerpt(scrub(result.stderr, work)),
        }
    except OSError as exc:
        return {
            'argv': scrub(args, work),
            'returncode': 127,
            'stdout': '',
            'stderr': excerpt(str(exc)),
        }


def check_help(record: dict, version: str = VERSION) -> bool:
    return (record['returncode'] == 0 and
            f'PeaLang {version}' in record['stdout'] and
            'pea run FILE' in record['stdout'])


def check_hello(record: dict) -> bool:
    return (record['returncode'] == 0 and
            'Hello from PeaLang!' in record['stdout'] and
            'x + 1 = 6' in record['stdout'])


def parse_doctor(record: dict) -> dict | None:
    try:
        payload = json.loads(record['stdout'])
    except (TypeError, ValueError):
        return None
    return payload if isinstance(payload, dict) else None


def check_doctor(record: dict, version: str = VERSION) -> tuple[bool, dict | None]:
    report = parse_doctor(record)
    if report is None or record['returncode'] != 0:
        return False, report
    dependencies = report.get('optional_dependencies') or {}
    ok = (report.get('pealang') == version and
          not report.get('pealang_error') and
          dependencies.get('cryptography') not in (None, 'missing'))
    return ok, report


def default_output() -> Path:
    name = f'CLEAN_INSTALL_{VERSION}_{platform.system().upper()}.json'
    return ROOT / 'release-evidence' / '1.0' / 'install' / name


def default_wheel() -> Path:
    return ROOT / 'dist' / f'pealang-{VERSION}-py3-none-any.whl'


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog='verify_clean_install')
    parser.add_argument('--wheel', default=str(default_wheel()))
    parser.add_argument('--python', default=sys.executable)
    parser.add_argument('--output', default=str(default_output()))
    parser.add_argument('--workdir')
    parser.add_argument('--keep-workdir', action='store_true')
    args = parser.parse_args(argv)

    wheel = Path(args.wheel).resolve()
    if not wheel.is_file():
        raise SystemExit(f'wheel not found: {wheel}')
    if wheel.name != f'pealang-{VERSION}-py3-none-any.whl':
        raise SystemExit(f'unexpected wheel name: {wheel.name}')

    if args.workdir:
        work = Path(args.workdir).resolve()
        work.mkdir(parents=True, exist_ok=True)
        temporary = False
    else:
        work = Path(tempfile.mkdtemp(prefix='pealang-clean-install-'))
        temporary = True

    try:
        venv = work / 'venv'
        venv_record = run_command([args.python, '-m', 'venv', str(venv)], work)
        venv_python = venv / ('Scripts/python.exe' if os.name == 'nt'
                              else 'bin/python')
        console = venv / ('Scripts/pea.exe' if os.name == 'nt' else 'bin/pea')

        pip_record = run_command(
            [str(venv_python), '-m', 'pip', 'install',
             '--disable-pip-version-check', str(wheel)], work)
        help_record = run_command(
            [str(venv_python), '-m', 'pealang.cli', '--help'], work)
        doctor_record = run_command(
            [str(venv_python), '-m', 'pealang.cli', 'doctor', str(ROOT)], work)
        hello_record = run_command(
            [str(venv_python), '-m', 'pealang.cli', 'run',
             'examples/getting_started/hello.pea'], work)
        if console.is_file():
            console_record = run_command([str(console), '--help'], work)
        else:
            console_record = {
                'argv': [scrub(str(console), work), '--help'],
                'returncode': 127,
                'stdout': '',
                'stderr': 'installed pea console script was not found',
            }
        alias = venv / ('Scripts/pe.exe' if os.name == 'nt' else 'bin/pe')
        if alias.is_file():
            alias_record = run_command([str(alias), '--help'], work)
        else:
            alias_record = {
                'argv': [scrub(str(alias), work), '--help'],
                'returncode': 127,
                'stdout': '',
                'stderr': 'installed pe console script was not found',
            }

        doctor_ok, doctor_report = check_doctor(doctor_record)
        checks = {
            'venv': (venv_record['returncode'] == 0 and venv_python.is_file()),
            'pip_install': pip_record['returncode'] == 0,
            'module_help': check_help(help_record),
            'console_script': check_help(console_record),
            'pe_alias': check_help(alias_record),
            'doctor': doctor_ok,
            'hello_program': check_hello(hello_record),
        }
        evidence = {
            'format': 'pealang-clean-install-evidence-v1',
            'version': VERSION,
            'status': 'PASS' if all(checks.values()) else 'FAIL',
            'ga_status': 'NO-GO',
            'created_utc': datetime.now(timezone.utc).isoformat(),
            'scope': ('isolated virtual environment on this machine; not a '
                      'public-index or clean-machine claim'),
            'artifact': {
                'name': wheel.name,
                'sha256': sha256(wheel),
            },
            'environment': {
                'host_python': sys.version,
                'host_executable': scrub(sys.executable, work),
                'requested_python': scrub(str(args.python), work),
                'platform': platform.platform(),
                'runner': os.environ.get('GITHUB_ACTIONS', 'local'),
                'github_run': os.environ.get('GITHUB_RUN_ID', ''),
            },
            'checks': checks,
            'commands': {
                'venv': venv_record,
                'pip_install': pip_record,
                'module_help': help_record,
                'console_script': console_record,
                'pe_alias': alias_record,
                'doctor': doctor_record,
                'hello_program': hello_record,
            },
            'doctor_report': scrub(doctor_report or {}, work),
        }
        output = Path(args.output).resolve()
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json.dumps(evidence, indent=2, sort_keys=True) + '\n',
                          encoding='utf-8')
        print(output)
        return 0 if evidence['status'] == 'PASS' else 1
    finally:
        if temporary and not args.keep_workdir:
            shutil.rmtree(work, ignore_errors=True)


if __name__ == '__main__':
    raise SystemExit(main())
