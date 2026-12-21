# Release protocol

ANOS is at the pre-release stage.  Releases are small and deliberate.

## Versioning

- Public preview tags use `vMAJOR.MINOR.PATCH-alpha.N`
  (for example `v0.1.0-alpha.1`).
- A release candidate is cut from `main` only when the Node scenario suite
  passes and the latest QEMU/OVMF installation has been recorded in
  `reports/stage-11/`.
- Do not move or replace a published tag.  Publish a new one.

## Release checklist

1. Run CI checks: `node --test tests/scenarios/*.test.cjs` and
   `python3 -m compileall -q image services tests`.
   Then trigger the self-hosted `ANOS update smoke (VDS)` workflow at the
   release commit and wait for green.  Publishing runs `lab/update_gate.py`
   and refuses without it: publish first with `ANOS_CHANNEL=canary`, then
   with `ANOS_CHANNEL=stable` (same manifest must already be in canary).
2. Confirm no secrets, PINs, private keys or build outputs are staged.
3. Update `CHANGELOG.md` and set the release date.
4. Commit and tag:
   ```sh
   git tag -a vX.Y.Z-alpha.N -m "ANOS vX.Y.Z-alpha.N"
   git push origin main --tags
   ```
5. Create a GitHub **pre-release** from the tag with short notes copied
   from `CHANGELOG.md`.  Keep large root images out of git history; if a
   binary is published, attach it to the GitHub Release and include its
   SHA-256 plus the signed `manifest.json` / `manifest.sig`.
6. Confirm the tag, release page and artifact checksums are visible.

## Signing and keys

- The release signing private key is kept offline and is never committed.
- The corresponding public key must be supplied to the image build; it is
  installed in the image as `/etc/anos/firmware-release.pem`.
- The signed update manifest is published as `manifest.json` with the
  detached Ed25519 signature `manifest.sig`.
- Rotating a key requires a new signed generation and a documented
  migration plan; old keys remain trusted only for the slots that already
  carry them.

## Rollback and maintenance

- If a candidate generation does not reach the PIN gate, boot the previous
  A/B generation.  The vault and state layer are untouched.
- A broken release is marked as a GitHub pre-release with a warning in its
  notes; a fixed release gets a new patch/alpha tag.
- Security reports follow [SECURITY.md](../SECURITY.md).  Fixes are
  coordinated privately before the advisory is published.
- The release maintainer is the repository owner (`abbakym-design`) until a
  broader maintainer group is documented here.
