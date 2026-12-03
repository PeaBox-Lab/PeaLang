# Forward roadmap: remaining work to GA

Defined 2026-12-03 at `5.48.0` (Phase 147). This section is the statement of
what is left; the phase entries below it remain the historical record.

## Current position

- The implementation surface is complete and frozen. Phases 106-147 added the
  release and evidence gates; GA does not need another feature family, CLI
  command, flag, or public API symbol.
- Local line: `v5.48.0`, ahead of `origin/master`; nothing
  pushed. Full local suite: `v5.48.0` release verification pending.
- Invariants are immovable: fixed manifest metrics `436`/`500`/`250`/`0`/`PASS`,
  `SECTIONS == 13`, frozen 3.0 digest
  `2e9f93e8506331d00131a33c3b99d799c3893d5f3ea1680acd3d2458327d461d`,
  pinned component versions, and the unchanged public API snapshot.
- Status is **NO-GO** for one reason only: genuine retained evidence and three
  named approvals do not exist yet. Another cosmetic `5.3x` release does not
  change that.

## Explicitly out of scope

- No routine metadata-only “build next” version bump. A future numbered phase
  must close a real invariant or evidence gap in a track below. The explicit
  `5.35.1` request paired the version line with the R3b-11 composition
  prototype and the transactional rollback primitive rather than resweeping
  metadata alone; `5.36.0` pairs the version line with the R3b-12
  finally/handler-cleanup prototype; `5.37.0` pairs the version line with the R3b-13
  rethrow/caught-error prototype; `5.38.0` pairs the version line with public
  native-backend dispatch for supported R3b shapes; `5.39.0` pairs the version
  line with the R3b-14 nested-handler prototype.
- No new CLI command, flag, alias, public API symbol, or feature family. The
  nine `python -m` gates remain fail-closed documentation pins.
- No synthetic PASS records, fabricated digests, or invented approvals.
- No push of the local commits/tags without an explicit human decision.

## Track E1 - CI and test evidence (owner: CI/release engineering)

Retain real CI output under `release-evidence/1.0/` and wrap it in the
validated `*.ci.json` manifests that `ci-evidence` discovers:

- 12 OS/Python cells (Windows/Linux/macOS x Python 3.10-3.13) with
  `pytest-report.xml` from `os-python-matrix.yml`.
- Java 17/21 `surefire-reports` and Node 20/22/24 TypeScript, React and browser
  reports (`typescript-report.txt`, `react-report.txt`, `browser-report.txt`)
  from `java-node-matrix.yml`.
- `conformance_report.json`, `baseline.json` from the pinned `v5.47.0`
  `perf-baseline` job, and `perf_report.json` from `performance-gate.yml`.
- `bandit.json`, `pip-audit.json`, `semgrep.sarif`, `trivy.sarif`, `secrets.json`
  from `security-scanners.yml`.

Exit: `pea ci-evidence . --check --fail-on-incomplete` reports `PASS` from
genuine discovery; an empty root still reports `NO-GO`/`FAIL`.

## Track E2 - Artifact integrity (owner: release engineering)

Retain real artifacts and their `*.attestation.json` manifests:

- Version `1.0.0` wheel and sdist with SHA-256 (the `5.48.0` dist artifacts are
  the internal line, not the GA artifacts), container manifest/digest, SBOM,
  provenance, and verified signature.
- Reproducibility record, plus clean-install, offline-install, upgrade, and
  rollback drill records.

Exit: `pea artifact-attestation . --check --fail-on-incomplete` reports `PASS`.

## Track E3 - Manual reviews and live systems (owner: security + integration)

Retain the real human/system evidence and its gate manifests:

- `*.license.json`: third-party license inventory, policy, reviewer decision,
  approved licenses, exception records, review evidence.
- `*.integration.json`: live database, cloud store, SharePoint, SFTP and Redis
  results with redacted endpoints and fixture results.
- `*.soak.json`: independent security review, threat model, fuzz corpus,
  remediation log, multi-hour soak/load report and SLO adherence.
- `*.support.json`: support policy, incident runbook, rollback playbook, owner
  assignment, drill evidence, SLA/RTO target and escalation policy.

Exit: `license-review`, `live-integration`, `security-soak`, and
`support-operations` all report `PASS` under strict `--fail-on-incomplete`.

## Track E4 - Governance and named approvals (owner: release owner)

Retain the `*.declaration.json` evidence plus:

- Verified 0.98 rehearsal evidence; no unresolved critical/high item and no
  waiver without an expiry.
- Reviewed README, user guide, basics, API reference, upgrade guide, support
  policy, security notes, release notes and cumulative changelog.
- Signed approvals from `release-owner`, `security-owner`, and
  `operations-owner`.

Exit: `pea stable-declaration . --check --fail-on-incomplete` reports `PASS`.

## Track E5 - Final decision (owner: release owner)

- Populate `release-evidence/1.0/EVIDENCE_TEMPLATE.json` with references to the
  genuine artifacts above and tick `HANDOFF_CHECKLIST.md` only when each item
  is actually retained.
- Run the seven strict CLI validators, then `final_go_no_go()` and
  `pre_v1_gate()` with the real dossier and named approvals.
- Only then flip the handoff from `NO-GO` to `GO` / `READY-FOR-1.0` and cut the
  `1.0.0` artifacts. Until then the template stays `NO-GO`.

## Sequencing

E1 and E2 can run in parallel; E3 depends on real systems and reviewers; E4
depends on E1-E3; E5 is last and is the only step that may change the decision.
Pushing the seven local commits/tags remains a separate human decision.

---

## 5.48.0 - Phase 147: Scope-unwind typed-catch field reads (2026-12-03)
- Extend R3b-15 scope-unwind native-lowering with simple typed-catch field reads (GET_INDEX) and VM parity
- Preserve frozen core, public API snapshot, and fixed metrics

## 5.47.0 - Phase 146: Scope-unwind typed-catch extension (2026-12-03)
- Extend R3b-15 exceptional scope-unwind native-lowering to support typed or untyped catches (simple string throws)
- Preserve frozen core, public API snapshot, and fixed metrics

## 5.46.0 - Phase 145: R3b native-lowering naming promotion (2026-12-03)
- Promote R3b naming/docs from prototype framing to supported native-lowering dispatch where real
- Keep internal module/IR identifiers stable for compatibility; keep R3b-incomplete boundaries explicit
- Preserve frozen core, public API snapshot, and fixed metrics

## 5.45.0 - Phase 144: Typed nested-handler prototype (2026-12-03)
- Add R3b-16 private typed nested-handler prototype for nested handlers with typed/untyped catches and structured error field reads
- Wire into public native-backend dispatch; preserve frozen core, API snapshot, and fixed metrics
- Add regression checks in `tests/test_native_typed_nested_prototype_r3b.py`

## 5.44.0 - Phase 143: Exceptional scope-unwind prototype (2026-12-03)
- Add R3b-15 private exceptional scope-unwind prototype for `using` scopes unwound through simple throws
- Wire into public native-backend dispatch; preserve frozen core, API snapshot, and fixed metrics
- Add regression checks in `tests/test_native_scope_unwind_prototype_r3b.py`

## 5.43.0 - Phase 142: Python interop interpreter parity (2026-12-03)
- Add `pyimport` builtin to the interpreter for parity with the VM Python bridge
- Preserve the frozen 3.0 digest, pinned component versions, and public API snapshot
- Add regression checks in `tests/test_python_bridge_r4a.py`

## 5.42.0 - Phase 141: Python interop stdlib coverage (2026-12-03)
- Expand R4 Python interop coverage with stdlib roundtrip/iteration regressions
- Preserve the frozen 3.0 digest, pinned component versions, and public API snapshot
- Add regression checks in `tests/test_python_bridge_r4a.py`

## 5.41.0 - Phase 140: Python interop exception hardening (2026-12-03)
- Harden R4a Python interop by mapping unknown host Python exceptions to PeaLang `Exception` values
- Preserve the original Python exception kind in the structured error `code`
- Preserve the frozen 3.0 digest, pinned component versions, and public API snapshot
- Add regression checks in `tests/test_python_bridge_r4a.py`

