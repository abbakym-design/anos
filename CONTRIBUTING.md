# Contributing to ANOS

Thanks for helping!  This is an early-stage project, so small, focused pull
requests are the easiest to review.

## Issues and discussions

- Use GitHub Issues for bugs, documentation fixes and feature proposals.
- Do **not** put secrets, PINs, API keys or personal data in an issue.
- For security problems follow [SECURITY.md](SECURITY.md) instead of opening
  a public issue.

## Pull requests

1. Fork the repository and create a branch.
2. Keep the change focused; explain what it does and how it was tested.
3. Run the Node scenario tests and the Python syntax check (below).
4. Update the relevant docs or CHANGELOG entry when behaviour changes.
5. By submitting a pull request you agree that your contribution is
   licensed under Apache-2.0.

```sh
node --test tests/scenarios/*.test.cjs
python3 -m compileall -q image services tests
python3 tests/scenarios/test_firmware_delta.py
python3 tests/scenarios/test_firmware_confirm.py
```

The codebase is currently JavaScript (CommonJS in the Electron main
process), Python and shell.  Match the surrounding style.  Do not commit
build output (`image/out/`), VM images, logs or `.secrets/`.

## Security

The project handles a local PIN vault and system image signing.  Keep
changes to `image/anos-vault.py`, `image/firmware-package.py`,
`image/anos-update.py` and the initrd small and reviewable.  Never add a
private signing key or a real user's credentials to the repository.
