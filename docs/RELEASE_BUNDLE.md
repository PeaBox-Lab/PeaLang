# Release bundle

R2 adds a reproducible, honestly signed distribution bundle for the Python
wheel and sdist. It does not publish anything, and it does not change the
frozen language core.

## Build and verify

```sh
python -m pip install --upgrade pip
python -m pip install build==1.2.2.post1
python scripts/build_release_bundle.py --outdir dist/release-r2
python scripts/verify_release_bundle.py dist/release-r2
```

The builder runs `python -m build` twice with `SOURCE_DATE_EPOCH`,
`PYTHONHASHSEED=0`, and `TZ=UTC`, normalizes ZIP/tar metadata, and refuses to
emit a bundle unless both artifact sets have identical SHA-256 hashes.

## Contents

- `pealang-<version>-py3-none-any.whl` and `pealang-<version>.tar.gz`
- `SHA256SUMS.txt` — artifact digests
- `SBOM.json` — CycloneDX 1.4 components derived from `pyproject.toml`
- `provenance.json` — Git commit, clean-source flag, canonical source manifest
  digest, build environment, and reproducibility evidence
- `SIGNING.json` — `UNSIGNED` unless a real key was supplied and verified
- `RELEASE_BUNDLE.json` — summary; always records `ga_status: NO-GO`
- `*.sig` — Ed25519 envelopes, only when signing was requested

Verification independently recomputes every artifact digest and checks the
checksum file, SBOM subjects, provenance subjects, and signing records. It does
not trust the summary by itself.

## Signing

Signing keys stay outside the repository. Generate a key pair and sign an
existing bundle:

```sh
python -m pealang.cli keygen-ed25519 release.key release.key.pub
python scripts/sign_release_bundle.py dist/release-r2 \
  --private-key release.key --public-key release.key.pub
python scripts/verify_release_bundle.py dist/release-r2 --require-signature
```

The public key used for verification is recorded in `SIGNING.json`. When no
private key is supplied, `SIGNING.json` says `UNSIGNED`; no signature is
invented. When a key is supplied but no matching public key is available, the
status is `SIGNED_UNVERIFIED`, never `SIGNED_VERIFIED`.

## Guarded publishing

`.github/workflows/release-publish.yml` runs only through `workflow_dispatch`.
With `publish: false` it builds and verifies an unsigned bundle. With
`publish: true` it additionally requires:

- the `release` environment approval;
- a `tag` input equal to `v<version>` and pointing at the checked-out commit;
- real `PYPI_API_TOKEN`, `GH_TOKEN`, `PEA_SIGNING_PRIVATE_KEY_B64`, and
  `PEA_SIGNING_PUBLIC_KEY_B64` secrets;
- a signature check with `--require-signature` before any upload.

Only then does it upload the wheel and sdist to PyPI and attach the signed
bundle to a GitHub Release.

## What is not claimed

- No registry artifacts are published by this repository state: no PyPI, npm,
  Maven, container-registry, or GitHub Release artifact is claimed.
- SDK and container publication still need validated artifacts, registry
  credentials, and retained clean-machine evidence.
- Isolated clean-venv install evidence is recorded in
  `release-evidence/1.0/install/`; it is not a public-index or clean-machine
  claim. See `docs/CLEAN_INSTALL_EVIDENCE.md`.
- `pip install pealang==<version>` from a public index and `pea doctor` on a
  clean machine remain forward evidence tasks.
- GA remains `NO-GO` until genuine retained evidence and named approvals exist.