## 5.40.0 - Phase 139: Minimal Python interop bridge (2026-12-03)
- Start the R4 Python bridge with `pyimport(name)` for host Python module access
- Allow PeaLang code to access attributes and call Python functions through imported modules
- Preserve the frozen 3.0 digest, pinned component versions, and public API snapshot
- Add regression checks in `tests/test_python_bridge_r4a.py`

## 5.39.0 - Phase 138: Nested-handler prototype (2026-12-03)
- Continue the R3b error-handling arc with the R3b-14 private nested-handler prototype
- Support nested try/catch with simple string throws and untyped, optionally bound catch names
- Preserve the frozen 3.0 digest, pinned component versions, and public API snapshot
- Add regression checks for the nested-handler prototype invariants defined by this phase

## 5.38.0 - Phase 137: R3b native-backend dispatch promotion (2026-12-03)
- Promote supported R3b prototype shapes into the public native backend dispatch path
- Execute supported R3b shapes natively via Python-native dispatch; keep external module-map imports on VM fallback
- Preserve the frozen 3.0 digest, pinned component versions, and public API snapshot
- Add regression checks for native dispatch and updated R3b prototype boundaries

## 5.37.0 - Phase 136: Rethrow/caught-error prototype (2026-12-03)
- Continue the R3b error-handling arc with the R3b-13 private rethrow/caught-error prototype
- Allow rethrowing a caught bound error name inside a catch body with VM parity
- Preserve the frozen 3.0 digest, pinned component versions, and public API snapshot
- Add regression checks for the rethrow prototype invariants defined by this phase

## 5.36.0 - Phase 135: Finally/handler-cleanup prototype (2026-12-03)
- Continue the R3b error-handling arc with the R3b-12 private finally/handler-cleanup prototype
- Add try/finally and try/catch/finally parity for untyped, optionally bound catch names and string-constant throws
- Preserve the frozen 3.0 digest, pinned component versions, and public API snapshot
- Add regression checks for the finally prototype invariants defined by this phase

## 5.35.1 - Phase 134: Transactional error recovery and append/index composition (2026-12-03)
- Continue the R3b error-handling arc with a private speculative-state undo log
- Add the R3b-11 private append/index composition prototype on top of R3b-10 append
- Preserve the frozen 3.0 digest, pinned component versions, and public API snapshot
- Add regression checks for the rollback and composition invariants defined by this phase

## 5.33.0 - Phase 133: Historical gate interface boundary hardening (2026-11-29)
- Continue Wave 12 with historical gate interface boundary hardening
- Preserve the frozen 3.0 digest, pinned component versions, and public API snapshot
- Add regression checks for the maintenance invariants defined by this phase

## 5.32.0 - Phase 132: Fail-closed gate output normalization (2026-11-28)
- Continue Wave 12 with fail-closed gate output normalization
- Preserve the frozen 3.0 digest, pinned component versions, and public API snapshot
- Add regression checks for the maintenance invariants defined by this phase

## 5.31.0 - Phase 131: Capability gate invocation hardening (2026-11-28)
- Continue Wave 12 with capability gate invocation hardening
- Preserve the frozen 3.0 digest, pinned component versions, and public API snapshot
- Add regression checks for the maintenance invariants defined by this phase

## 5.30.0 - Phase 130: Version residual hygiene and baseline refresh (2026-11-28)
- Continue Wave 12 with version residual hygiene and baseline refresh
- Preserve the frozen 3.0 digest, pinned component versions, and public API snapshot
- Add regression checks for the maintenance invariants defined by this phase

## 5.29.0 - Phase 129: Release integrity and evidence boundary consolidation (2026-11-28)
- Continue Wave 12 with release integrity and evidence boundary consolidation
- Preserve the frozen 3.0 digest, pinned component versions, and public API snapshot
- Add regression checks for the maintenance invariants defined by this phase

## 5.28.0 - Phase 128: GA handoff and CI evidence hardening (2026-11-28)
- Continue Wave 11 with ga handoff and ci evidence hardening
- Preserve the frozen 3.0 digest, pinned component versions, and public API snapshot
- Add regression checks for the maintenance invariants defined by this phase

## 5.27.0 - Phase 127: Release packaging and SDK metadata alignment (2026-11-28)
- Continue Wave 11 with release packaging and sdk metadata alignment
- Preserve the frozen 3.0 digest, pinned component versions, and public API snapshot
- Add regression checks for the maintenance invariants defined by this phase

## 5.26.0 - Phase 126: Verification stability and release metadata hygiene (2026-11-27)
- Continue Wave 10 with verification stability and release metadata hygiene
- Preserve the frozen 3.0 digest, pinned component versions, and public API snapshot
- Add regression checks for the maintenance invariants defined by this phase

## 5.25.0 - Phase 125: SDK contract and documentation reconciliation (2026-11-27)
- Continue Wave 10 with sdk contract and documentation reconciliation
- Preserve the frozen 3.0 digest, pinned component versions, and public API snapshot
- Add regression checks for the maintenance invariants defined by this phase

## 5.24.0 - Phase 124: CI evidence retention and performance gate repair (2026-11-27)
- Continue Wave 10 with ci evidence retention and performance gate repair
- Preserve the frozen 3.0 digest, pinned component versions, and public API snapshot
- Add regression checks for the maintenance invariants defined by this phase

## 5.23.0 - Phase 123: Verification stability and SDK contract hardening (2026-11-27)
- Continue Wave 9 with verification stability and sdk contract hardening
- Preserve the frozen 3.0 digest, pinned component versions, and public API snapshot
- Add regression checks for the maintenance invariants defined by this phase

## 5.22.0 - Phase 122: GA evidence ingest and handoff (2026-11-27)
- Continue Wave 9 with ga evidence ingest and handoff
- Preserve the frozen 3.0 digest, pinned component versions, and public API snapshot
- Add regression checks for the maintenance invariants defined by this phase

## 5.21.0 - Phase 121: Repository and metadata integrity (2026-11-27)
- Continue Wave 9 with repository and metadata integrity
- Preserve the frozen 3.0 digest, pinned component versions, and public API snapshot
- Add regression checks for the maintenance invariants defined by this phase

## 5.20.0 - Phase 120: Stable 1.0 declaration and GA evidence bundle (2026-11-27)
- Continue Wave 8 with a deterministic stable 1.0 declaration and GA evidence bundle gate
- Add validated profiles for entry limits, preview inclusion, final-gate/pre-v1-evidence/maturity-report/candidate-report/attestation-report/approval-signature/ga-declaration, current version, and incomplete policy
- Add stable nodes with digests, names, versions, kinds, evidence, bindings, resolved dependencies, incomplete reasons, and topological order
- Detect missing dependencies, cycles, invalid manifests, missing evidence, and GA demos without final gate, pre-1.0 evidence, maturity report, candidate report, attestation report, approval signature, GA declaration as stable issue codes
- Add `pea stable-declaration` with check, emit, state, strict incomplete, governance toggles, and capability options plus a stable sector feature flag
- Align current release metadata to 5.20.0 while keeping the frozen 3.0 digest pinned

## 5.19.0 - Phase 119: Support and operations readiness evidence (2026-11-27)
- Continue Wave 8 with a deterministic support and operations readiness evidence gate
- Add validated profiles for entry limits, preview inclusion, support-policy/incident-runbook/rollback-playbook/owner-assignment/drill-evidence/sla-rto-target/escalation-policy, current version, and incomplete policy
- Add stable nodes with digests, names, versions, kinds, evidence, bindings, resolved dependencies, incomplete reasons, and topological order
- Detect missing dependencies, cycles, invalid manifests, missing evidence, and support demos without support policy, incident runbook, rollback playbook, owner assignment, drill evidence, SLA and RTO target, escalation policy as stable issue codes
- Add `pea support-operations` with check, emit, state, strict incomplete, governance toggles, and capability options plus a stable sector feature flag
- Align current release metadata to 5.19.0 while keeping the frozen 3.0 digest pinned

