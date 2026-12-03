# PeaLang GA evidence handoff

Current release: 5.42.0. Phase 141 maintains the handoff boundary
between deterministic gates and real external evidence. The gates validate
evidence shape and fail closed; they do not produce evidence.

## Required retained evidence

- Full pytest report and 12-cell OS/Python matrix from `os-python-matrix.yml`.
- Java 17/21 and Node 20/22/24 reports from `java-node-matrix.yml`.
- Bandit, pip-audit, Semgrep, Trivy, and secret-scan reports.
- Wheel, sdist, container, SBOM, provenance, signature, and reproducibility
  records; clean/offline install, upgrade, and rollback drill records.
- Manual third-party license review, live integration results, independent
  security review and threat model, multi-hour soak/load report.
- Named release, security, and operations approvals with signatures.

## Validators to run

```bash
pea ci-evidence . --check --fail-on-incomplete
pea artifact-attestation . --check --fail-on-incomplete
pea license-review . --check --fail-on-incomplete
pea live-integration . --check --fail-on-incomplete
pea security-soak . --check --fail-on-incomplete
pea support-operations . --check --fail-on-incomplete
pea stable-declaration . --check --fail-on-incomplete
```

Strict validation fails closed on zero discovery: an empty evidence root reports
`no-evidence` and `FAIL` instead of a vacuous `PASS`.

## Historical library-only gates

These modules are historical library APIs with no standalone discovery. The
`python -m` invocations below exit `NO-GO`; they are retained as doc pins, not
as validators that can produce GA evidence. The seven Wave 8 capability modules
also exit `NO-GO`/`FAIL` when invoked directly; use the CLI validators above.

```bash
python -m pealang.final_release_gate_v099
python -m pealang.pre_v1_evidence_v0992
python -m pealang.ci_evidence
python -m pealang.artifact_attestation
python -m pealang.license_review
python -m pealang.live_integration
python -m pealang.security_soak
python -m pealang.support_operations
python -m pealang.stable_declaration
```

Use `final_go_no_go()`, `pre_v1_gate()`, and the capability `*_gate()` functions
with explicit genuine evidence and named approvals when the dossier is complete.

All nine direct module invocations emit a common fail-closed JSON contract:
`version`, `target`, `decision: NO-GO`, `gate: FAIL`, a non-empty `reason`, and
an empty `approvals` list. This contract is documentation only; it does not
create evidence or replace named approvals.

These invocations are documentation pins only. They are not registered as CLI
commands or flags; the CLI `info` surface retains only the validator commands
above. Do not add a CLI alias for a historical gate module.

Status remains **NO-GO** until genuine evidence is retained. Do not create
synthetic PASS records; synthetic fixtures in tests validate gate logic only.

## Retained CI report contract

Wave 10, Wave 11, and Wave 12 workflows retain `pytest-report.xml`, `baseline.json`,
`perf_report.json`, `conformance_report.json`, Java `surefire-reports`,
`typescript-report.txt`, `react-report.txt`, `browser-report.txt`,
`bandit.json`, `pip-audit.json`, `semgrep.sarif`, `trivy.sarif`, and
`secrets.json`. The performance baseline is produced by the pinned
`v5.41.0` `perf-baseline` job and only consumed by the compare job. Node
installs are lockfile-backed with `npm ci`. These are genuine CI artifacts,
never synthetic PASS records. Manual evidence and named approvals are still
required.
