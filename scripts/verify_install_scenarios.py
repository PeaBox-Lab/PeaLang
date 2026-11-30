"""Run real offline, upgrade, and rollback installs of genuine wheels.

Offline installation is executed for real from a populated wheelhouse. Upgrade
and rollback need a genuine earlier wheel supplied with ``--previous-wheel``;
without one they are reported BLOCKED, never PASS. Scenario evidence files are
written only when that scenario actually passes. No result is synthesized.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import re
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

FORMAT = 'pealang-install-scenarios-v1'
MAX_EXCERPT = 4000
WHEEL_RE = re.compile(r'^pealang-(\d+\.\d+\.\d+)-py3-none-any\.whl$')
SCOPE = ('real isolated-environment installs of the supplied wheels; '
         'not a public-index or physically clean-machine claim')
SCENARIO_FILES = {'offline': 'offline-install', 'upgrade': 'upgrade',
                  'rollback': 'rollback'}


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open('rb') as handle:
        for block in iter(lambda: handle.read(65536), b''):
            digest.update(block)
    return digest.hexdigest()


def scrub(value, work: Path):
    if isinstance(value, str):
        return value.replace(str(ROOT), '<repo>').replace(str(work), '<work>')
    if isinstance(value, list):
        return [scrub(item, work) for item in value]
    if isinstance(value, dict):
        return {key: scrub(item, work) for key, item in value.items()}
    return value


def run(argv, work: Path, cwd: Path = ROOT) -> dict:
    args = [str(item) for item in argv]
    try:
        result = subprocess.run(args, cwd=str(cwd), capture_output=True,
                                text=True, check=False)
        stdout, stderr, code = result.stdout, result.stderr, result.returncode
    except OSError as exc:
        stdout, stderr, code = '', str(exc), 127
    for name, text in (('stdout', stdout), ('stderr', stderr)):
        if len(text) > MAX_EXCERPT:
            text = (text[:MAX_EXCERPT]
                    + f'\n... truncated {len(text) - MAX_EXCERPT} characters ...\n')
        if name == 'stdout':
            stdout = text
        else:
            stderr = text
    return {'argv': scrub(args, work), 'returncode': code,
            'stdout': scrub(stdout, work), 'stderr': scrub(stderr, work)}


def venv_paths(venv: Path):
    return (venv / ('Scripts/python.exe' if os.name == 'nt' else 'bin/python'),
            venv / ('Scripts/pea.exe' if os.name == 'nt' else 'bin/pea'))


def make_venv(python: str, venv: Path, work: Path) -> dict:
    return run([python, '-m', 'venv', str(venv)], work, cwd=work)


def version_check(python_path: Path, expected: str, work: Path) -> dict:
    # Run outside the repository so the installed wheel is imported, not source.
    record = run([str(python_path), '-m', 'pealang.cli', '--version'],
                 work, cwd=work)
    record['expected'] = expected
    record['ok'] = (record['returncode'] == 0
                    and expected in record['stdout'])
    return record


def hello_check(python_path: Path, work: Path) -> dict:
    hello = (ROOT / 'examples/getting_started/hello.pea').resolve()
    record = run([str(python_path), '-m', 'pealang.cli', 'run', str(hello)],
                 work, cwd=work)
    record['ok'] = (record['returncode'] == 0
                    and 'Hello from PeaLang!' in record['stdout']
                    and 'x + 1 = 6' in record['stdout'])
    return record


def offline_scenario(wheel: Path, python: str, work: Path) -> dict:
    wheelhouse = work / 'wheelhouse'
    wheelhouse.mkdir(parents=True, exist_ok=True)
    download = run([sys.executable, '-m', 'pip', 'download',
                    '--disable-pip-version-check', '--dest', str(wheelhouse),
                    str(wheel)], work, cwd=work)
    venv = work / 'venv-offline'
    created = make_venv(python, venv, work)
    venv_python, _ = venv_paths(venv)
    install = run([str(venv_python), '-m', 'pip', 'install',
                   '--disable-pip-version-check', '--no-index',
                   '--find-links', str(wheelhouse),
                   f'pealang=={VERSION}'], work, cwd=work)
    version = version_check(venv_python, VERSION, work)
    hello = hello_check(venv_python, work)
    commands = {'download': download, 'venv': created, 'install': install,
                'version': version, 'hello': hello}
    steps = [download['returncode'] == 0, created['returncode'] == 0,
             install['returncode'] == 0, version['ok'], hello['ok']]
    return {'status': 'PASS' if all(steps) else 'FAIL', 'commands': commands}


def sequential_scenario(name: str, first: Path, second: Path, python: str,
                        work: Path) -> dict:
    first_version = WHEEL_RE.match(first.name)
    second_version = WHEEL_RE.match(second.name)
    if not first_version or not second_version:
        return {'status': 'BLOCKED',
                'reason': 'wheel names must be pealang-<version>-py3-none-any.whl'}
    venv = work / f'venv-{name}'
    created = make_venv(python, venv, work)
    venv_python, _ = venv_paths(venv)
    install_first = run([str(venv_python), '-m', 'pip', 'install',
                         '--disable-pip-version-check', str(first)],
                        work, cwd=work)
    check_first = version_check(venv_python, first_version.group(1), work)
    install_second = run([str(venv_python), '-m', 'pip', 'install',
                          '--disable-pip-version-check', str(second)],
                         work, cwd=work)
    check_second = version_check(venv_python, second_version.group(1), work)
    hello = hello_check(venv_python, work)
    commands = {'venv': created, 'install_first': install_first,
                'check_first': check_first, 'install_second': install_second,
                'check_second': check_second, 'hello': hello}
    steps = [created['returncode'] == 0, install_first['returncode'] == 0,
             check_first['ok'], install_second['returncode'] == 0,
             check_second['ok'], hello['ok']]
    return {'status': 'PASS' if all(steps) else 'FAIL', 'commands': commands}


def run_scenarios(wheel: Path, previous: Path | None, python: str,
                  work: Path) -> dict:
    scenarios = {'offline': offline_scenario(wheel, python, work)}
    if previous is None:
        for name in ('upgrade', 'rollback'):
            scenarios[name] = {
                'status': 'BLOCKED',
                'reason': ('no genuine earlier wheel supplied; use '
                           '--previous-wheel with a real release artifact'),
            }
    else:
        scenarios['upgrade'] = sequential_scenario(
            'upgrade', previous, wheel, python, work)
        scenarios['rollback'] = sequential_scenario(
            'rollback', wheel, previous, python, work)
    statuses = [item['status'] for item in scenarios.values()]
    overall = ('PASS' if all(item == 'PASS' for item in statuses)
               else 'FAIL' if 'FAIL' in statuses else 'BLOCKED')
    return {
        'format': FORMAT,
        'version': VERSION,
        'created_utc': datetime.now(timezone.utc).isoformat(),
        'status': overall,
        'ga_status': 'NO-GO',
        'scope': SCOPE,
        'environment': {'platform': platform.platform(),
                        'python': sys.version, 'host': scrub(sys.executable, work)},
        'artifacts': {
            'current': {'name': wheel.name, 'sha256': sha256(wheel)},
            'previous': ({'name': previous.name, 'sha256': sha256(previous)}
                         if previous else None),
        },
        'scenarios': scenarios,
    }


def write_scenario_evidence(evidence_dir: Path, name: str,
                            scenario: dict, report: dict, work: Path) -> str | None:
    """Retain a scenario file only when that scenario genuinely passed."""
    target = evidence_dir / f'{SCENARIO_FILES.get(name, name)}.json'
    if scenario.get('status') != 'PASS':
        target.unlink(missing_ok=True)
        return None
    payload = {
        'format': f'pealang-install-scenario-{name}-v1',
        'version': VERSION,
        'created_utc': report['created_utc'],
        'scenario': name,
        'status': 'PASS',
        'ga_status': 'NO-GO',
        'scope': SCOPE,
        'environment': report['environment'],
        'artifacts': report['artifacts'],
        'commands': scenario['commands'],
        'policy': 'real command output only; no synthetic PASS record',
    }
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(scrub(payload, work), indent=2,
                                 sort_keys=True) + '\n', encoding='utf-8')
    return target.relative_to(ROOT).as_posix() if target.is_relative_to(ROOT) else str(target)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog='verify_install_scenarios')
    parser.add_argument('--wheel', default=str(ROOT / 'dist' / f'pealang-{VERSION}-py3-none-any.whl'))
    parser.add_argument('--previous-wheel')
    parser.add_argument('--python', default=sys.executable)
    parser.add_argument('--output', default='reports/install-scenarios.json')
    parser.add_argument('--evidence-dir', default='release-evidence/1.0/install')
    parser.add_argument('--workdir')
    parser.add_argument('--keep-workdir', action='store_true')
    args = parser.parse_args(argv)

    wheel = Path(args.wheel).resolve()
    current = WHEEL_RE.match(wheel.name)
    if not wheel.is_file() or not current:
        print(f'invalid current wheel: {wheel}', file=sys.stderr)
        return 1
    if current.group(1) != VERSION:
        print(f'current wheel version {current.group(1)} != {VERSION}',
              file=sys.stderr)
        return 1
    previous = Path(args.previous_wheel).resolve() if args.previous_wheel else None
    if previous and (not previous.is_file() or not WHEEL_RE.match(previous.name)):
        print(f'invalid previous wheel: {previous}', file=sys.stderr)
        return 1

    if args.workdir:
        work = Path(args.workdir).resolve()
        work.mkdir(parents=True, exist_ok=True)
        temporary = False
    else:
        work = Path(tempfile.mkdtemp(prefix='pealang-install-scenarios-'))
        temporary = True
    try:
        result = run_scenarios(wheel, previous, args.python, work)
        evidence_dir = (ROOT / args.evidence_dir).resolve()
        written = [
            write_scenario_evidence(evidence_dir, name, scenario, result, work)
            for name, scenario in result['scenarios'].items()
        ]
        result['scenario_evidence'] = [item for item in written if item]
        output = (ROOT / args.output).resolve()
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json.dumps(scrub(result, work), indent=2,
                                     sort_keys=True) + '\n', encoding='utf-8')
        print(output)
        return 0 if result['status'] == 'PASS' else 1
    finally:
        if temporary and not args.keep_workdir:
            shutil.rmtree(work, ignore_errors=True)


if __name__ == '__main__':
    raise SystemExit(main())