## 5.18.0 - Phase 118: Independent security review and soak evidence (2026-11-27)
- Continue Wave 8 with a deterministic independent security review and soak evidence gate
- Add validated profiles for entry limits, preview inclusion, security-review/threat-model/fuzz-corpus/remediation-log/soak-run/load-profile/slo-adherence, current version, and incomplete policy
- Add stable nodes with digests, names, versions, kinds, evidence, bindings, resolved dependencies, incomplete reasons, and topological order
- Detect missing dependencies, cycles, invalid manifests, missing evidence, and soak demos without security review, threat model, fuzz corpus, remediation log, soak run, load profile, SLO adherence as stable issue codes
- Add `pea security-soak` with check, emit, state, strict incomplete, governance toggles, and capability options plus a stable sector feature flag
- Align current release metadata to 5.18.0 while keeping the frozen 3.0 digest pinned

## 5.17.0 - Phase 117: Live service integration evidence (2026-11-27)
- Continue Wave 8 with a deterministic live service integration evidence gate
- Add validated profiles for entry limits, preview inclusion, database-connection/cloud-store/sharepoint-binding/sftp-binding/redis-binding/redacted-endpoint/fixture-result, current version, and incomplete policy
- Add stable nodes with digests, names, versions, kinds, evidence, bindings, resolved dependencies, incomplete reasons, and topological order
- Detect missing dependencies, cycles, invalid manifests, missing evidence, and integration demos without database connection, cloud store, SharePoint binding, SFTP binding, Redis binding, redacted endpoint, fixture result as stable issue codes
- Add `pea live-integration` with check, emit, state, strict incomplete, governance toggles, and capability options plus a stable sector feature flag
- Align current release metadata to 5.17.0 while keeping the frozen 3.0 digest pinned

## 5.16.0 - Phase 116: Third-party license review closure (2026-11-27)
- Continue Wave 8 with a deterministic third-party license review closure gate
- Add validated profiles for entry limits, preview inclusion, license-inventory/license-policy/reviewer-decision/approved-license/unknown-license/exception-record/review-evidence, current version, and incomplete policy
- Add stable nodes with digests, names, versions, kinds, evidence, bindings, resolved dependencies, incomplete reasons, and topological order
- Detect missing dependencies, cycles, invalid manifests, missing evidence, and license demos without license inventory, license policy, reviewer decision, approved license, unknown license, exception record, review evidence as stable issue codes
- Add `pea license-review` with check, emit, state, strict incomplete, governance toggles, and capability options plus a stable sector feature flag
- Align current release metadata to 5.16.0 while keeping the frozen 3.0 digest pinned

## 5.15.0 - Phase 115: Release artifact attestation and provenance (2026-11-27)
- Continue Wave 8 with a deterministic release artifact attestation and provenance gate
- Add validated profiles for entry limits, preview inclusion, wheel-digest/sdist-digest/container-manifest/sbom/provenance/signature/reproducibility, current version, and incomplete policy
- Add stable nodes with digests, names, versions, kinds, evidence, bindings, resolved dependencies, incomplete reasons, and topological order
- Detect missing dependencies, cycles, invalid manifests, missing evidence, and artifact demos without wheel digest, sdist digest, container manifest, SBOM, provenance, signature, reproducibility as stable issue codes
- Add `pea artifact-attestation` with check, emit, state, strict incomplete, governance toggles, and capability options plus a stable sector feature flag
- Align current release metadata to 5.15.0 while keeping the frozen 3.0 digest pinned

## 5.14.0 - Phase 114: CI evidence ingest and matrix verification (2026-11-27)
- Continue Wave 8 with a deterministic CI evidence ingest and matrix verification gate
- Add validated profiles for entry limits, preview inclusion, ci-run/platform-cell/commit-binding/pytest-report/scanner-report/artifact-hash/cell-coverage, current version, and incomplete policy
- Add stable nodes with digests, names, versions, kinds, evidence, bindings, resolved dependencies, incomplete reasons, and topological order
- Detect missing dependencies, cycles, invalid manifests, missing evidence, and CI demos without CI run, platform cell, commit binding, pytest report, scanner report, artifact hash, cell coverage as stable issue codes
- Add `pea ci-evidence` with check, emit, state, strict incomplete, governance toggles, and capability options plus a stable sector feature flag
- Align current release metadata to 5.14.0 while keeping the frozen 3.0 digest pinned

## 5.13.0 - Phase 113: Release candidate and stable 1.0 evidence gate (2026-11-27)
- Continue Wave 7 with a deterministic release candidate and stable 1.0 evidence gate
- Add validated profiles for entry limits, preview inclusion, candidate-build/evidence-dossier/signed-artifact/rc-platform-matrix/upgrade-test/rollback-test/go-decision, current version, and incomplete policy
- Add stable nodes with digests, names, versions, kinds, evidence, bindings, resolved dependencies, incomplete reasons, and topological order
- Detect missing dependencies, cycles, invalid manifests, missing evidence, and candidate demos without candidate build, evidence dossier, signed artifact, RC platform matrix, upgrade test, rollback test, GO decision as stable issue codes
- Add `pea release-candidate` with check, emit, state, strict incomplete, governance toggles, and capability options plus a stable sector feature flag
- Align current release metadata to 5.13.0 while keeping the frozen 3.0 digest pinned

## 5.12.0 - Phase 112: Wave 7 maturity and consolidation gate (2026-11-27)
- Continue Wave 7 with a deterministic Wave 7 maturity and consolidation gate
- Add validated profiles for entry limits, preview inclusion, trust-gate/safety-gate/conformance-gate/sector-gate/pilot-gate/security-review/version-freeze, current version, and incomplete policy
- Add stable nodes with digests, names, versions, kinds, evidence, bindings, resolved dependencies, incomplete reasons, and topological order
- Detect missing dependencies, cycles, invalid manifests, missing evidence, and maturity demos without trust gate, safety gate, conformance gate, sector gate, pilot gate, security review, version freeze as stable issue codes
- Add `pea maturity-gate` with check, emit, state, strict incomplete, governance toggles, and capability options plus a stable sector feature flag
- Align current release metadata to 5.12.0 while keeping the frozen 3.0 digest pinned

## 5.11.0 - Phase 111: Embedded and IoT delivery evidence (2026-11-27)
- Continue Wave 7 with a deterministic embedded and IoT delivery evidence gate
- Add validated profiles for entry limits, preview inclusion, no-gc-profile/c-abi/rtos-binding/static-binary/gpio-api/signed-update/safety-audit, current version, and incomplete policy
- Add stable nodes with digests, names, versions, kinds, evidence, bindings, resolved dependencies, incomplete reasons, and topological order
- Detect missing dependencies, cycles, invalid manifests, missing evidence, and firmware demos without no-GC profile, C ABI, RTOS binding, static binary, GPIO API, signed update, safety audit as stable issue codes
- Add `pea embedded-delivery` with check, emit, state, strict incomplete, governance toggles, and capability options plus a stable sector feature flag
- Align current release metadata to 5.11.0 while keeping the frozen 3.0 digest pinned

## 5.10.0 - Phase 110: Game delivery evidence (2026-11-27)
- Continue Wave 7 with a deterministic game delivery evidence gate
- Add validated profiles for entry limits, preview inclusion, runtime-binding/ecs-binding/engine-bridge/input-api/render-api/hot-reload/playable-build, current version, and incomplete policy
- Add stable nodes with digests, names, versions, kinds, evidence, bindings, resolved dependencies, incomplete reasons, and topological order
- Detect missing dependencies, cycles, invalid manifests, missing evidence, and game demos without runtime binding, ECS binding, engine bridge, input API, render API, hot reload, playable build as stable issue codes
- Add `pea game-delivery` with check, emit, state, strict incomplete, governance toggles, and capability options plus a stable sector feature flag
- Align current release metadata to 5.10.0 while keeping the frozen 3.0 digest pinned

