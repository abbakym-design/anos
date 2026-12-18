# Security policy

ANOS is a **pre-release prototype**.  It is not yet suitable for sensitive
data or exposed networks.

## Reporting a vulnerability

Please use GitHub's **private vulnerability reporting** (Security →
Report a vulnerability) for this repository.  Include a description, the
affected component and, if possible, a minimal reproduction.

If private reporting is unavailable, open a brief issue without exploit
details and ask for a private channel.  Please do not disclose the problem
publicly before it is addressed.

## Scope and expectations

In scope: the installer, the vault broker, signed A/B updates, the initrd
trust chain, the AI Shell's local server/permissions, and credential
handling.

We can best respond to reports about the current `main` branch.  There is
no security support for forks or modified images.  This is an unfunded
prototype: we aim to acknowledge a report within a few days, but cannot
promise a fix timeline.

## Security model in brief

- The ANOS base root is read-only and verified by SHA-256 / dm-verity; only
  signed A/B generations are bootable.
- User and service state is stored in a LUKS2 vault unlocked by a PIN.
- The installer only formats the explicitly selected partition.
- The prototype has not yet been audited; Windows boot integration,
  NVRAM boot entries and real-hardware firmware validation are still
  pending.

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for details.
