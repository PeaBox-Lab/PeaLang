"""Run the seven capability gates strictly and assemble an honest GA dossier.

Every capability check is recomputed from manifests discovered in the tree. A
strict profile fails closed on zero discovery or drift. Evidence entries are
marked verified only when the retained file still matches its recorded digest;
external claims (scanner clean, live integration success, human approval) must
be supplied in a dossier and are never invented here.
"""
from __future__ import annotations

import argparse
import dataclasses
import hashlib
import importlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from pealang import __version__ as VERSION  # noqa: E402
from pealang.final_release_gate_v099 import final_go_no_go  # noqa: E402
from pealang.pre_v1_evidence_v0992 import (  # noqa: E402
    Evidence, evidence_inventory, pre_v1_gate,
)

FORMAT = 'pealang-operational-ga-decision-v1'
NOT_SUPPLIED = {'passed': False, 'reason': 'genuine dossier section not supplied'}

CAPABILITIES = (
    ('ci_evidence', 'CIEvidenceProfileV2', 'plan_ci_evidence',
     'ci_evidence_report', 'ci_evidence_gate'),
    ('artifact_attestation', 'ArtifactAttestationProfileV2',
     'plan_artifact_attestation', 'artifact_attestation_report',
     'artifact_attestation_gate'),
    ('license_review', 'LicenseReviewProfileV2', 'plan_license_review',
     'license_review_report', 'license_review_gate'),
    ('live_integration', 'LiveIntegrationProfileV2', 'plan_live_integration',
     'live_integration_report', 'live_integration_gate'),
    ('security_soak', 'SecuritySoakProfileV2', 'plan_security_soak',
     'security_soak_report', 'security_soak_gate'),
    ('support_operations', 'SupportOperationsProfileV2',
     'plan_support_operations', 'support_operations_report',
     'support_operations_gate'),
    ('stable_declaration', 'StableDeclarationProfileV2',
     'plan_stable_declaration', 'stable_declaration_report',
     'stable_declaration_gate'),
)


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open('rb') as handle:
        for block in iter(lambda: handle.read(65536), b''):
            digest.update(block)
    return digest.hexdigest()


def _strict_profile(module, profile_name):
    default = getattr(module, profile_name)()
    changes = {'fail_on_incomplete': True}
    names = {field.name for field in dataclasses.fields(default)}
    if 'current_version' in names:
        changes['current_version'] = VERSION
    return dataclasses.replace(default, **changes)


def _load_state(module, capability: str, path: Path) -> dict[str, str]:
    loader = getattr(module, f'load_{capability}_state_v2', None)
    if loader is None or not path.is_file():
        return {}
    try:
        state = loader(path)
    except Exception:
        # A malformed state is treated as no baseline. Strict checks then mark
        # every manifest stale and fail closed.
        return {}
    return dict(state) if isinstance(state, dict) else {}


def _write_state(module, capability: str, root: Path, profile, plan,
                 path: Path) -> None:
    writer = getattr(module, f'write_{capability}_state_v2')
    writer(root, plan, path)


def run_capability(root: Path, spec, outdir: Path) -> dict:
    capability = spec[0]
    module = importlib.import_module(f'pealang.{capability}')
    profile = _strict_profile(module, spec[1])
    state_path = outdir / f'{capability}.state.json'
    state = _load_state(module, capability, state_path)
    plan = getattr(module, spec[2])(root, profile, state)
    report = getattr(module, spec[3])([plan], profile)
    decision = dict(getattr(module, spec[4])(report))

    # Strict checks use the primary discovery count, never the report count.
    discovered = len(plan.apps)
    if discovered == 0 and profile.fail_on_incomplete:
        decision = {'gate': 'FAIL', 'issues': ['no-evidence']}

    report['discovered'] = discovered
    report['decision'] = decision
    report_path = outdir / f'{capability}-report.json'
    report_path.write_text(json.dumps(report, indent=2, default=str) + '\n',
                           encoding='utf-8')
    return {
        'capability': capability,
        'version': getattr(module, f'{capability.upper()}_VERSION', VERSION),
        'discovered': discovered,
        'gate': decision['gate'],
        'issues': decision.get('issues', []),
        'report': report_path.relative_to(ROOT).as_posix()
        if report_path.is_relative_to(ROOT) else str(report_path),
        'state': state_path.relative_to(ROOT).as_posix()
        if state_path.is_relative_to(ROOT) else str(state_path),
    }