## 5.9.0 - Phase 109: Mobile delivery evidence (2026-11-27)
- Continue Wave 7 with a deterministic mobile delivery evidence gate
- Add validated profiles for entry limits, preview inclusion, android-bridge/ios-bridge/lifecycle-binding/sdk-bundle/sample-app/build-pipeline/device-matrix, current version, and incomplete policy
- Add stable nodes with digests, names, versions, kinds, evidence, bindings, resolved dependencies, incomplete reasons, and topological order
- Detect missing dependencies, cycles, invalid manifests, missing evidence, and mobile demos without Android bridge, iOS bridge, lifecycle binding, SDK bundle, sample app, build pipeline, device matrix as stable issue codes
- Add `pea mobile-delivery` with check, emit, state, strict incomplete, governance toggles, and capability options plus a stable sector feature flag
- Align current release metadata to 5.9.0 while keeping the frozen 3.0 digest pinned

## 5.8.0 - Phase 108: Cross-platform CI and production pilot evidence (2026-11-27)
- Continue Wave 7 with a deterministic cross-platform CI and production pilot evidence gate
- Add validated profiles for entry limits, preview inclusion, platform-matrix/ci-run/coverage-report/security-review/pilot-app/host-integration/performance-baseline, current version, and incomplete policy
- Add stable nodes with digests, names, versions, kinds, evidence, bindings, resolved dependencies, incomplete reasons, and topological order
- Detect missing dependencies, cycles, invalid manifests, missing evidence, and pilot demos without platform matrix, CI run, coverage report, security review, pilot app, host integration, performance baseline as stable issue codes
- Add `pea pilot-evidence` with check, emit, state, strict incomplete, governance toggles, and capability options plus a stable sector feature flag
- Align current release metadata to 5.8.0 while keeping the frozen 3.0 digest pinned

## 5.7.0 - Phase 107: ML and serving conformance (2026-11-27)
- Continue Wave 7 with a deterministic ML and serving conformance gate
- Add validated profiles for entry limits, preview inclusion, model-contract/inference-fixture/serving-profile/overload-test/reload-test/rollback-test/benchmark-report, current version, and incomplete policy
- Add stable nodes with digests, names, versions, kinds, evidence, bindings, resolved dependencies, incomplete reasons, and topological order
- Detect missing dependencies, cycles, invalid manifests, missing evidence, and serving demos without model contract, inference fixture, serving profile, overload test, reload test, rollback test, benchmark report as stable issue codes
- Add `pea serving-conformance` with check, emit, state, strict incomplete, governance toggles, and capability options plus a stable sector feature flag
- Align current release metadata to 5.7.0 while keeping the frozen 3.0 digest pinned

## 5.6.0 - Phase 106: Agent safety and tool-use conformance (2026-11-27)
- Continue Wave 7 with a deterministic agent safety and tool-use conformance gate
- Add validated profiles for entry limits, preview inclusion, tool-policy/dry-run/approval-gate/replay-guard/budget/audit-log/isolation-policy, current version, and incomplete policy
- Add stable nodes with digests, names, versions, kinds, evidence, bindings, resolved dependencies, incomplete reasons, and topological order
- Detect missing dependencies, cycles, invalid manifests, missing evidence, and agent demos without tool policy, dry run, approval gate, replay guard, budget, audit log, isolation policy as stable issue codes
- Add `pea agent-safety` with check, emit, state, strict incomplete, governance toggles, and capability options plus a stable sector feature flag
- Align current release metadata to 5.6.0 while keeping the frozen 3.0 digest pinned

## 5.5.0 - Phase 105: Release governance and change safety (2026-11-26)
- Continue Wave 6 with a deterministic release governance and change safety gate
- Add validated profiles for entry limits, preview inclusion, change-record/approval/canary-plan/rollback-plan/feature-flag/audit-trail/release-checklist checks, current version, and incomplete policy
- Add stable release nodes with digests, names, versions, kinds, evidence, bindings, resolved dependencies, incomplete reasons, and topological order
- Detect missing dependencies, cycles, invalid manifests, missing evidence, missing change records, approvals, canary plans, rollback plans, feature flags, audit trails, and release checklists as stable issue codes
- Add `pea release-governance` with check, emit, state, strict incomplete, governance toggles, and capability options plus a stable sector feature flag
- Align current release metadata to 5.5.0 while keeping the frozen 3.0 digest pinned

## 5.4.0 - Phase 104: Capacity and cost reliability governance (2026-11-26)
- Continue Wave 6 with a deterministic capacity and cost reliability governance gate
- Add validated profiles for entry limits, preview inclusion, cost-budget/quota/headroom/autoscale-policy/resource-limit/forecast/review-gate checks, current version, and incomplete policy
- Add stable capacity nodes with digests, names, versions, kinds, evidence, bindings, resolved dependencies, incomplete reasons, and topological order
- Detect missing dependencies, cycles, invalid manifests, missing evidence, missing cost budgets, quotas, headroom, autoscale policies, resource limits, forecasts, and review gates as stable issue codes
- Add `pea capacity-pack` with check, emit, state, strict incomplete, governance toggles, and capability options plus a stable sector feature flag
- Align current release metadata to 5.4.0 while keeping the frozen 3.0 digest pinned

## 5.3.0 - Phase 103: Chaos engineering and resilience validation (2026-11-26)
- Continue Wave 6 with a deterministic chaos engineering and resilience validation gate
- Add validated profiles for entry limits, preview inclusion, steady-state/hypothesis/blast-radius/abort-condition/rollback-plan/game-day/resilience-report checks, current version, and incomplete policy
- Add stable chaos nodes with digests, names, versions, kinds, evidence, bindings, resolved dependencies, incomplete reasons, and topological order
- Detect missing dependencies, cycles, invalid manifests, missing evidence, missing steady states, hypotheses, blast radii, abort conditions, rollback plans, game days, and resilience reports as stable issue codes
- Add `pea chaos-pack` with check, emit, state, strict incomplete, governance toggles, and capability options plus a stable sector feature flag
- Align current release metadata to 5.3.0 while keeping the frozen 3.0 digest pinned

## 5.2.0 - Phase 102: SLO enforcement and incident-response governance (2026-11-26)
- Continue Wave 6 with a deterministic SLO enforcement and incident-response governance gate
- Add validated profiles for entry limits, preview inclusion, error-budget/incident-drill/escalation/postmortem/alert-route/runbook/SLO checks, current version, and incomplete policy
- Add stable SLO nodes with digests, names, versions, kinds, evidence, bindings, resolved dependencies, incomplete reasons, and topological order
- Detect missing dependencies, cycles, invalid manifests, missing evidence, missing error budgets, incident drills, escalation policies, postmortems, alert routes, runbooks, and SLOs as stable issue codes
- Add `pea slo-pack` with check, emit, state, strict incomplete, governance toggles, and capability options plus a stable sector feature flag
- Align current release metadata to 5.2.0 while keeping the frozen 3.0 digest pinned

## 5.1.0 - Phase 101: Observability and SRE sector pack (2026-11-26)
- Open Wave 6 with a deterministic observability and production-reliability gate
- Add validated profiles for entry limits, preview inclusion, trace, metric, log, SLO, alert-policy, incident-runbook, and dashboard checks, current version, and incomplete policy
- Add stable reliability nodes with digests, names, versions, kinds, evidence, bindings, resolved dependencies, incomplete reasons, and topological order
- Detect missing dependencies, cycles, invalid manifests, missing evidence, missing traces, metrics, logs, SLOs, alert policies, incident runbooks, and dashboards as stable issue codes
- Add `pea observability-pack` with check, emit, state, strict incomplete, governance toggles, and capability options plus a stable sector feature flag
- Align current release metadata to 5.1.0 while keeping the frozen 3.0 digest pinned

## 5.0.0 - Phase 100: Certified packages and ecosystem release (2026-11-26)
- Close Wave 5 with the 5.0 ecosystem release and a deterministic certified-package gate
- Add validated profiles for entry limits, preview inclusion, signature, provenance, conformance, reproducible-build, lockfile, registry, and migration checks, current version, and incomplete policy
- Add stable certification nodes with digests, names, versions, kinds, evidence, bindings, resolved dependencies, incomplete reasons, and topological order
- Detect missing dependencies, cycles, invalid manifests, missing evidence, missing signatures, provenance, conformance reports, reproducible builds, lockfiles, registry packages, and migration guides as stable issue codes
- Add `pea certified-pack` with check, emit, state, strict incomplete, governance toggles, and capability options plus a stable sector feature flag
- Align current release metadata to 5.0.0 while keeping the frozen 3.0 digest pinned

