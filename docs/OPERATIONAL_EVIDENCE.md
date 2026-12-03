# Operational evidence assembly

R2e turns the GA checklist into a repeatable, fail-closed pipeline. It does not
create evidence. It collects genuinely retained files, hashes them, writes the
capability manifests the seven gates understand, and records an honest decision.

Nothing in this phase changes the frozen language core, public API, or CLI
feature surface. GA remains `NO-GO` until real external evidence and named
approvals exist.

## Pieces

| File | Purpose |
| --- | --- |
| `release-evidence/1.0/EVIDENCE_SPEC.template.json` | Declares evidence slots and the real file each slot must point to. Version must equal `pealang.__version__`. |
| `scripts/collect_operational_evidence.py` | Checks each source exists, hashes it, writes `*.ci.json`, `*.attestation.json`, etc., and records gaps. |
| `scripts/check_operational_evidence.py` | Runs the seven pinned capability gates strictly, re-hashes every source, and writes `GA_DECISION.json`. |
| `scripts/verify_install_scenarios.py` | Runs offline, upgrade, and rollback installs. Writes per-scenario evidence only when that scenario actually passes. |
| `.github/workflows/operational-evidence.yml` | Maps artifacts from existing CI/scanner/install/bundle runs into the spec paths, then runs collection and strict checks. |

## Local use

Start with the spec template. Every `source` is a repo-relative path to a real
retained file. Missing sources are gaps, not evidence.

```sh
python scripts/collect_operational_evidence.py \
  --spec release-evidence/1.0/EVIDENCE_SPEC.template.json \
  --outdir release-evidence/1.0/collected \
  --allow-missing
```

The collector writes `EVIDENCE_INDEX.json`. Its `missing` list shows the 32
required inventory names that still lack an intact file, and `gaps` lists
sources that were not present. It exits non-zero only with `--require-complete`.

Run the gates with an explicit baseline. The first strict run is expected to
fail while evidence is incomplete:

```sh
python scripts/check_operational_evidence.py \
  --outdir release-evidence/1.0/collected \
  --index release-evidence/1.0/collected/EVIDENCE_INDEX.json \
  --write-state

python scripts/check_operational_evidence.py \
  --outdir release-evidence/1.0/collected \
  --index release-evidence/1.0/collected/EVIDENCE_INDEX.json \
  --strict
```

`--write-state` records current manifest digests and recomputes the gates. It
does **not** force `PASS`: zero discovery, invalid manifests, missing evidence,
and dependency errors still fail. `--strict` fails when any capability gate is
not `PASS` or the evidence inventory is incomplete.

To supply external claims, copy
`release-evidence/1.0/GA_DOSSIER.template.json`, replace each `false` with a
verified result, add an `approvals` object with `true` values only for genuine
named sign-offs, and pass it with `--dossier path/to/dossier.json`. The template
lists `approval_requirements` but contains no approvals object and always yields
`NO-GO`.

## Install scenarios

```sh
python scripts/verify_install_scenarios.py \
  --previous-wheel dist/pealang-5.47.0-py3-none-any.whl
```

The harness creates isolated virtual environments and runs checks from outside
the repository so the installed wheel, not local source, is exercised. It
writes `offline-install.json`, `upgrade.json`, and `rollback.json` only for
scenarios that passed. A blocked upgrade or rollback produces no evidence file,
and any stale file from a previous run is removed.

Without `--previous-wheel`, upgrade and rollback are reported `BLOCKED`. The
overall record always says `ga_status: NO-GO` because isolated installs are not
public-index or clean-machine proof.

## CI workflow

`.github/workflows/operational-evidence.yml` runs by `workflow_dispatch` and
asks for the IDs of five genuine earlier runs:

1. OS and Python Matrix — 12 `pytest-report.xml` artifacts.
2. Java and Node Matrix — Java Surefire reports and Node typecheck reports.
3. Security Scanners — Bandit, pip-audit, Semgrep, Trivy, and secret-scan.
4. Clean install — retained installed-environment evidence.
5. Release bundle — reproducible wheel, sdist, SBOM, provenance, and signature files.

It also runs the full local regression suite, records the checked-out commit and
the supplied run IDs, checks out the named previous tag, and runs the real
offline/upgrade/rollback harness. The strict check step is allowed to fail; its
report and all assembled files are uploaded as the `operational-evidence`
artifact. That is deliberate: incomplete evidence should be visible, not hidden
behind a green build.

No step publishes anything, invents a CI run, fabricates a scanner finding,
connects to a live service, or signs with a repository-held key.

## What `verified` means

In `EVIDENCE_INDEX.json` and `GA_DECISION.json`, `verified` means only: "this
exact file exists and still matches the hash recorded when it was collected."
It does not mean the scanner was clean, the live integration succeeded, or a
human approved the release. Those claims must be supplied as a genuine dossier
through `--dossier` and named approvals.

## Still required for GA

The workflow can assemble mechanical evidence. Humans and external systems must
still provide:

- public-index install and clean-machine `pea doctor` evidence;
- a signed, verified bundle from an external key;
- a container image digest and manifest;
- third-party license review;
- live database, cloud store, SharePoint, SFTP, and Redis results;
- independent security review, threat model, fuzzing, soak, and load results;
- support policy, incident and rollback drills, and named owner assignments;
- `release-owner`, `security-owner`, and `operations-owner` approvals.

See `release-evidence/1.0/HANDOFF_CHECKLIST.md` for the tracked list.