def build_evidence(index_path: Path) -> dict:
    if not index_path.is_file():
        return evidence_inventory([])
    index = json.loads(index_path.read_text(encoding='utf-8'))
    items = []
    for entry in index.get('entries', []):
        source = ROOT / entry['source']
        intact = source.is_file() and _sha256(source) == entry.get('sha256')
        for binding in entry.get('bindings', []):
            items.append(Evidence(
                name=binding,
                source=entry['source'],
                sha256=entry['sha256'],
                verified=bool(intact),
            ))
    return evidence_inventory(items)


def check(root: Path, outdir: Path, index_path: Path, dossier: dict,
          write_state: bool = False) -> dict:
    outdir.mkdir(parents=True, exist_ok=True)
    checks = [run_capability(root, spec, outdir) for spec in CAPABILITIES]

    if write_state:
        for spec, previous in zip(CAPABILITIES, checks):
            capability = spec[0]
            module = importlib.import_module(f'pealang.{capability}')
            profile = _strict_profile(module, spec[1])
            plan = getattr(module, spec[2])(root, profile, {})
            _write_state(module, capability, root, profile, plan,
                         outdir / f'{capability}.state.json')
            # Recompute instead of forcing a PASS: invalid manifests, missing
            # evidence, and zero discovery still fail after a baseline write.
            refreshed = run_capability(root, spec, outdir)
            previous.update(refreshed)
            previous['baseline_established'] = previous['gate'] == 'PASS'

    evidence = build_evidence(index_path)
    approvals = dossier.get('approvals', {}) if isinstance(dossier, dict) else {}
    pre = pre_v1_gate(
        audit_closure=dossier.get('audit_closure', NOT_SUPPLIED),
        final_gate=dossier.get('final_gate', NOT_SUPPLIED),
        evidence=evidence,
        approvals=approvals,
    )
    final_sections = dossier.get('final_sections', {}) if isinstance(dossier, dict) else {}
    final = final_go_no_go(
        rehearsal98=final_sections.get('rehearsal98', NOT_SUPPLIED),
        closure=final_sections.get('closure', NOT_SUPPLIED),
        documentation=final_sections.get('documentation', NOT_SUPPLIED),
        artifacts=final_sections.get('artifacts', NOT_SUPPLIED),
        security=final_sections.get('security', NOT_SUPPLIED),
        compatibility=final_sections.get('compatibility', NOT_SUPPLIED),
        operations=final_sections.get('operations', NOT_SUPPLIED),
        approvals=approvals,
    )
    capability_pass = all(item['gate'] == 'PASS' for item in checks)
    decision = ('GO' if capability_pass and pre['passed'] and final['passed']
                else 'NO-GO')
    result = {
        'format': FORMAT,
        'version': VERSION,
        'created_utc': datetime.now(timezone.utc).isoformat(),
        'decision': decision,
        'ga_status': decision,
        'checks': checks,
        'evidence': evidence,
        'pre_v1': pre,
        'final': final,
        'note': ('capability gates validate manifest graphs and drift; '
                 'external claims and named approvals must be genuine'),
    }
    output = outdir / 'GA_DECISION.json'
    output.write_text(json.dumps(result, indent=2, sort_keys=True) + '\n',
                      encoding='utf-8')
    result['output'] = (output.relative_to(ROOT).as_posix()
                        if output.is_relative_to(ROOT) else str(output))
    return result


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog='check_operational_evidence')
    parser.add_argument('--root', default=str(ROOT))
    parser.add_argument('--outdir', default='reports/operational-evidence')
    parser.add_argument('--index', default='release-evidence/1.0/collected/EVIDENCE_INDEX.json')
    parser.add_argument('--dossier')
    parser.add_argument('--write-state', action='store_true')
    parser.add_argument('--strict', action='store_true')
    args = parser.parse_args(argv)

    dossier = {}
    if args.dossier:
        dossier = json.loads((ROOT / args.dossier).resolve().read_text(encoding='utf-8'))
    result = check(Path(args.root).resolve(), (ROOT / args.outdir).resolve(),
                   (ROOT / args.index).resolve(), dossier,
                   write_state=args.write_state)
    summary = {
        'decision': result['decision'],
        'capability_gates': {item['capability']: item['gate']
                             for item in result['checks']},
        'evidence_verified': result['evidence']['verified'],
        'evidence_required': result['evidence']['required'],
        'evidence_missing': result['evidence']['missing'],
        'output': result['output'],
    }
    print(json.dumps(summary, indent=2, sort_keys=True))
    if args.strict:
        failed = [item['capability'] for item in result['checks']
                  if item['gate'] != 'PASS']
        return 1 if failed or not result['evidence']['passed'] else 0
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