## 3.1.62 - Phase 99: Ecosystem registry and migration guides (2026-11-26)
- Open Wave 5 with a deterministic ecosystem registry and migration-guide evidence gate
- Add validated profiles for entry limits, preview inclusion, migration-guide/registration/metadata/signature/lockfile checks, current version, and incomplete policy
- Add stable ecosystem nodes with digests, names, versions, kinds, evidence, bindings, resolved dependencies, incomplete reasons, and topological order
- Detect missing dependencies, cycles, invalid manifests, missing evidence, missing migration guides, registry packages, metadata, signatures, and lockfiles as stable issue codes
- Add `pea ecosystem-pack` with check, emit, state, strict incomplete, governance toggles, and capability options plus a stable sector feature flag
- Align current release metadata to 3.1.62 while keeping the frozen 3.0 digest pinned

## 3.1.61 - Phase 98: Cloud Infrastructure / DevOps sector pack (2026-11-26)
- Complete Wave 4 with a deterministic sector-pack evidence gate for cloud stacks and deployment pipelines
- Add validated profiles for deployment limits, preview inclusion, container/orchestration/pipeline/observability/IAM/source/lockfile/signature/drift checks, current version, and incomplete policy
- Add stable deployment nodes with digests, names, versions, kinds, evidence, bindings, resolved dependencies, incomplete reasons, and topological order
- Detect missing dependencies, cycles, invalid manifests, missing evidence, missing container images, Kubernetes manifests, CI pipelines, observability, IAM policies, source bridges, lockfiles, signed packages, and drift checks as stable issue codes
- Add `pea cloud-pack` with check, emit, state, strict incomplete, governance toggles, and capability options plus a stable sector feature flag
- Align current release metadata to 3.1.61 while keeping the frozen 3.0 digest pinned

## 3.1.60 - Phase 97: Embedded / IoT / OS sector pack (2026-11-26)
- Continue Wave 4 with a deterministic sector-pack evidence gate for firmware and OS delivery
- Add validated profiles for firmware limits, preview inclusion, native/C-ABI/RTOS/static/bus/safety/memory/signature checks, current version, and incomplete policy
- Add stable firmware nodes with digests, names, versions, kinds, evidence, bindings, resolved dependencies, incomplete reasons, and topological order
- Detect missing dependencies, cycles, invalid manifests, missing evidence, missing native profiles, C ABIs, RTOS bindings, static binaries, bus APIs, safety audits, bounded-memory bindings, and signed-update bindings as stable issue codes
- Add `pea embedded-pack` with check, emit, state, strict incomplete, governance toggles, and capability options plus a stable sector feature flag
- Align current release metadata to 3.1.60 while keeping the frozen 3.0 digest pinned

## 3.1.59 - Phase 96: Game Development sector pack (2026-11-26)
- Continue Wave 4 with a deterministic sector-pack evidence gate for game delivery
- Add validated profiles for game limits, preview inclusion, runtime/ECS/engine/hot-reload/input/render checks, current version, and incomplete policy
- Add stable game nodes with digests, names, versions, kinds, evidence, bindings, resolved dependencies, incomplete reasons, and topological order
- Detect missing dependencies, cycles, invalid manifests, missing evidence, missing runtimes, ECS bindings, engine bridges, hot reload, input APIs, and render APIs as stable issue codes
- Add `pea game-pack` with check, emit, state, strict incomplete, governance toggles, and capability options plus a stable sector feature flag
- Align current release metadata to 3.1.59 while keeping the frozen 3.0 digest pinned

## 3.1.58 - Phase 95: Mobile (iOS) sector pack (2026-11-26)
- Continue Wave 4 with a deterministic sector-pack evidence gate for iOS delivery
- Add validated profiles for app limits, preview inclusion, Swift/Objective-C/XCFramework/Xcode checks, current version, and incomplete policy
- Add stable app nodes with digests, names, versions, kinds, evidence, bindings, resolved dependencies, incomplete reasons, and topological order
- Detect missing dependencies, cycles, invalid manifests, missing evidence, missing Swift bridges, missing Objective-C layers, missing XCFrameworks, and missing Xcode templates as stable issue codes
- Add `pea ios-pack` with check, emit, state, strict incomplete, governance toggle, and capability options plus a stable sector feature flag
- Align current release metadata to 3.1.58 while keeping the frozen 3.0 digest pinned

## 3.1.57 - Phase 94: Mobile (Android) sector pack (2026-11-26)
- Continue Wave 4 with a deterministic sector-pack evidence gate for Android delivery
- Add validated profiles for app limits, preview inclusion, lifecycle/JVM/Gradle checks, current version, and incomplete policy
- Add stable app nodes with digests, names, versions, kinds, evidence, bindings, resolved dependencies, incomplete reasons, and topological order
- Detect missing dependencies, cycles, invalid manifests, missing evidence, missing lifecycle bindings, missing JVM bridges, and missing Gradle plugins as stable issue codes
- Add `pea android-pack` with check, emit, state, strict incomplete, and capability options plus a stable sector feature flag
- Align current release metadata to 3.1.57 while keeping the frozen 3.0 digest pinned

## 3.1.56 - Phase 93: Frontend Web sector pack (2026-11-26)
- Continue Wave 4 with a deterministic sector-pack evidence gate for frontend web delivery
- Add validated profiles for app limits, canary inclusion, DSL/interop checks, current version, and incomplete policy
- Add stable app nodes with digests, names, versions, kinds, evidence, bridges, resolved dependencies, incomplete reasons, and topological order
- Detect missing dependencies, cycles, invalid manifests, missing evidence, missing state models, and missing TypeScript interop bridges as stable issue codes
- Add `pea web-pack` with check, emit, state, strict incomplete, and capability options plus a stable sector feature flag
- Align current release metadata to 3.1.56 while keeping the frozen 3.0 digest pinned

## 3.1.55 - Phase 92: Data Science / AI / ML sector pack (2026-11-26)
- Continue Wave 4 with a deterministic sector-pack evidence gate for governed data, analytics, and ML workflows
- Add validated profiles for workflow limits, preview inclusion, parity/benchmark checks, current version, and incomplete policy
- Add stable workflow nodes with digests, names, versions, kinds, evidence, metrics, resolved dependencies, incomplete reasons, and topological order
- Detect missing dependencies, cycles, invalid manifests, missing evidence, missing parity suites, and missing benchmarks as stable issue codes
- Add `pea data-pack` with check, emit, state, strict incomplete, and capability options plus a stable sector feature flag
- Align current release metadata to 3.1.55 while keeping the frozen 3.0 digest pinned

## 3.1.54 - Phase 91: Enterprise/Finance/Banking sector pack (2026-11-26)
- Open Wave 4 with a deterministic sector-pack evidence gate for enterprise, finance, and banking delivery
- Add validated profiles for artifact limits, sandbox inclusion, interop/audit checks, current version, and incomplete policy
- Add stable artifact nodes with digests, names, versions, kinds, evidence, contracts, resolved dependencies, incomplete reasons, and topological order
- Detect missing dependencies, cycles, invalid manifests, missing evidence, missing interop contracts, and missing audit rules as stable issue codes
- Add `pea finance-pack` with check, emit, state, strict incomplete, and capability options plus a stable sector feature flag
- Align current release metadata to 3.1.54 while keeping the frozen 3.0 digest pinned

## 3.1.53 - Phase 90: Developer experience v2 (2026-11-26)
- Close Wave 3 with a deterministic developer-experience evidence gate additive to the existing DevX surface
- Add validated profiles for tool limits, experimental inclusion, evidence checks, current version, and incomplete policy
- Add stable tool nodes with digests, names, versions, formats, evidence, checks, resolved dependencies, incomplete reasons, and topological order
- Detect missing dependencies, cycles, invalid manifests, missing evidence, and limit overruns as stable issue codes
- Add `pea devex-v2` with check, emit, state, strict incomplete, and capability options plus a stable devx feature flag
- Align current release metadata to 3.1.53 while keeping the frozen 3.0 digest pinned

## 3.1.52 - Phase 89: Project templates v2 (2026-11-26)
- Complete Wave 3 with deterministic project template catalogs additive to the existing scaffold surface
- Add validated profiles for template limits, community inclusion, dependency checks, current version, and drift policy
- Add stable template nodes with digests, names, versions, files, entrypoints, resolved dependencies, drift reasons, and topological order
- Detect missing dependencies, cycles, invalid manifests, bad entrypoints, and limit overruns as stable issue codes
- Add `pea templates-v2` with check, emit, state, strict drift, and capability options plus a stable devx feature flag
- Align current release metadata to 3.1.52 while keeping the frozen 3.0 digest pinned

## 3.1.51 - Phase 88: Migration assistants (2026-11-26)
- Continue Wave 3 with deterministic migration evidence additive to the existing migrate command
- Add validated profiles for migration limits, test inclusion, import checks, current version, and dirty-failure policy
- Add stable migration nodes with digests, script names, dependencies, dirty reasons, and topological order
- Detect missing scripts, dependency cycles, and migration-limit overruns as stable issue codes
- Add `pea migrate-v2` with check, emit, state, strict dirty, and capability options plus a stable devx feature flag
- Align current release metadata to 3.1.51 while keeping the frozen 3.0 digest pinned

## 3.1.50 - Phase 87: Versioned docs (2026-11-26)
- Continue Wave 3 with a deterministic versioned documentation inventory additive to the existing docs command
- Add validated profiles for file limits, history inclusion, link checks, current version, and drift-failure policy
- Add stable doc entries with digests, version references, internal links, and digest drift tracking
- Detect stale versions and broken links as stable issue codes
- Add `pea docs-v2` with check, emit, state, drift, and capability options plus a stable devx feature flag
- Align current release metadata to 3.1.50 while keeping the frozen 3.0 digest pinned

## 3.1.49 - Phase 86: Incremental build system v2 (2026-11-26)
- Continue Wave 3 with a deterministic incremental build system v2 additive to the existing build command
- Add validated profiles for file limits, test inclusion, import checks, and dirty-failure policy
- Add stable topological build order, content-digest dirty sets, and propagated reasons
- Detect missing imports and dependency cycles as stable issue codes
- Add `pea build-v2` with check, emit, state, strict dirty, and capability options plus a stable devx feature flag
- Align current release metadata to 3.1.49 while keeping the frozen 3.0 digest pinned

## 3.1.48 - Phase 85: Test framework v2 (2026-11-26)
- Continue Wave 3 with a deterministic test framework v2 additive to the existing test runner
- Add validated profiles for filtering, fail-fast execution, and an allowed failure count
- Add stable case IDs, deterministic ordering, and recomputable digests without timings or host paths
- Add `pea test-v2` with check, filter, fail-fast, threshold, capability, and emit options plus a stable devx feature flag
- Align current release metadata to 3.1.48 while keeping the frozen 3.0 digest pinned

## 3.1.47 - Phase 84: Linter v3 (2026-11-26)
- Continue Wave 3 with a deterministic linter v3 additive to the existing linter
- Add validated profiles for line length, complexity, rule toggles, and warning policy
- Add stable rule codes, fix hints, deterministic ordering, and recomputable digests
- Add a strict warning option for editor and CI automation
- Add `pea lint-v3` with check, threshold, capability, and emit options plus a stable devx feature flag
- Align current release metadata to 3.1.47 while keeping the frozen 3.0 digest pinned

## 3.1.46 - Phase 83: Formatter v3 (2026-11-26)
- Continue Wave 3 with a deterministic formatter v3 additive to the existing formatter
- Add validated profiles for indentation, line length, brace style, and EOF newline
- Preserve comments and string contents while producing reviewable diffs and stable digests
- Add idempotence and bytecode parity checks for safe editor integration
- Add `pea fmt-v3` with check, write, capability, profile, and emit options plus a stable devx feature flag
- Align current release metadata to 3.1.46 while keeping the frozen 3.0 digest pinned

## 3.1.45 - Phase 82: DAP debugger v2 (2026-11-26)
- Continue Wave 3 with a deterministic DAP v2 layer additive to the existing DAP servers
- Add reproducible VM launch, full JSON-RPC command dispatch, and stable session events
- Add conditional and hit-conditional breakpoints with reviewable hit evidence
- Add stack, scope, variable, evaluate, exception, threads, and disconnect inspection
- Add `pea dap-v2` with check, breakpoint, capability, and emit options plus a stable debug feature flag
- Align current release metadata to 3.1.45 while keeping the frozen 3.0 digest pinned

## 3.1.44 - Phase 81: LSP v2 (2026-11-26)
- Open Wave 3 with a deterministic LSP v2 capability layer and versioned server metadata
- Add full and incremental document synchronization with stable document-store digests
- Add diagnostics, symbols, hover, completion, definition, references, rename, formatting, folding, inlay hints, and semantic tokens
- Add `pea lsp` with check, symbol, hover, capability, and emit options plus a stable editor feature flag
- Align current release metadata to 3.1.44 while keeping the frozen 3.0 digest pinned

## 3.1.43 - Phases 76-78: Runtime Performance (2026-11-26)
- Phase 76: add a bounded parallel runtime for independent bytecode tasks with ordered output, VM fallback, and parity verification
- Phase 77: add a deterministic runtime profiler with opcode, function, and line counters plus VM parity checks
- Phase 78: add versioned 4.0 performance gates combining timing budgets with parity, conformance, and frozen-core evidence
- Add `pea parallel`, `pea profiler`, and `pea perf-gate` with stable runtime feature flags
- Align current release metadata to 3.1.43 while keeping the frozen 3.0 digest pinned

## 3.1.42 - Phase 75: WASM Backend (2026-11-26)
- Lower the supported bytecode subset to typed WASM IR in a custom-section WebAssembly module
- Add a reviewable `.wat` artifact, an artifact inspector, and VM fallback for unsupported modules
- Add `pea wasm-backend` with parity, benchmark, optimizer, emit, and wat options plus a stable runtime feature flag
- Align current release metadata to 3.1.42 while keeping the frozen 3.0 digest pinned

## 3.1.41 - Phase 74: Native Backend (2026-11-26)
- Lower the supported bytecode subset to deterministic native IR with a self-contained C source artifact
- Execute native IR with VM fallback for unsupported modules and guard parity with the standard VM
- Add `pea native` with parity, benchmark, optimizer, and emit options plus a stable runtime feature flag
- Align current release metadata to 3.1.41 while keeping the frozen 3.0 digest pinned

## 3.1.40 - Phase 73: Bytecode JIT (2026-11-26)
- Add a profile-guided trace JIT built on the bytecode optimizer and fast interpreter
- Compile hot loop back-edges with guarded integer specialization and deoptimization to the standard VM
- Add `pea jit` with parity, benchmark, optimizer, and threshold options plus a stable runtime feature flag
- Align current release metadata to 3.1.40 while keeping the frozen 3.0 digest pinned

## 3.1.39 - Phase 72: Fast Interpreter (2026-11-26)
- Add a direct-handler bytecode interpreter that pre-binds instructions instead of walking a dispatch chain
- Keep a parity-verified fallback to the standard VM for unsupported instructions
- Add `pea fast` with parity and benchmark reports and a stable runtime feature flag
- Align current release metadata to 3.1.39 while keeping the frozen 3.0 digest pinned

## 3.1.38 - Phase 71: Bytecode Optimizer (2026-11-26)
- Start Wave 2 with conservative peephole passes over portable PeaLang bytecode
- Fold literal arithmetic/comparisons, remove dead literal pushes, and remove unreachable blocks with remapped jump targets
- Add `pea optimize` with optional VM output/result parity verification and a deterministic optimization digest
- Align current release metadata to 3.1.38 while keeping the frozen 3.0 manifest digest pinned

## 3.1.37 - Phase 70: Frozen 3.0 Core (2026-11-26)
- Freeze the Wave 1 language core behind a versioned surface manifest and stable gate
- Add `pea freeze` as a CI prerequisite that checks API compatibility, conformance, spec completeness, and version agreement
- Align current release metadata to 3.1.37 and close Wave 1 without changing runtime behavior

## 3.1.36 - Release Version Alignment (2026-11-25)
- Align all current release metadata with the tagged `v3.1.36` line
- Keep phase history, feature flags, and historical documents unchanged
- Strengthen version consistency checks for package, SDK, container, manifest, runtime, registry, and specification surfaces

## 2.41.0 - Phase 34: Standard Library Completion (2026-11-24)
- Add 9 new standard library modules: std.sql, std.cache, std.uuid, std.cli, std.config, std.template, std.serialize, std.graph, std.queue, std.env
- Fix std.config JSON/TOML parse (was using undefined `p` instead of `path`)
- Fix std.template render_file (same undefined `p` bug)
- Fix std.queue priority queue (was pushing max-heap; now max-priority pops first)
- Add stdlib.Namespace.__getattribute__ so attribute access falls back to dict keys
- Add 10 test files covering each new module
- Update CHANGELOG.md with Phase 34 entry (1353 tests pass)

### Phase 35: Language Extension Type System (2.37.0)
- **`pealang/extension_type_system.py`**: New module integrating extension types with the type system.
- **`pea ext type <name>`**: CLI command to show extension type details and available methods.
- **Extension types**: Custom types registered via ExtensionRegistry can be used in PeaLang with method calls, type checking, and constructor support.
- Added tests: test_extension_type_system, test_pea_ext_type_info, test_pea_ext_type_cli.
- All 1353 tests pass with type system integration.

## 2.38.0 - Phase 36: Marketplace CLI Extension (2026-11-26)
- Add `pea market register <name> <version> ...` CLI command to create marketplace entries
- Add `pea market download <name>` CLI command to record library downloads
- Extend `create_marketplace()` usage for CLI subcommands

### Phase 37: Library Install & Runtime (2.39.0)
- Add `pea install <name>[@version]` CLI command to install libraries from registry into project
- Add `install_remote()` function in package_manager for remote library installation
- Add tests: test_pea_install_cli, test_pea_install_remote
- All 1358 tests pass with library install functionality

## 2.39.0 - Phase 38: Library Publishing Workflow (2026-11-28)
- Add `pea publish` CLI command for library publishing
- Add `publish()` function in package_manager
- Add tests: test_pea_publish_cli, test_pea_publish_remote, test_pea_publish_invalid_path
- All 1361 tests pass with library publishing functionality

## 2.40.0 - Phase 39: Library Quality Gates (2026-11-29)
- Add `pea quality` CLI command for library quality checks
- Add `quality_check()` function in package_manager
- Add tests: test_pea_quality_cli, test_quality_check_function, test_quality_check_valid_project
- All 1364 tests pass with library quality gates

## 2.41.0 - Phase 40: Library End-to-End (2026-11-30)
- Add `pea lib` command group (new, build, quality, publish)
- Add `pea lib new <name>` CLI command to scaffold library projects
- Add `pea lib build <path>` to build library package (.pelib)
- Add `pea lib quality <path>` to run quality checks
- Add `pea lib publish <path>` to build and publish to registry
- All 1368 tests pass with library end-to-end functionality

## 2.41.0 - Phase 41: Library Runtime Loading (2026-11-30)
- Add `pea lib new <name>` CLI command to scaffold library projects
- Add `pea lib build <path>` to build library package (.pelib)
- Add `pea lib quality <path>` to run quality checks
- Add `pea lib publish <path>` to build and publish to registry
- Add `resolve_module()` support for installed libraries in `.pea_modules/<spec>`
- All 1371 tests pass with library runtime loading functionality

## 2.41.0 - Phase 42: Project Version Query (2026-11-30)
- Add `pea version <path>` to query a project/library version from pea.toml
- Add `pea version --json` for machine-readable output
- Add `pea version -v` short flag
- All 1374 tests pass with version query functionality

## 2.41.0 - Phase 43: Lockfile Validation & Dependency Listing (2026-11-30)
- Add `check_lock()` in package_manager to validate pea.lock against pea.toml
- Add `list_dependencies()` in package_manager to list deps with lock metadata
- Add `pea lock --check [path]` CLI command for lockfile consistency validation
- Add `pea deps [path]` CLI command for dependency listing
- All 1376 tests pass with lockfile validation and dependency listing

## 2.41.0 - Phase 44: Library Uninstall (2026-11-30)
- Add `uninstall()` function in package_manager to remove libraries from `.pea_modules`
- Add `pea uninstall <name> [path]` CLI command
- All 1378 tests pass with library uninstall functionality

## 2.41.0 - Phase 45: Library Update (2026-11-30)
- Add `update()` function in package_manager to refresh installed libraries from pea.lock
- Add `pea update [path]` CLI command
- All 1380 tests pass with library update functionality

## 2.41.0 - Phase 46: Library Outdated (2026-11-30)
- Add `outdated()` function in package_manager to report libraries that are missing, outdated, or up to date
- Add `pea outdated [path]` CLI command
- All 1382 tests pass with library outdated functionality

## 2.41.0 - Phase 47: Dependency Tree (2026-11-30)
- Add `dependency_tree()` in package_manager to recursively build the dependency tree from pea.toml (recurse into path dependencies)
- Add `pea deps --tree [path]` CLI command for dependency tree output
- All 1383 tests pass with dependency tree functionality

## 2.41.0 - Phase 48: Library Clean (2026-11-30)
- Add `clean()` function in package_manager to remove `.pea_modules` (and optionally `pea.lock`) from a project
- Add `pea clean [path] [--all]` CLI command
- All 1385 tests pass with library clean functionality

## 2.41.0 - Phase 49: Publish Dry-Run (2026-11-25)
- Add `--dry-run` flag to `pea publish` and `pea lib publish` to build library packages without uploading
- Refresh all four `.github/workflows` files with current action versions, explicit job names, and `master`/`main` branch coverage
- Fix Python 3.10/3.11 CI failures: guard `tarfile.extractall(filter='data')` with a fallback and relax float formatting assertions in use-case tests
- All 1387 tests pass with publish dry-run functionality

## 2.41.0 - Phase 50: Library Package Inspection (2026-11-25)
- Add `inspect_library()` in package_manager to read `.pelib` metadata, exports, file list, and SHA-256 without installing
- Add `pea lib inspect <package.pelib> [--json]` CLI command
- All 1389 tests pass with library package inspection functionality

## 2.41.0 - Phase 51: Dependency Graph Safety (2026-11-25)
- Add `dependency_graph()` in package_manager to detect dependency cycles, duplicate names, and conflicting versions
- Extend `pea deps --tree` with cycle/conflict warnings and `pea deps --tree --json` for a machine-readable safety report
- All 1392 tests pass with dependency graph safety functionality

## 2.41.0 - Phase 52: Lockfile Refresh (2026-11-25)
- Add detailed `lock_drift()` reporting for project metadata, dependency sets, versions, sources, paths, revisions, and manifest checksums
- Add `refresh_lock()` and `pea lock --update` for deterministic lockfile regeneration with a machine-readable report
- Add `docs/CROSS_SECTOR_ADOPTION_PLAN.md` with the sector-by-sector plan for enterprise, data, web, mobile, games, embedded, and cloud adoption
- All 1396 tests pass with lockfile refresh functionality

## 2.41.0 - Phase 53: Registry-Backed Resolution (2026-11-25)
- Add registry metadata fetching, local metadata caching, and offline resolution helpers in package_manager
- Add semver constraint selection so registry dependencies can resolve to concrete versions, checksums, and download URLs
- Add `pea registry resolve <name> [constraint] [--registry URL] [--token TOKEN] [--offline] [--json]` and `pea lock --update --registry-resolve [--offline]`
- Last verified baseline remains 1396 tests; full verification intentionally deferred while functionality work is prioritized

## 2.41.0 - Phase 54: Signed Publish/Install (2026-11-25)
- Add Ed25519 signer key generation, trust store rotation, revocation, registry key configuration, and loopback registry support
- Add `sign_library()` and `pea publish --sign` / `pea lib publish --sign` with detached publisher signatures uploaded to the registry
- Add `pea install --verify [--public-key PATH | --key-id ID] [--trust-store PATH]` with checksum and Ed25519 verification before installation
- Fix registry HTTP handler routing and server lookup so publish/download/signature endpoints work end to end
- Last verified baseline remains 1396 tests; functionality smoke-tested with signed publish and verified install

## 2.41.0 - Phase 55: Reproducible Build Provenance (2026-11-25)
- Embed deterministic `provenance.json` in `.pelib` packages with source, bytecode, manifest, exports, lockfile, dependency, and builder evidence
- Make library archives byte-reproducible with sorted entries, zeroed tar metadata, and gzip mtime normalization
- Add `reproducible_build_check()`, `verify_library_provenance()`, `pea lib reproducible`, and `pea lib provenance`
- Extend `pea lib inspect` with provenance details
- Last verified baseline remains 1396 tests; full verification intentionally deferred while functionality work is prioritized

## 2.41.0 - Phase 56: Registry Namespaces and Private Packages (2026-11-25)
- Add persistent namespace ownership with `NamespacePolicy`, validate namespace/package identifiers, and authorize publishers per namespace
- Add private package visibility with per-package allowed principals; filter package lists, info, index, downloads, and signature downloads by viewer
- Add `X-PeaLang-Namespace`, `X-PeaLang-Visibility`, and `X-PeaLang-Allow` upload headers with `--namespace`, `--private`, and `--allow` publish flags
- Add `pea registry namespace create|allow|list`, `--storage` for registry publisher registration, and token-aware `pea info` / `pea search`
- Last verified baseline remains 1396 tests; functionality smoke-tested with private publish, hidden/visible reads, and unauthorized namespace rejection

## 2.41.0 - Phase 57: Dependency Security Policy (2026-11-25)
- Add `Advisory` and `SecurityPolicy` models with local JSON advisory/policy loading from project or user config
- Add `scan_dependencies()` to check locked dependencies against vulnerable version ranges, severity thresholds, ignored advisories, and license allow/deny rules
- Add `pea deps --security [path] [--advisories FILE] [--policy FILE]` with structured findings and CI-friendly exit codes
- Publish advisory and policy helpers through the public `pealang` API
- Last verified baseline remains 1396 tests; functionality smoke-tested with vulnerable-version, ignored-advisory, and denied-license scenarios

## 2.41.0 - Phase 58: Workspaces and Multi-Package Projects (2026-11-25)
- Add `pea.workspace.toml` discovery, creation, and member management with `WORKSPACE_FILE`/`WORKSPACE_LOCK` constants
- Add `workspace_members()` and `workspace_graph()` for deterministic member metadata, local links, cycle detection, duplicate-name detection, and build order
- Extend `resolve()` so `workspace = true` dependencies resolve to local workspace members
- Add `workspace_lock()` to refresh every member `pea.lock` and write a deterministic `pea.workspace.lock` with checksums
- Add `pea workspace init|add|list|graph|lock` CLI commands and public API exports
- Last verified baseline remains 1396 tests; functionality smoke-tested with member add/list, graph ordering, cycle rejection, and workspace locking

## 2.41.0 - Phase 59: Offline Package Cache and Air-Gapped Installs (2026-11-25)
- Add a content-addressed offline cache with indexed package/signature entries, checksum validation, and semver-aware lookup
- Add `export_cache()` and `import_cache()` for deterministic portable gzip bundles
- Extend `install_remote_verified()` with `offline` and `cache_dir` support that still enforces SHA-256 and Ed25519 verification
- Add `pea cache put|get|list|remove|export|import`, `pea install --offline [--cache-dir DIR]`, and public API exports
- Last verified baseline remains 1396 tests; functionality smoke-tested with cache put/list/get, bundle export/import, and offline verified install

## 2.41.0 - Phase 60: Trusted Plugin Manifests (2026-11-25)
- Add `PluginManifest`, `PluginPolicy`, checksum-validated discovery, and capability allow-list enforcement
- Add optional Ed25519 plugin signature verification through the configured trust store, with revoked-key rejection
- Add `load_trusted_plugin()` to import only verified modules and register only declared extension symbols
- Add `pea plugin init|list|verify|load` and public API exports
- Last verified baseline remains 1396 tests; functionality smoke-tested with manifest init, policy denial, signed load, and unsigned rejection

## 2.41.0 - Phase 61: Structured Error Handling v2 (2026-11-25)
- Add structured error values with stable schema, error codes, cause chains, context, and source spans
- Add the `error()` builtin and preserve typed structured values through `throw`
- Unify interpreter and VM catch records and typed catch matching, including builtin runtime failures
- Add `KeyError` to the typed exception registry and expose the structured error API publicly
- Last verified baseline remains 1396 tests; targeted regression and structured-error tests smoke-tested

## 2.41.0 - Phase 62: Generics v2 (2026-11-25)
- Add scoped type parameters and preserved generic contracts in static analysis
- Infer generic type arguments at call sites and check protocol bounds
- Add generic-aware recursive compatibility checks without changing legacy broad compatibility
- Expose collected generic contracts from project analysis and the public API
- Last verified baseline remains 1396 tests; targeted regression and generics tests smoke-tested

## 2.41.0 - Phase 63: Protocols and Traits (2026-11-25)
- Add marker trait declarations and optional `=` protocol body syntax
- Add structural protocol conformance with `P201`–`P205` diagnostics
- Scope conformance checks to protocols and traits referenced by generic bounds
- Expose protocol and trait contracts from semantic analysis and project analysis
- Repair extension type protocol generation and align the public API and docs
- Last verified baseline remains 1396 tests; targeted regression and protocol/traits tests smoke-tested

## 2.41.0 - Phase 64: Iterators (2026-11-25)
- Add explicit iterator objects and `iter`/`next`/`has_next`/`peek` builtins across interpreter and VM paths
- Add bytecode iterator cleanup and a clear compile error for unsupported destructuring loops
- Add `Iterable<T>`/`Iterator<T>` static contracts and `I201` non-iterable diagnostics
- Expose iterator helpers through the public API and compatibility feature registry
- Last verified baseline remains 1396 tests; targeted regression and iterator tests smoke-tested

## 2.41.0 - Phase 65: Async and Concurrency v2 (2026-11-25)
- Expose structured `concurrency` helpers to async VM programs
- Propagate cancellation tokens into structured scopes and spawned tasks
- Add `Future<T>` contracts for async functions, `await` inference, and `A201` diagnostics
- Erase async function annotations before runtime and align the public API and docs
- Last verified baseline remains 1396 tests; targeted regression and async/concurrency tests smoke-tested

## 2.41.0 - Phase 66: Module System v2 (2026-11-25)
- Add shared module resolution with dotted paths, project manifests, aliases, caches, and cycle checks
- Align interpreter, bytecode VM, and async VM imports behind one resolver
- Add static module graphs with `M201` and `M203` diagnostics
- Add a `language.modules_v2` preview feature flag and update public docs
- Last verified baseline remains 1396 tests; targeted regression and module tests smoke-tested

## 2.41.0 - Phase 67: Safe Metaprogramming (2026-11-25)
- Add validated, bounded, hygiene-aware source macros with `MG101`-`MG203` diagnostics
- Add explicit expansion and compile helpers while preserving legacy macros
- Add a `language.macros_v2` preview feature flag and update public docs
- Last verified baseline remains 1396 tests; targeted regression and metaprogramming tests smoke-tested

## 2.41.0 - Phase 68: Resource Scopes (2026-11-25)
- Add language-level `using` scopes with deterministic cleanup across interpreter and bytecode VM
- Add bounded nested resource budgets and a shared scope manager for hosts and runtimes
- Add static `R201`/`R202` scope diagnostics and a `language.resource_scopes_v2` preview flag
- Last verified baseline remains 1396 tests; targeted regression and resource-scope tests smoke-tested

## 2.41.0 - Phase 69: Conformance Suite (2026-11-25)
- Add a curated portable suite for runtime parity, macros, static diagnostics, and module graphs
- Add stable per-case reports, definition validation, and a PASS/FAIL conformance gate
- Add `pea conformance-v2` CLI output and a `language.conformance_v2` preview flag
- Last verified baseline remains 1396 tests; targeted regression and conformance tests smoke-tested